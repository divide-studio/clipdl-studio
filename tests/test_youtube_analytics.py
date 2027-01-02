import unittest
from unittest.mock import Mock, patch

from clip_downloader import youtube_analytics as api


class AnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.channel = {"id": "channel", "snippet": {"title": "Demo"}}
        self.video = {
            "snippet": {
                "channelId": "channel",
                "publishedAt": "2026-12-30T18:01:00Z",
                "title": "Test",
            },
            "contentDetails": {"duration": "PT4M45S"},
        }
        self.client.get.side_effect = [{"items": [self.channel]}, {"items": [self.video]}]

    def test_id(self):
        for url in (
            "https://youtu.be/abcdefghijk?t=24",
            "https://www.youtube.com/watch?v=abcdefghijk&list=l",
            "abcdefghijk",
        ):
            self.assertEqual(api.video_id(url), "abcdefghijk")
        with self.assertRaises(ValueError):
            api.video_id("https://example.com/watch?v=abcdefghijk")

    @patch.object(api, "query")
    def test_wrong_channel(self, q):
        self.video["snippet"]["channelId"] = "another"
        with self.assertRaises(ValueError):
            api.retention(self.client, "abcdefghijk")
        q.assert_not_called()

    @patch.object(api, "query", return_value=[])
    def test_no_rows(self, q):
        report = api.retention(self.client, "abcdefghijk")
        self.assertIn("まだ取得できません", api.report_text(report))
        self.assertNotIn("0.0%", api.report_text(report))
        self.assertEqual(q.call_args_list[0].args[1]["filters"], "video==abcdefghijk")

    @patch.object(api, "query")
    def test_retention(self, q):
        q.side_effect = [
            [{"elapsedVideoTimeRatio": 0.2, "audienceWatchRatio": 1.15}],
            [
                {
                    "views": 456,
                    "averageViewDuration": 100,
                    "averageViewPercentage": 35.1,
                    "estimatedMinutesWatched": 760,
                }
            ],
        ]
        result = api.report_text(api.retention(self.client, "abcdefghijk"))
        for expected in ("00:57", "115.0%", "35.1%", "456回"):
            self.assertIn(expected, result)

    @patch.object(api, "read_client")
    @patch.object(api, "YouTubeAccount")
    def test_scopes(self, account, read):
        client = account.return_value
        client.token = {"scope": api.SCOPE}
        with self.assertRaises(ValueError):
            api.analytics_account("path")
        client.token = {"scope": api.SCOPES}
        self.assertIs(api.analytics_account("path", True), client)
        client.connect.assert_called_once()
        self.assertEqual(account.call_args.args[1].name, "youtube-analytics-token.dat")
        self.assertTrue(all(x.endswith(".readonly") for x in api.SCOPES.split()))
