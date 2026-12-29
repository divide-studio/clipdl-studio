import json
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from clip_downloader.analysis import AnalysisRequest
from clip_downloader.app import Application


class AnalysisSettingsTests(unittest.TestCase):
    def test_lite_production_navigation_and_storage(self):
        from clip_downloader.app import settings_file
        with tempfile.TemporaryDirectory() as directory, patch.dict('os.environ', LOCALAPPDATA=directory):
            root = tk.Tk()
            root.withdraw()
            try:
                app = Application(root, lite=True)
                app.directory.set(directory)
                self.assertEqual(len(app.notebook.tabs()), 4)
                self.assertEqual(len(app.workspace.buttons), 4)
                self.assertFalse(hasattr(app, 'youtube'))
                self.assertFalse(hasattr(app, 'search'))
                self.assertFalse(app.partial.get())
                self.assertFalse(app.analysis_history.open_button.winfo_manager())
                for tab in app.notebook.tabs():
                    app.notebook.select(tab)
                    app.tab_changed()
                app.library.ensure_preview()
                self.assertFalse(app.library.preview.english)
                self.assertEqual(app.library.preview.draft_db.parent, settings_file(True).parent)
                self.assertTrue(app.save_settings())
                self.assertTrue(settings_file(True).exists())
                self.assertFalse(settings_file().exists())
            finally:
                root.destroy()

    def test_lite_export_followup(self):
        from queue import Queue

        from clip_downloader.analysis import analysis_worker
        from clip_downloader.local_clip import LocalClipRequest

        with tempfile.TemporaryDirectory() as directory, patch.dict('os.environ', LOCALAPPDATA=directory):
            root = tk.Tk()
            root.withdraw()
            try:
                app = Application(root, lite=True)
                app.directory.set(directory)
                movie = Path(directory) / 'movie.mp4'
                movie.touch()
                queue = app.analysis.queue
                with patch.object(app.downloads, 'launch_pending'), patch.object(queue, 'launch_pending'):
                    for mode, state in [('none', 'done'), ('review', 'cancelled'),
                                        ('transcribe', 'done'), ('review', 'done')]:
                        job = app.submit_clip(LocalClipRequest(str(movie), directory, 1, 2, after_export=mode))
                        job.state = state
                        job.terminal = {'result': {'output': str(movie)}}
                        app.handle_event(job, {'type': 'finished'})
                plain, review = [job.request for job in queue.jobs]
                self.assertEqual((review.url, review.start, review.end), (str(movie), None, None))
                self.assertIsNone(plain.auto_review)
                self.assertEqual(review.auto_review, app.codex_review)
                with patch('clip_downloader.analysis.run_analysis') as transcribe, \
                        patch('clip_downloader.analysis_history.review_in_codex') as correct:
                    for request, count, calls in [(plain, 2, 0), (review, 0, 0), (review, 2, 1), (review, 2, 2)]:
                        transcribe.return_value = {'output': 'test.json', 'subtitle_count': count}
                        if calls == 2:
                            correct.side_effect = RuntimeError('offline')
                        events = Queue()
                        analysis_worker(request, events)
                        self.assertEqual(correct.call_count, calls)
                        done = events.queue[-1]
                        self.assertEqual(done['type'], 'done')
                        self.assertEqual(done['result']['output'], 'test.json')
                        self.assertEqual('review_error' in done['result'], calls == 2)
            finally:
                root.destroy()

    def test_save_without_video_or_queue_and_reload(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'settings.json'
            with patch('clip_downloader.app.settings_file', return_value=target):
                root = tk.Tk()
                app = Application(root)
                panel = app.analysis
                try:
                    panel.hotwords.insert('1.0', 'さくらみこ\nミオしゃ\nさくらみこ')
                    panel.model.set('small')
                    panel.device.set('cpu')
                    panel.partial.set(True)
                    panel.start.set('invalid unused time')
                    panel.save_button.invoke()
                    saved = json.loads(target.read_text(encoding='utf-8'))['analysis']
                    self.assertEqual(saved['hotwords'], ['さくらみこ', 'ミオしゃ'])
                    self.assertEqual(saved['corrections'], {'ミオシャ': 'ミオしゃ'})
                    self.assertEqual(panel.queue.jobs, [])
                    self.assertEqual(app.downloads.jobs, [])
                    self.assertIn('設定を保存しました', panel.status.get())
                finally:
                    for task in root.tk.call('after', 'info'):
                        root.after_cancel(task)
                    root.destroy()
                root = tk.Tk()
                app = Application(root)
                try:
                    self.assertEqual(app.analysis.model.get(), 'small')
                    self.assertEqual(app.analysis.device.get(), 'cpu')
                    self.assertEqual(app.analysis.hotwords.get('1.0', 'end').strip(), 'さくらみこ\nミオしゃ')
                finally:
                    for task in root.tk.call('after', 'info'):
                        root.after_cancel(task)
                    root.destroy()

    def test_save_preserves_existing_job_and_rejects_invalid_or_failed_write(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'settings.json'
            with patch('clip_downloader.app.settings_file', return_value=target):
                root = tk.Tk()
                app = Application(root)
                panel = app.analysis
                try:
                    video = Path(directory) / 'sample.mp4'
                    video.touch()
                    request = AnalysisRequest(str(video), hotwords=('old',))
                    job = panel.queue.add(request)
                    panel.hotwords.insert('1.0', 'new')
                    with patch.object(panel.queue, 'launch_pending') as launch, \
                         patch.object(panel.queue, 'cancel_all') as cancel:
                        panel.save_button.invoke()
                        launch.assert_not_called()
                        cancel.assert_not_called()
                    self.assertEqual(job.request.hotwords, ('old',))
                    self.assertEqual(job.state, 'pending')
                    original = target.read_bytes()
                    previous = panel.saved
                    panel.corrections.insert('end', '\ninvalid')
                    with patch('clip_downloader.analysis_ui.messagebox.showerror') as error:
                        panel.save_button.invoke()
                        error.assert_called_once()
                    self.assertEqual(target.read_bytes(), original)
                    panel.corrections.delete('1.0', 'end')
                    with patch('clip_downloader.app.Path.replace', side_effect=OSError('denied')):
                        panel.save_button.invoke()
                    self.assertEqual(target.read_bytes(), original)
                    self.assertIs(panel.saved, previous)
                    self.assertIn('保存できませんでした', panel.status.get())
                finally:
                    for task in root.tk.call('after', 'info'):
                        root.after_cancel(task)
                    root.destroy()
