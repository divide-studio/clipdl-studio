import threading
import time
import tkinter as tk
import unittest
from datetime import date, timedelta
from tkinter import ttk
from unittest.mock import patch

from clip_downloader.research import (
    CUSTOM_PERIOD,
    MetadataCache,
    ResearchReport,
    ResearchTab,
    parse_period_dates,
    research_videos,
    search_plan,
)
from clip_downloader.search import SearchResult, search_videos


class ResearchTests(unittest.TestCase):
    def test_month_and_day_period_input(self):
        self.assertEqual(parse_period_dates("2023-01", "2023-03"),
                         (date(2023, 1, 1), date(2023, 3, 31)))
        self.assertEqual(parse_period_dates("2024-02", "2024-02"),
                         (date(2024, 2, 1), date(2024, 2, 29)))
        self.assertEqual(parse_period_dates("2023-01-15", "2023-03-02"),
                         (date(2023, 1, 15), date(2023, 3, 2)))
        for first, last in [("", "2023-03"), ("2023-13", "2023-03"),
                            ("2023-02-29", "2023-03")]:
            with self.assertRaises(ValueError):
                parse_period_dates(first, last)

    def test_custom_period_plan_and_invalid_bounds(self):
        today = date(2026, 11, 19)
        plan = search_plan("ホロライブ", None, today,
                           start_date=date(2023, 1, 1), end_date=date(2023, 3, 31))
        self.assertEqual(len(plan), 14)
        self.assertIn("after:2022-12-31", plan[0][0])
        self.assertIn("before:2023-04-01", plan[-1][0])
        plan = search_plan("ホロライブ", None, today,
                           start_date=date(2024, 2, 29), end_date=date(2024, 2, 29))
        self.assertEqual(len(plan), 2)
        self.assertIn("after:2024-02-28 before:2024-03-01", plan[0][0])
        with patch("clip_downloader.research.search_videos") as search:
            for first, last in [(date(2023, 4, 1), date(2023, 1, 1)),
                                (date(2023, 1, 1), None), (None, date(2023, 1, 1)),
                                (date(2027, 1, 1), date(2027, 2, 1))]:
                with self.assertRaises(ValueError):
                    research_videos("ホロライブ", today=today, start_date=first, end_date=last)
            search.assert_not_called()

    def test_custom_period_filters_upload_dates_including_both_endpoints(self):
        dates = ["20221231", "20230101", "20230215", "20230331", "20230401", None]
        rows = [SearchResult(f"clip{i:07}", "Clip", "Channel", 60) for i in range(len(dates))]
        with patch("clip_downloader.research.search_videos", return_value=rows), \
             patch("clip_downloader.research.fetch_video_metadata",
                   side_effect=[{"upload_date": value} for value in dates]):
            report = research_videos("ホロライブ", today=date(2026, 11, 19),
                                     start_date=date(2023, 1, 1), end_date=date(2023, 3, 31))
        self.assertEqual((report.checked, report.matched, report.undated), (6, 3, 1))

    def test_search_plan_covers_entire_period_in_both_orders(self):
        today = date(2026, 11, 19)
        for days in (7, 30, 90):
            plan = search_plan("ホロライブ", days, today)
            self.assertEqual(len(plan), 14)
            previous_end = today - timedelta(days=days - 1)
            for index in range(0, 14, 2):
                terms, popular = plan[index]
                self.assertFalse(popular)
                self.assertEqual(plan[index + 1], (terms, True))
                after = date.fromisoformat(terms.split("after:")[1].split()[0])
                before = date.fromisoformat(terms.split("before:")[1])
                self.assertEqual(after + timedelta(days=1), previous_end)
                self.assertGreater(before, previous_end)
                previous_end = before
            self.assertEqual(previous_end, today + timedelta(days=1))
        self.assertEqual(len(search_plan("ホロライブ", None, today)), 2)

    def test_multiple_windows_dedup_ranking_and_cached_metadata(self):
        rows = [SearchResult(f"clip{i:07}", f"Clip {i}", "Same name", 60)
                for i in range(4)]
        # One channel uploads three high-view clips; two channels cover the other stream.
        metadata = {row.url: {
            "upload_date": "20261101", "channel_id": "channel-a" if i < 3 else "channel-b",
            "view_count": 1_000_000 if i < 3 else 10,
            "description": "https://youtu.be/source00001" + (
                "\nhttps://youtu.be/source00002" if i in (0, 3) else "")}
            for i, row in enumerate(rows)}
        # Remove the fourth clip's link to the heavily clipped single-channel source.
        metadata[rows[3].url]["description"] = "https://youtu.be/source00002"
        metadata.update({f"https://www.youtube.com/watch?v=source0000{i}":
                         {"title": f"Stream {i}"} for i in (1, 2)})
        results = [[rows[0]], [rows[0], rows[1]], [rows[2]], [rows[3]]] + [[]] * 10
        cache = MetadataCache()
        with patch("clip_downloader.research.search_videos", side_effect=results * 2) as search, \
             patch("clip_downloader.research.fetch_video_metadata",
                   side_effect=metadata.__getitem__) as fetch:
            first = research_videos("ホロライブ", 10, 30, today=date(2026, 11, 19), cache=cache)
            second = research_videos("ホロライブ", 10, 30, today=date(2026, 11, 19), cache=cache)
        self.assertEqual((first.found, first.checked, first.searches), (4, 4, 14))
        self.assertEqual(first.groups[0].id, "source00002")
        self.assertEqual(first.groups[0].channel_count, 2)
        self.assertEqual(first.groups[1].channel_count, 1)
        self.assertEqual(len(first.groups[1].evidence), 3)
        self.assertEqual((fetch.call_count, search.call_count), (6, 28))
        self.assertEqual((second.fetched, second.cached), (0, 6))
        self.assertTrue(all("after:" in call.args[0] for call in search.call_args_list))
        self.assertTrue(any(call.kwargs["popularity"] for call in search.call_args_list))

    def test_partial_search_failure_and_stop_searching(self):
        row = SearchResult("clipvideo01", "Clip", "Channel", 60)
        with patch("clip_downloader.research.search_videos", side_effect=[OSError(), [row]]), \
             patch("clip_downloader.research.fetch_video_metadata", return_value={}):
            report = research_videos("ホロライブ", 10, None)
        self.assertEqual((report.search_failed, report.checked), (1, 1))
        with patch("clip_downloader.research.search_videos", side_effect=OSError()), \
             self.assertRaisesRegex(RuntimeError, "すべての検索"):
            research_videos("ホロライブ", 10, None)
        stop = threading.Event()

        def search(*_, **__):
            stop.set()
            return [row]

        with patch("clip_downloader.research.search_videos", side_effect=search) as mock:
            report = research_videos("ホロライブ", 10, 30, stop=stop)
        self.assertEqual(mock.call_count, 1)
        self.assertTrue(report.stopped)

    def test_late_candidate_is_ranked_before_title_lookup_limit(self):
        rows = [SearchResult(f"clip{i:07}", f"Clip {i}", "Channel", 60) for i in range(60)]
        metadata = {row.url: {
            "upload_date": "20261101", "channel_id": f"channel-{i}",
            "description": f"https://youtu.be/source{min(i, 55):05}"}
            for i, row in enumerate(rows)}
        batches = [rows[i:i + 10] for i in range(0, 60, 10)] + [[]] * 8

        def fetch(url):
            return metadata.get(url, {"title": "Stream"})

        with patch("clip_downloader.research.search_videos", side_effect=batches), \
             patch("clip_downloader.research.fetch_video_metadata", side_effect=fetch) as mock:
            report = research_videos("ホロライブ", 10, 30, today=date(2026, 11, 19))
        self.assertEqual(len(report.groups), 56)
        self.assertEqual(report.groups[0].id, "source00055")
        self.assertEqual(report.groups[0].channel_count, 5)
        self.assertEqual(mock.call_count, 110)  # 60 clips + titles of the ranked top 50.

    def test_metadata_cache_expiry(self):
        cache = MetadataCache()
        row = SearchResult("clipvideo01", "Clip", "Channel", 60)
        with patch("clip_downloader.research.time.monotonic", return_value=100), \
             patch("clip_downloader.research.search_videos", return_value=[row]), \
             patch("clip_downloader.research.fetch_video_metadata", return_value={}) as fetch:
            research_videos("ホロライブ", 10, None, cache=cache)
            research_videos("ホロライブ", 10, None, cache=cache)
            self.assertEqual(fetch.call_count, 1)
        with patch("clip_downloader.research.time.monotonic", return_value=1901), \
             patch("clip_downloader.research.search_videos", return_value=[row]), \
             patch("clip_downloader.research.fetch_video_metadata", return_value={}) as fetch:
            research_videos("ホロライブ", 10, None, cache=cache)
            self.assertEqual(fetch.call_count, 1)

    def test_grouping_dates_channel_identity_and_evidence(self):
        rows = [SearchResult(f"clipvideo0{i:02}", f"Clip {i}", "Same name", 60)
                for i in range(7)]
        metadata = {
            rows[0].url: {"upload_date": "20261118", "channel_id": "channel-a",
                          "view_count": 100, "description":
                          "元配信 https://youtu.be/source00001\nhttps://youtu.be/source00001?t=3"},
            rows[1].url: {"upload_date": "20261117", "channel_id": "channel-b",
                          "view_count": 200, "description": "元配信 https://youtu.be/source00001"},
            rows[2].url: {"upload_date": "20261116", "channel_id": "channel-a",
                          "description": "元配信 https://youtu.be/source00001\n"
                          "別の配信 https://youtu.be/source00002"},
            rows[3].url: {"upload_date": "20250101", "description":
                          "https://youtu.be/oldsource01"},
            rows[4].url: {"description": "https://youtu.be/unknown0001"},
            rows[5].url: {"upload_date": "20270101", "description":
                          "https://youtu.be/futuresrc01"},
            "https://www.youtube.com/watch?v=source00001": {"title": "元配信1", "channel": "配信者"},
            "https://www.youtube.com/watch?v=source00002": {"title": "元配信2"},
        }

        def fetch(url):
            if url == rows[6].url:
                raise OSError("unavailable")
            return metadata[url]

        with patch("clip_downloader.research.search_videos", return_value=rows + [rows[0]]), \
             patch("clip_downloader.research.fetch_video_metadata", side_effect=fetch):
            report = research_videos("ホロライブ", 10, 30, today=date(2026, 11, 19))
        self.assertEqual((report.checked, report.matched, report.failed, report.undated),
                         (7, 3, 1, 1))
        first, second = report.groups
        self.assertEqual(first.title, "元配信1")
        self.assertEqual(first.channel_count, 2)
        self.assertEqual(len(first.evidence), 3)
        self.assertEqual(first.views, 300)
        self.assertIn("元配信", first.evidence[rows[0].id].context)
        self.assertEqual(len(second.evidence), 1)

    def test_stop_keeps_partial_results_and_missing_source_metadata(self):
        stop = threading.Event()
        rows = [SearchResult("clipvideo01", "Clip", "Channel", 60)] * 2

        def fetch(_):
            stop.set()
            return {"description": "https://youtu.be/source00001"}

        with patch("clip_downloader.research.search_videos", return_value=rows), \
             patch("clip_downloader.research.fetch_video_metadata", side_effect=fetch) as mock:
            report = research_videos("ホロライブ", 10, None, stop=stop)
        self.assertTrue(report.stopped)
        self.assertEqual(mock.call_count, 1)
        self.assertEqual(len(report.groups), 1)
        self.assertEqual(report.groups[0].channel_count, 0)
        self.assertEqual(len(report.groups[0].evidence), 1)

    def test_invalid_input_and_bounded_links(self):
        with patch("clip_downloader.research.search_videos") as search:
            for query, limit, days in [("", 10, 30), ("x", 100, 30), ("x", 10, 1)]:
                with self.assertRaises(ValueError):
                    research_videos(query, limit, days)
            search.assert_not_called()
        row = SearchResult("clipvideo01", "Clip", "Channel", 60)
        description = "\n".join(f"https://youtu.be/source00{i:03}" for i in range(10))
        with patch("clip_downloader.research.search_videos", return_value=[row]), \
             patch("clip_downloader.research.fetch_video_metadata", return_value={
                 "description": description}):
            report = research_videos("ホロライブ", 10, None)
        self.assertEqual(len(report.groups), 5)
        self.assertEqual(report.truncated, 5)

    def test_newest_search_uses_filtered_url(self):
        with patch("clip_downloader.search.yt_dlp.YoutubeDL") as factory:
            factory.return_value.__enter__.return_value.extract_info.return_value = {}
            search_videos("ホロライブ 切り抜き", 10, newest=True)
            target = factory.return_value.__enter__.return_value.extract_info.call_args.args[0]
            self.assertIn("sp=CAISAhAB", target)
            self.assertEqual(factory.call_args.args[0]["playlistend"], 10)
            search_videos("ホロライブ 切り抜き", 20, popularity=True)
            target = factory.return_value.__enter__.return_value.extract_info.call_args.args[0]
            self.assertIn("sp=CAMSAhAB", target)


