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
        with tempfile.TemporaryDirectory(prefix='字幕 test ') as directory:
            path = Path(directory) / 'analysis.json'
            path.write_text(json.dumps({'kind': 'whisper_analysis', 'schema_version': 1,
                                        'segments': [{'id': 'a', 'start': 0, 'end': 2, 'text': '誤字'}]}))

            def execute(command, **kwargs):
                self.assertEqual(command[:2], ['codex.exe', 'exec'])
                self.assertIn('誤字', kwargs['input'].decode('utf-8'))
                self.assertIn('gpt-6.3-astra', command)
                self.assertIn('model_reasoning_effort="high"', command)
                answer = Path(command[command.index('--output-last-message') + 1])
                answer.write_text(json.dumps({'items': [{'id': 'a', 'before': '誤字', 'after': '修正',
                                                         'reason': 'test', 'status': 'fix'}]}))
                return MagicMock(returncode=0, stdout=b'private diagnostics\n')

            progress = []
            with patch('clip_downloader.codex_review_bridge.rate_limits', return_value=None), \
                    patch('clip_downloader.codex_review_bridge.executable', return_value='codex.exe'), \
                    patch('subprocess.run', side_effect=execute):
                result = review_in_codex(path, progress.append, model='gpt-6.3-astra', reasoning_effort='high')
            self.assertTrue(progress)
            self.assertEqual(result['fixed'], 1)
            self.assertEqual(json.loads(path.read_text('utf-8'))['segments'][0]['text'], '修正')
            self.assertEqual((Path(result['report']).parent / 'batch-001/codex.log').read_bytes(), b'')


if __name__ == '__main__':
    unittest.main()
