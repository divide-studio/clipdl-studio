import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from clip_downloader.note_manual import (
    GUIDE,
    ManualEditor,
    article,
    changes,
    check_target,
    editor_worker,
    sync_draft,
)

URL = "https://editor.note.com/notes/n123abc/edit/"


class ManualTests(unittest.TestCase):
    @patch("webview.start")
    @patch("webview.create_window")
    def test_isolated_profile(self, create_window, start):
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory) / "note-webview2"
            editor_worker(Mock(), URL, profile)
            self.assertEqual(create_window.call_args.args[1], URL)
            self.assertIs(start.call_args.kwargs["private_mode"], False)
            self.assertEqual(start.call_args.kwargs["storage_path"], str(profile))

    def test_existing(self):
        self.assertEqual(check_target(URL, ("", ""), None), "n123abc")
        previous = {"key": "n123abc", "text": GUIDE}
        self.assertEqual(check_target(URL, article(GUIDE), previous), "n123abc")
        for url, remote, old in [
            (URL, article(GUIDE), None),
            (URL.replace("abc", "xyz"), article(GUIDE), previous),
            (URL, article(GUIDE + "編集"), previous),
            (URL.replace("note.com", "note.com.example.org"), ("", ""), None),
            (URL+"?redirect=foo", ("", ""), None),
        ]:
            with self.assertRaises(ValueError):
                check_target(url, remote, old)

    def test_link_is_read_only_and_requires_exact_draft(self):
        window = Mock()
        window.get_current_url.return_value = URL
        window.evaluate_js.return_value = article(GUIDE)
        prev = {"key": "n123abc", "text": GUIDE}
        self.assertEqual(sync_draft(window, prev, GUIDE, True)[0], prev["key"])
        self.assertEqual(window.evaluate_js.call_count, 1)
        for remote in [None, article(GUIDE + "変更"), article(GUIDE.replace("\n\n", "\n"))]:
            window.evaluate_js.reset_mock()
            window.evaluate_js.return_value = remote
            with self.assertRaises(ValueError):
                sync_draft(window, prev, GUIDE, True)
            self.assertEqual(window.evaluate_js.call_count, 1)

    @patch("clip_downloader.note_manual.time.sleep")
    def test_saved_requires_confirmation(self, _sleep):
        window = Mock()
        window.get_current_url.return_value = URL
        prev = {"key": "n123abc", "text": GUIDE}
        changed = GUIDE + "追記"
        calls = [article(GUIDE), True, True, article(changed), "clicked"]
        window.evaluate_js.side_effect = [*calls, "saved"]
        self.assertEqual(sync_draft(window, prev, changed)[0], "n123abc")
        window.evaluate_js.side_effect = [*calls, "changed"]
        with self.assertRaises(ValueError):
            sync_draft(window, prev, changed)

    def test_review(self):
        self.assertIn("+追加", changes(GUIDE, GUIDE+"\n追加"))
        self.assertFalse(changes(GUIDE, GUIDE))
        with self.assertRaises(ValueError):
            article("タイトルだけ")

    def test_window(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "note.json"
            app = ManualEditor(root, path)
            root.update()
            self.assertTrue(app.apply.instate(["disabled"]))
            app.tabs.select(2)
            root.update()
            self.assertTrue(app.apply.instate(["!disabled"]))
            app.worker = Mock()
            app.channel = Mock()
            with patch("tkinter.messagebox.askyesno", return_value=False):
                app.submit()
            app.channel.send.assert_not_called()
            with patch("tkinter.messagebox.askyesno", return_value=True), patch.object(app.window, "after"):
                app.submit()
            app.channel.send.assert_called_once_with((None, GUIDE))
            app.channel.recv.return_value = ("n123abc", "ok")
            app.poll()
            self.assertTrue(app.apply.instate(["disabled"]))
            self.assertEqual(json.loads(path.read_text(encoding="utf8"))["history"][0]["text"], GUIDE)
            app.edit.insert("end", "変更")
            app.submit()
            self.assertEqual(app.channel.send.call_count, 1)
            app.worker = None
            app.close()
            second = ManualEditor(root, path)
            self.assertEqual(second.text(), GUIDE+"変更")
            second.close()
