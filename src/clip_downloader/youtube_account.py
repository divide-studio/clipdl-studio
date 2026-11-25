"""Read-only YouTube account access with desktop OAuth and local token storage."""

import base64
import ctypes
import hashlib
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

SCOPE = "https://www.googleapis.com/auth/youtube.readonly"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API_URL = "https://www.googleapis.com/youtube/v3/"


def token_file():
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ClipDownloader/youtube-token.dat"


def read_client(path):
    path = Path(path)
    if path.stat().st_size > 100_000:
        raise ValueError("OAuth JSONが大きすぎます。")
    data = json.loads(path.read_text(encoding="utf-8"))
    client = data.get("installed")
    if not isinstance(client, dict) or not all(
        isinstance(client.get(key), str) and client[key]
        for key in ("client_id", "client_secret")
    ):
        raise ValueError("Google Cloudの『デスクトップアプリ』用OAuth JSONを選んでください。")
    if not client["client_id"].endswith(".apps.googleusercontent.com"):
        raise ValueError("GoogleのOAuthクライアントIDではありません。")
    return client


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _protect(data, decrypt=False):
    if sys.platform != "win32":
        raise OSError("認証情報の保存はWindowsでのみ利用できます。")
    source = ctypes.create_string_buffer(data)
    input_blob = _Blob(len(data), ctypes.cast(source, ctypes.POINTER(ctypes.c_byte)))
    output_blob = _Blob()
    crypt32 = ctypes.windll.crypt32
    operation = crypt32.CryptUnprotectData if decrypt else crypt32.CryptProtectData
    description = None if decrypt else ctypes.c_wchar_p("ClipDownloader YouTube")
    arguments = ([ctypes.byref(input_blob), None, None, None, None, 0, ctypes.byref(output_blob)]
                 if decrypt else
                 [ctypes.byref(input_blob), description, None, None, None, 0,
                  ctypes.byref(output_blob)])
    if not operation(*arguments):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(output_blob.pbData, output_blob.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(output_blob.pbData, ctypes.c_void_p))


def load_token(client_id, path=None):
    try:
        data = json.loads(_protect((path or token_file()).read_bytes(), decrypt=True))
        if data.get("client_id") == client_id and data.get("refresh_token"):
            return data
    except (OSError, ValueError, UnicodeError):
        pass
    return None


def save_token(data, path=None):
    target = path or token_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(f".{os.getpid()}.tmp")
    try:
        temporary.write_bytes(_protect(json.dumps(data).encode("utf-8")))
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def remove_token():
    token_file().unlink(missing_ok=True)


def _post_token(params):
    request = urllib.request.Request(
        TOKEN_URL, urllib.parse.urlencode(params).encode("ascii"),
        {"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 400:
            raise ValueError("Google認証が失効しました。再接続してください。") from error
        raise ValueError(f"Google認証エラー: HTTP {error.code}") from error


def authorize(client, scope=SCOPE, path=None):
    """Open a browser and receive the authorization code on loopback."""
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
    result = {}

    class Callback(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urllib.parse.urlparse(self.path)
            params = urllib.parse.parse_qs(url.query)
            if url.path != "/oauth2callback" or params.get("state") != [state]:
                self.send_error(400)
                return
            result["code"] = params.get("code", [None])[0]
            result["error"] = params.get("error", [None])[0]
            body = ("<html><meta charset='utf-8'><body>"
                    "ClipDownloaderに戻ってください。この画面は閉じられます。</body></html>")
            encoded = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, *_args):
            pass

    with HTTPServer(("127.0.0.1", 0), Callback) as server:
        server.timeout = 1
        redirect = f"http://127.0.0.1:{server.server_port}/oauth2callback"
        query = urllib.parse.urlencode({
            "client_id": client["client_id"], "redirect_uri": redirect,
            "response_type": "code", "scope": scope, "state": state,
            "access_type": "offline", "prompt": "select_account consent",
            "code_challenge": challenge.decode("ascii").rstrip("="),
            "code_challenge_method": "S256",
        })
        if not webbrowser.open(f"{AUTH_URL}?{query}"):
            raise OSError("ブラウザを開けませんでした。")
        deadline = time.monotonic() + 180
        while "code" not in result and "error" not in result and time.monotonic() < deadline:
            server.handle_request()
    if result.get("error"):
        raise ValueError("Google認証がキャンセルされました。")
    if not result.get("code"):
        raise TimeoutError("Google認証が時間内に完了しませんでした。")
    token = _post_token({
        "client_id": client["client_id"], "client_secret": client["client_secret"],
        "code": result["code"], "code_verifier": verifier,
        "redirect_uri": redirect, "grant_type": "authorization_code",
    })
    if not token.get("refresh_token"):
        raise ValueError("更新用トークンを取得できませんでした。Googleのアクセス許可を確認してください。")
    token["client_id"] = client["client_id"]
    token["expires_at"] = time.time() + token.get("expires_in", 3600)
    token["scope"] = token.get("scope", scope)
    save_token(token, path)
    return token


class YouTubeAccount:
    def __init__(self, client, token_path=None, scope=SCOPE):
        self.token_path, self.scope = token_path, scope
        self.likes_playlist_id = None
        self.client = client
        self.token = load_token(client["client_id"], token_path)

    def connect(self):
        self.token = authorize(self.client, self.scope, self.token_path)

    def _access_token(self):
        if not self.token:
            raise ValueError("先にGoogleアカウントへ接続してください。")
        if self.token.get("expires_at", 0) <= time.time() + 60:
            new = _post_token({
                "client_id": self.client["client_id"],
                "client_secret": self.client["client_secret"],
                "refresh_token": self.token["refresh_token"],
                "grant_type": "refresh_token",
            })
            self.token.update(new)
            self.token["expires_at"] = time.time() + new.get("expires_in", 3600)
            save_token(self.token, self.token_path)
        return self.token["access_token"]

    def get(self, endpoint, **params):
        url = API_URL + endpoint + "?" + urllib.parse.urlencode(params)
        request = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {self._access_token()}"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 401:
                raise ValueError("YouTube認証が失効しました。再接続してください。") from error
            if error.code == 403:
                raise ValueError("YouTubeへのアクセスが拒否されました。APIの有効化と許可を確認してください。") from error
            raise ValueError(f"YouTube APIエラー: HTTP {error.code}") from error

    def channel(self):
        items = self.get("channels", part="snippet,contentDetails", mine="true", maxResults=1).get("items", [])
        if not items:
            raise ValueError("このGoogleアカウントにYouTubeチャンネルが見つかりません。")
        self.likes_playlist_id = items[0].get("contentDetails", {}).get("relatedPlaylists", {}).get("likes")
        return items[0]["snippet"].get("title", "YouTubeアカウント")

    def likes(self, page=None):
        if self.likes_playlist_id:
            return self.playlist_items(self.likes_playlist_id, page)
        params = {"part": "snippet", "myRating": "like", "maxResults": 50}
        if page:
            params["pageToken"] = page
        return self.get("videos", **params)

    def playlists(self, page=None):
        params = {"part": "snippet,contentDetails", "mine": "true", "maxResults": 50}
        if page:
            params["pageToken"] = page
        return self.get("playlists", **params)

    def playlist_items(self, playlist_id, page=None):
        params = {"part": "snippet,contentDetails", "playlistId": playlist_id, "maxResults": 50}
        if page:
            params["pageToken"] = page
        return self.get("playlistItems", **params)
