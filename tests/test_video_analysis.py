import tempfile
import tkinter as tk
import unittest
from datetime import UTC, datetime
from pathlib import Path
from tkinter import ttk
from unittest.mock import Mock, patch

from clip_downloader import video_analysis as data
from clip_downloader.video_analysis_ui import AnalyticsPage

FIRST = "abcdefghijk"
OTHER = "ABCDEFGHIJ2"


def row(vid, day):
    return {
        "id": vid,
        "snippet": {
            "channelId": "c",
            "publishedAt": f"2026-12-{day}T12:00:00Z",
            "title": "New Title" if vid == FIRST else "別の投稿",
        },
        "statistics": {"viewCount": "37"},
        "status": {"privacyStatus": "public"},
    }


def report(vid):
    return {
        "video": vid,
        "channel": "demo",
        "title": "example",
        "seconds": 300,
        "points": [
            {"elapsedVideoTimeRatio": 0.01, "audienceWatchRatio": 1.1},
            {"elapsedVideoTimeRatio": 0.5, "audienceWatchRatio": 0.45},
        ],
        "summary": [
            {
                "views": 20,
                "averageViewDuration": 151,
                "averageViewPercentage": 50.3,
                "estimatedMinutesWatched": 50,
            }
        ],
        "start": "2026-01-01",
        "end": "2026-12-31",
    }


class AnalysisTests(unittest.TestCase):
    def test_list_and_search(self):
        api = Mock()
        channel = {
            "id": "c",
            "snippet": {"title": "Channel"},
            "contentDetails": {"relatedPlaylists": {"uploads": "list"}},
        }
        api.get.side_effect = [
            {"items": [channel]},
            {"items": [row(OTHER, 20)]},
            {"items": [row(FIRST, 21), row(OTHER, 20)]},
        ]

        def entry(vid):
            return {"contentDetails": {"videoId": vid}}

        api.playlist_items.side_effect = [
            {"items": [entry(OTHER)], "nextPageToken": "p2"},
            {"items": [entry(FIRST), entry(OTHER)]},
        ]
        cid, name, items = data.uploads(api)
        self.assertEqual((cid, name), ("c", "Channel"))
        self.assertEqual([r["id"] for r in items], [FIRST, OTHER])
        api.playlist_items.assert_called_with("list", "p2")
        self.assertEqual(data.matches(items, "new title"), items[:1])
        self.assertEqual(data.matches(items, "https://youtu.be/" + OTHER), items[1:])
        self.assertFalse(data.matches(items, "missing"))

    @patch.object(data.youtube_publish, "verify")
    @patch.object(data.youtube_publish, "account")
    def test_comments(self, account, verify):
        client = account.return_value
        top = {
            "textDisplay": "Hello",
            "publishedAt": "2026-12-21T00:00:00Z",
            "authorDisplayName": "Viewer",
        }
        client.get.return_value = {
            "items": [{"snippet": {"topLevelComment": {"snippet": top}}}],
            "nextPageToken": "next",
        }
        result = data.comments("c", FIRST, "second")
        verify.assert_called_once_with(client, "c")
        self.assertEqual(result, ([("2026-12-21", "Viewer", "Hello")], "next"))
        self.assertEqual(client.get.call_args.kwargs["pageToken"], "second")
        verify.side_effect = ValueError()
        with self.assertRaises(ValueError):
            data.comments("wrong", FIRST)
        client.get.assert_called_once()

    @patch.object(data, "retention")
    def test_report_cache(self, fetch):
        fetch.return_value = report(FIRST)
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(data, "token_file", return_value=Path(tmp) / "t.dat"),
        ):
            data.cache_report(None, "a", FIRST)
            self.assertEqual(data.cache_report(None, "a", FIRST)[2], "保存済み")
            self.assertEqual(fetch.call_count, 1)
            data.cache_report(None, "b", FIRST)
            self.assertEqual(fetch.call_count, 2)
            data.cache_report(None, "a", FIRST, True)
            self.assertEqual(fetch.call_count, 3)
            fetch.side_effect = OSError()
            self.assertIn("前回値", data.cache_report(None, "a", FIRST, True)[2])
            with self.assertRaises(OSError):
                data.cache_report(None, "a", OTHER)

    @patch.object(data, "retention")
    def test_pending_expires(self, fetch):
        fetch.return_value = {**report(FIRST), "points": []}
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(data, "token_file", return_value=Path(tmp) / "t.dat"),
            patch.object(data.time, "time", return_value=1000) as now,
        ):
            data.cache_report(None, "a", FIRST)
            now.return_value = 1601
            data.cache_report(None, "a", FIRST)
            self.assertEqual(fetch.call_count, 2)

    def test_selection_and_stale_results(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        notebook = ttk.Notebook(root)
        page = AnalyticsPage(notebook, tk.StringVar(root))
        page.loaded = 100
        page.rows = [
            {
                "id": vid,
                "published": datetime.now(UTC),
                "views": 1,
                "privacy": "public",
                "title": vid,
                "likes": 0,
                "comments": 3,
            }
            for vid in (FIRST, OTHER)
        ]
        page.filter()
        self.assertEqual(page.selected, FIRST)
        old = page.request
        page.search.set(OTHER)
        self.assertEqual(page.selected, OTHER)
        page.events.put((page.generation, old, "report", (report(FIRST), 100, "test")))
        page.poll()
        self.assertIsNone(page.report)
        page.events.put((page.generation, page.request, "report", (report(OTHER), 100, "test")))
        page.poll()
        self.assertEqual(page.values[1]["text"], "2:31")
        page.positions = [(32, 35, 150, 0.45)]
        with patch("clip_downloader.video_analysis_ui.webbrowser.open") as play:
            page.play(Mock(x=31))
            play.assert_called_once_with(f"https://www.youtube.com/watch?v={OTHER}&t=150s")
        page.search.set("no matches")
        self.assertIsNone(page.selected)
        self.assertFalse(page.positions)

    @patch("clip_downloader.video_analysis.urllib.request.urlopen")
    def test_private_thumbnail_and_local_reuse(self, fetch):
        import io

        from PIL import Image

        stream = io.BytesIO()
        Image.new("RGB", (320, 180), "red").save(stream, "JPEG")
        stream.seek(0)
        fetch.return_value = stream
        info = {"thumb": "https://i9.ytimg.com/vi/example/mqdefault.jpg"}
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(data, "token_file", return_value=Path(tmp) / "t.dat"),
        ):
            for _ in range(2):
                self.assertEqual(data.thumbnail("c", info).size, (160, 90))
            self.assertIsNone(data.thumbnail("c", {"thumb": "https://example.com/thumb"}))
            fetch.assert_called_once()
