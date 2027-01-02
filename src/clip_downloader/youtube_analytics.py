"""Read-only video retention. Never share token files with publishing or playlists."""

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta

from clip_downloader.youtube_account import SCOPE, YouTubeAccount, read_client, token_file

SCOPES = SCOPE + " https://www.googleapis.com/auth/yt-analytics.readonly"


def analytics_file():
    return token_file().with_name("youtube-analytics-token.dat")


def analytics_account(path, connect=False):
    client = YouTubeAccount(read_client(path), analytics_file(), SCOPES)
    if connect:
        client.connect()
    if not set(SCOPES.split()).issubset((client.token or {}).get("scope", "").split()):
        raise ValueError("「分析用に接続」でYouTubeと分析レポートの閲覧を許可してください。")
    return client


def video_id(text):
    value = text.strip()
    if re.fullmatch(r"[\w-]{11}", value, re.ASCII):
        return value
    url = urllib.parse.urlsplit(value)
    candidate = ""
    if url.hostname in ("youtube.com", "www.youtube.com", "m.youtube.com"):
        if url.path == "/watch":
            candidate = urllib.parse.parse_qs(url.query).get("v", [""])[0]
        elif url.path.startswith(("/shorts/", "/live/", "/embed/")):
            candidate = url.path.split("/")[2]
    elif url.hostname == "youtu.be":
        candidate = url.path.strip("/")
    if not re.fullmatch(r"[\w-]{11}", candidate, re.ASCII):
        raise ValueError("YouTubeの動画URLまたは動画IDを入力してください。")
    return candidate


def query(client, params):
    url = "https://youtubeanalytics.googleapis.com/v2/reports?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + client._access_token()})
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            result = json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == 403 and b"SERVICE_DISABLED" in exc.read():
            raise ValueError("Google CloudでYouTube Analytics APIを有効にしてください。") from None
        if exc.code in (401, 403):
            raise ValueError(
                "分析の閲覧権限と接続先を確認し、分析用に再接続してください。"
            ) from None
        raise ValueError(f"YouTube Analytics API エラー HTTP {exc.code}") from None
    names = [h["name"] for h in result.get("columnHeaders", [])]
    return [dict(zip(names, row, strict=True)) for row in result.get("rows", [])]


def retention(client, text):
    vid = video_id(text)
    channels = client.get("channels", part="snippet", mine="true").get("items", [])
    items = client.get("videos", part="snippet,contentDetails", id=vid).get("items", [])
    if not items or len(channels) != 1 or items[0]["snippet"]["channelId"] != channels[0]["id"]:
        raise ValueError("分析用の接続先チャンネルと動画の所有者を確認してください。")
    video = items[0]
    snippet = video["snippet"]
    start = datetime.fromisoformat(snippet["publishedAt"]) - timedelta(hours=8)
    end = datetime.now(UTC).date()
    duration = re.fullmatch(
        r"P(?:(\d+)D)?T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", video["contentDetails"]["duration"]
    )
    if not duration:
        raise ValueError("動画の長さを取得できません。")
    d, h, m, s = map(int, duration.groups("0"))
    seconds = d * 86400 + h * 3600 + m * 60 + s
    params = {
        "ids": "channel==MINE",
        "filters": "video==" + vid,
        "startDate": str(start.date()),
        "endDate": str(end),
    }
    points = query(
        client,
        dict(
            params,
            dimensions="elapsedVideoTimeRatio",
            metrics="audienceWatchRatio",
            sort="elapsedVideoTimeRatio",
        ),
    )
    summary = query(
        client,
        dict(
            params,
            metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage",
        ),
    )
    return {
        "channel": channels[0]["snippet"]["title"],
        "video": vid,
        "title": snippet["title"],
        "seconds": seconds,
        "start": params["startDate"],
        "end": params["endDate"],
        "points": points,
        "summary": summary,
    }


def report_text(report):
    lines = [
        report["channel"] + " ／ " + report["title"],
        f"指定期間 {report['start']} ～ {report['end']}（直近は未集計の場合があります）",
    ]
    if report["summary"]:
        r = report["summary"][0]
        lines.append(
            f"再生 {r['views']:,}回　視聴時間 {r['estimatedMinutesWatched'] / 60:.1f}時間　平均 {r['averageViewDuration']}秒（{r['averageViewPercentage']:.1f}%）"
        )
    if not report["points"]:
        lines.append("視聴者維持率はまだ取得できません。後ほど再取得してください。")
    else:
        lines.append("動画内の時刻（概算）　視聴者維持率")
        for row in report["points"]:
            sec = round(report["seconds"] * row["elapsedVideoTimeRatio"])
            lines.append(f"{sec // 60:02}:{sec % 60:02}　　　 {row['audienceWatchRatio']:.1%}")
    return "\n".join(lines)
