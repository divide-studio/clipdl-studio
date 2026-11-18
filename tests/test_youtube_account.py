import json
import tempfile
import threading
import tkinter as tk
import unittest
import urllib.parse
import urllib.request
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

from clip_downloader.youtube_account import YouTubeAccount, authorize, read_client
from clip_downloader.youtube_tab import YouTubeTab, video_rows

CLIENT = {"client_id": "test.apps.googleusercontent.com", "client_secret": "test-secret"}


class YouTubeAccountTests(unittest.TestCase):
    def test_client_file_requires_desktop_oauth(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "client.json"
            path.write_text(json.dumps({"web": CLIENT}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "デスクトップアプリ"):
                read_client(path)
            path.write_text(json.dumps({"installed": CLIENT}), encoding="utf-8")
            self.assertEqual(read_client(path), CLIENT)

    def test_browser_callback_uses_state_pkce_and_readonly_scope(self):
        urls = []

        def open_browser(url):
            urls.append(url)
            params = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            redirect = params["redirect_uri"][0]
            self.assertEqual(params["scope"], ["https://www.googleapis.com/auth/youtube.readonly"])
            self.assertEqual(params["code_challenge_method"], ["S256"])

            def callback():
                with urllib.request.urlopen(
                    redirect + "?" + urllib.parse.urlencode({
                        "state": params["state"][0], "code": "authorized-code"}), timeout=5
                ) as response:
                    response.read()
            threading.Thread(target=callback, daemon=True).start()
            return True

        with patch("clip_downloader.youtube_account.webbrowser.open", side_effect=open_browser), \
             patch("clip_downloader.youtube_account._post_token", return_value={
                 "access_token": "access", "refresh_token": "refresh", "expires_in": 3600,
             }) as exchange, patch("clip_downloader.youtube_account.save_token") as save:
            token = authorize(CLIENT)
        self.assertEqual(len(urls), 1)
        self.assertEqual(exchange.call_args.args[0]["code"], "authorized-code")
        self.assertTrue(exchange.call_args.args[0]["code_verifier"])
        self.assertEqual(token["client_id"], CLIENT["client_id"])
        save.assert_called_once()

    def test_pages_and_video_urls_ignore_invalid_ids(self):
        with patch("clip_downloader.youtube_account.load_token", return_value={
            "access_token": "test", "refresh_token": "test", "expires_at": 99999999999,
        }):
            account = YouTubeAccount(CLIENT)
        with patch.object(account, "get", return_value={"items": [], "nextPageToken": "next"}) as get:
            self.assertEqual(account.likes("page"), {"items": [], "nextPageToken": "next"})
            self.assertEqual(get.call_args.kwargs["pageToken"], "page")
            get.return_value = {"items": [{"snippet": {"title": "Channel"},
                                           "contentDetails": {"relatedPlaylists": {"likes": "LL123"}}}]}
            account.channel()
            account.likes("next")
            get.assert_called_with("playlistItems", part="snippet,contentDetails", playlistId="LL123",
                                   maxResults=50, pageToken="next")
            account.playlists()
            self.assertEqual(get.call_args.kwargs["mine"], "true")
            account.playlist_items("PL123", "next")
            self.assertEqual(get.call_args.kwargs["playlistId"], "PL123")
        rows = video_rows([
            {"contentDetails": {"videoId": "abcdefghijk"},
             "snippet": {"title": "Valid", "videoOwnerChannelTitle": "Owner"}},
            {"contentDetails": {"videoId": "bad-url"}, "snippet": {"title": "Invalid"}},
        ], playlist=True)
        self.assertEqual(rows, [("abcdefghijk", "Valid", "Owner")])
        from datetime import datetime
        stamp = "2026-01-01T23:45:00Z"
        liked = video_rows([{"contentDetails": {"videoId": "abcdefghijk"},
                             "snippet": {"publishedAt": stamp}}], likes=True)
        self.assertEqual(liked[0][-1], datetime.fromisoformat(stamp).astimezone().strftime("%Y/%m/%d %H:%M"))
        fallback = video_rows([{"id": "abcdefghijk", "snippet": {"publishedAt": stamp}}], likes=True)
        self.assertEqual(fallback[0][-1], "—")

    def test_tab_shows_account_and_adds_selected_video(self):
        root = tk.Tk()
        root.withdraw()
        added = []
        try:
            notebook = ttk.Notebook(root)
            tab = YouTubeTab(notebook, "", lambda: None, added.extend)
            tab.results.put(("refresh", (
                object(), "My Channel",
                {"items": [{"id": "abcdefghijk", "snippet": {"title": "Liked video"}}]},
                {"items": [{"id": "PL123", "snippet": {"title": "My list"},
                            "contentDetails": {"itemCount": 1}}]},
            ), None))
            tab.poll()
            self.assertEqual(tab.account_name.get(), "接続先: My Channel")
            self.assertEqual(tab.playlists_table.item("PL123", "values")[0], "My list")
            tab.likes_table.selection_set("abcdefghijk")
            tab.add_selected(tab.likes_table)
            self.assertEqual(added, ["https://www.youtube.com/watch?v=abcdefghijk"])
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
