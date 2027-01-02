"""Channel-scoped, read-only analysis data for ClipDL Studio."""

import hashlib
import io
import json
import os
import re
import time
import urllib.request
from datetime import datetime
from urllib.parse import urlsplit

from PIL import Image, ImageOps

from clip_downloader import youtube_publish
from clip_downloader.youtube_account import token_file
from clip_downloader.youtube_analytics import retention, video_id


def uploads(client):
    channels = client.get("channels", part="snippet,contentDetails", mine="true").get("items", [])
    if len(channels) != 1:
        raise ValueError("分析用にチャンネルを選び直してください。")
    channel = channels[0]
    pid = channel["contentDetails"]["relatedPlaylists"]["uploads"]
    rows = {}
    pages = set()
    page = None
    while True:
        data = client.playlist_items(pid, page)
        ids = [
            item["contentDetails"]["videoId"]
            for item in data.get("items", [])
            if item.get("contentDetails", {}).get("videoId")
        ]
        if ids:
            videos = client.get("videos", part="snippet,statistics,status", id=",".join(ids))
            for item in videos.get("items", []):
                snippet = item["snippet"]
                if snippet["channelId"] != channel["id"] or item["id"] not in ids:
                    continue
                published = datetime.fromisoformat(snippet["publishedAt"])
                stats = item.get("statistics", {})
                rows[item["id"]] = {
                    "id": item["id"],
                    "title": snippet["title"],
                    "published": published,
                    "views": int(stats.get("viewCount", 0)),
                    "likes": stats.get("likeCount"),
                    "comments": stats.get("commentCount"),
                    "privacy": item["status"]["privacyStatus"],
                    "thumb": snippet.get("thumbnails", {}).get("medium", {}).get("url", ""),
                }
        page = data.get("nextPageToken")
        if not page:
            break
        if page in pages:
            raise ValueError("投稿一覧の続きを取得できません。再読み込みしてください。")
        pages.add(page)
    return (
        channel["id"],
        channel["snippet"]["title"],
        sorted(rows.values(), key=lambda row: row["published"], reverse=True),
    )


def matches(rows, text):
    term = text.strip().casefold()
    if not term:
        return rows
    try:
        key = video_id(text).casefold()
    except ValueError:
        key = term
    return [row for row in rows if key == row["id"].casefold() or term in row["title"].casefold()]


def comments(channel, vid, page=None):
    # commentThreads.list requires a different OAuth scope from Analytics.
    # Use the existing publisher solely for GETs, after verifying channel ownership.
    client = youtube_publish.account()
    youtube_publish.verify(client, channel)
    args = {
        "videoId": vid,
        "part": "snippet",
        "order": "time",
        "maxResults": 50,
        "textFormat": "plainText",
    }
    if page:
        args["pageToken"] = page
    result = client.get("commentThreads", **args)
    entries = []
    for item in result.get("items", []):
        top = item["snippet"]["topLevelComment"]["snippet"]
        entries.append(
            (top["publishedAt"][:10], top.get("authorDisplayName", ""), top["textDisplay"])
        )
    return entries, result.get("nextPageToken")


def cache_dir(channel):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", channel):
        raise ValueError("チャンネルを確認してください。")
    return token_file().parent / "video-analysis" / channel


def store(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    try:
        tmp.write_bytes(data)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def cache_report(client, channel, vid, refresh=False):
    path = cache_dir(channel) / (video_id(vid) + ".json")
    previous = None
    try:
        entry = json.loads(path.read_text("utf-8"))
        report = entry["report"]
        if (
            report["video"] == vid
            and isinstance(report["points"], list)
            and isinstance(report["summary"], list)
        ):
            fetched = float(entry["fetched"])
            previous = (report, fetched)
            ttl = 3600 * 4 if report["points"] and report["summary"] else 600
            if not refresh and 0 <= time.time() - fetched < ttl:
                return report, fetched, "保存済み"
    except (OSError, ValueError, TypeError, KeyError):
        pass
    try:
        report = retention(client, vid)
    except (ValueError, OSError):
        if previous:
            return *previous, "更新失敗・前回値"
        raise
    fetched = time.time()
    try:
        store(path, json.dumps({"report": report, "fetched": fetched}).encode())
    except OSError:
        return report, fetched, "取得済み・保存失敗"
    return report, fetched, "取得済み"


def thumbnail(channel, row):
    url = row["thumb"]
    if (
        not url
        or urlsplit(url).scheme != "https"
        or urlsplit(url).hostname
        not in (
            "i.ytimg.com",
            "i1.ytimg.com",
            "i2.ytimg.com",
            "i3.ytimg.com",
            "i4.ytimg.com",
            "i9.ytimg.com",
        )
    ):
        return None
    key = hashlib.sha256(url.encode()).hexdigest()
    path = cache_dir(channel) / (key + ".jpg")
    try:
        if time.time() - path.stat().st_mtime < 86400:
            with Image.open(path) as image:
                return image.convert("RGB")
    except OSError:
        pass
    with urllib.request.urlopen(url, timeout=6) as response:
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        return None
    with Image.open(io.BytesIO(raw)) as image:
        result = ImageOps.fit(image.convert("RGB"), (160, 90))
    blob = io.BytesIO()
    result.save(blob, "JPEG", quality=88)
    try:
        store(path, blob.getvalue())
    except OSError:
        pass
    return result
