import json
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from clip_downloader.analysis_history import review_in_codex
from clip_downloader.app import Application
from clip_downloader.codex_settings import review_options


class CodexSettingsTests(unittest.TestCase):
    def test_defaults_validation_and_saved_app_options(self):
        self.assertEqual(review_options(), {'model': 'gpt-6.1-sol', 'reasoning_effort': 'medium'})
        with self.assertRaises(ValueError):
            review_options('bad name', 'high')
        with self.assertRaises(ValueError):
            review_options('gpt-6.1-sol', 'invalid')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'settings.json'
            with patch('clip_downloader.app.settings_file', return_value=path):
                root = tk.Tk()
                try:
                    app = Application(root)
                    self.assertEqual(app.codex_review, review_options())
                    app.codex_model.set('gpt-6-sol')
                    app.codex_effort.set('high')
                    app.save_codex_options()
                    expected = {'model': 'gpt-6-sol', 'reasoning_effort': 'high'}
                    self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['codex_review'], expected)
                    self.assertEqual(app.analysis_history.review_options(), expected)
                    with patch.object(app, 'save_settings', return_value=False):
                        app.codex_model.set('gpt-6.1-sol')
                        app.save_codex_options()
                    self.assertEqual(app.codex_review, expected)
                finally:
                    for task in root.tk.call('after', 'info'):
                        root.after_cancel(task)
                    root.destroy()
                root = tk.Tk()
                try:
                    restored = Application(root)
                    self.assertEqual(restored.codex_model.get(), 'gpt-6-sol')
                    self.assertEqual(restored.codex_effort.get(), 'high')
                finally:
                    for task in root.tk.call('after', 'info'):
                        root.after_cancel(task)
                    root.destroy()

    def test_bridge_passes_explicit_model_and_effort(self):
        process = MagicMock()
        process.__enter__.return_value = process
        process.stdout = [json.dumps({'type': 'done', 'report': '/mnt/c/tmp/report.txt'})]
        process.wait.return_value = 0
        with patch('clip_downloader.analysis_history.subprocess.Popen', return_value=process) as spawn:
            review_in_codex('C:/tmp/analysis.json', '/home/test/studio', lambda _: None,
                            model='gpt-6.1-sol', reasoning_effort='high')
        command = spawn.call_args.args[0]
        self.assertEqual(command[-4:], ['--model', 'gpt-6.1-sol', '--reasoning-effort', 'high'])


if __name__ == '__main__':
    unittest.main()
