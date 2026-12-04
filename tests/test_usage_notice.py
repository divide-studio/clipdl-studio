import json
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from clip_downloader.app import Application
from clip_downloader.usage_notice import NOTICE_VERSION


class UsageNoticeTests(unittest.TestCase):
    def test_confirmation_persistence_failure_and_reopen(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Path(directory) / "settings.json"
            with patch("clip_downloader.app.settings_file", return_value=settings):
                root = tk.Tk()
                app = Application(root)
                try:
                    app.show_usage_notice()
                    first = app.usage_notice
                    app.show_usage_notice()
                    self.assertIs(app.usage_notice, first)
                    first.window.destroy()
                    self.assertEqual(app.usage_notice_version, 0)
                    app.show_usage_notice()
                    with patch.object(app, "save_settings", return_value=False):
                        app.usage_notice.confirm()
                    self.assertEqual(app.usage_notice_version, 0)
                    self.assertTrue(app.usage_notice.window.winfo_exists())
                    self.assertTrue(app.usage_notice.status.get())
                    app.usage_notice.confirm()
                    self.assertFalse(app.usage_notice.window.winfo_exists())
                    self.assertEqual(json.loads(settings.read_text(encoding="utf-8"))["usage_notice_version"], NOTICE_VERSION)
                    app.show_usage_notice()
                    root.update()
                    self.assertTrue(app.usage_notice.window.winfo_exists())
                    self.assertEqual(app.usage_notice.text.cget("state"), "disabled")
                finally:
                    for task in root.tk.call("after", "info"):
                        root.after_cancel(task)
                    root.destroy()