class ResearchGuiTests(unittest.TestCase):
    def test_custom_period_validation_and_worker_arguments(self):
        root = tk.Tk()
        notebook = ttk.Notebook(root)
        notebook.pack(fill="both", expand=True)
        tab = ResearchTab(notebook, lambda _: None, lambda _: None)
        try:
            tab.period.set(CUSTOM_PERIOD)
            tab.start_date.set("2023-01")
            tab.end_date.set("2023-03")
            self.assertIn("2023-01-01 〜 2023-03-31", tab.scope.get())
            with patch("clip_downloader.research.research_videos",
                       return_value=ResearchReport()) as research:
                tab.start()
                self.wait(root, tab)
            self.assertEqual(research.call_args.kwargs["start_date"], date(2023, 1, 1))
            self.assertEqual(research.call_args.kwargs["end_date"], date(2023, 3, 31))
            tab.start_date.set("2023-04")
            tab.start()
            self.assertFalse(tab.busy)
            self.assertIn("開始日は終了日以前", tab.status.get())
            tab.start_date.set("2023-03-31")
            tab.end_date.set("2023-03-31")
            self.assertIn("最大20本", tab.scope.get())
            tab.period.set("直近30日")
            self.assertIn("最大140本", tab.scope.get())
            self.assertEqual(tab.selected_period(), (30, None, None))
        finally:
            root.destroy()

    def test_async_cancel_evidence_transfer_and_retry(self):
        root = tk.Tk()
        notebook = ttk.Notebook(root)
        notebook.pack(fill="both", expand=True)
        received, queued = [], []
        tab = ResearchTab(notebook, received.extend, queued.extend)
        release = threading.Event()
        entered = threading.Event()
        row = SearchResult("clipvideo01", "切り抜き", "Channel", 60)
        try:
            self.assertIn("最大140本", tab.scope.get())
            tab.limit.set("20")
            self.assertIn("最大280本", tab.scope.get())
            def fetch(_):
                entered.set()
                release.wait(3)
                return {"description": "元動画 https://youtu.be/source00001",
                        "channel_id": "channel-a"}

            with patch("clip_downloader.research.search_videos", return_value=[row]), \
                 patch("clip_downloader.research.fetch_video_metadata", side_effect=fetch):
                tab.period.set("全期間")
                self.assertIn("最大40本", tab.scope.get())
                tab.start()
                root.update()
                self.assertTrue(tab.busy)
                self.assertTrue(entered.wait(2))
                tab.cancel()
                release.set()
                self.wait(root, tab)
            self.assertIn("停止", tab.status.get())
            self.assertTrue(tab.rows)
            tab.table.selection_set("source00001")
            tab.selected()
            self.assertEqual(tab.evidence_table.get_children(), (row.id,))
            tab.add_selected()
            tab.queue_selected()
            self.assertEqual(received, ["https://www.youtube.com/watch?v=source00001"])
            self.assertEqual(queued, received)
            tab.evidence_table.selection_set(row.id)
            with patch("clip_downloader.research.SourceDialog") as dialog:
                tab.show_evidence()
                self.assertEqual(dialog.call_args.args[1].id, row.id)
            with patch("clip_downloader.research.research_videos", side_effect=OSError("offline")):
                tab.start()
                self.wait(root, tab)
            self.assertIn("offline", tab.status.get())
            self.assertFalse(tab.start_button.instate(["disabled"]))
            self.assertFalse(tab.rows)
            self.assertTrue(tab.action_buttons[0].instate(["disabled"]))
            tab.frame.destroy()
            self.assertTrue(tab.stop.is_set())
            self.assertTrue(tab.closed)
        finally:
            release.set()
            root.destroy()

    def wait(self, root, tab):
        deadline = time.monotonic() + 5
        while tab.busy and time.monotonic() < deadline:
            root.update()
            tab.poll()
            time.sleep(.01)
        self.assertFalse(tab.busy)


if __name__ == "__main__":
    unittest.main()
