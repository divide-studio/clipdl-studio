import tempfile
import threading
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from clip_downloader.app import Application
from clip_downloader.search import SearchResult, search_videos


class SearchTests(unittest.TestCase):
    def test_metadata_only_and_normalization(self):
        with patch('clip_downloader.search.yt_dlp.YoutubeDL') as factory:
            engine = factory.return_value.__enter__.return_value
            engine.extract_info.return_value = {'entries': [
                {'id': 'abcdefghijk', 'title': '日本語の動画', 'channel': 'Channel',
                 'duration': 3661}, None,
                {'id': 'abcdefghijk', 'title': 'Duplicate'},
                {'id': 'UC-not-a-video', 'title': 'Channel'},
                {'id': '12345678901', 'uploader': 'Live', 'duration': None,
                 'live_status': 'is_live'},
                {'id': '12345678902', 'duration': float('nan')},
            ]}
            rows = search_videos('  みこ タンポポ  ', 10)
            engine.extract_info.assert_called_once_with('ytsearch10:みこ タンポポ', download=False)
            self.assertTrue(factory.call_args.args[0]['skip_download'])
            self.assertTrue(factory.call_args.args[0]['extract_flat'])
            self.assertEqual(len(rows), 3)
            self.assertEqual(rows[0].url, 'https://www.youtube.com/watch?v=abcdefghijk')
            self.assertEqual(rows[0].duration_text, '01:01:01')
            self.assertEqual(rows[1].duration_text, 'ライブ中')
            self.assertEqual(rows[2].duration_text, '不明')

    def test_invalid_search_and_empty_results(self):
        with patch('clip_downloader.search.yt_dlp.YoutubeDL') as factory:
            for query, limit in [('', 10), ('a' * 201, 20), ('test', 100)]:
                with self.assertRaises(ValueError):
                    search_videos(query, limit)
            factory.assert_not_called()
            factory.return_value.__enter__.return_value.extract_info.return_value = None
            self.assertEqual(search_videos('no matches'), [])


class SearchGuiTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("clip_downloader.app.settings_file",
                                return_value=Path(folder) / "settings.json"))
        self.root = tk.Tk()
        self.app = Application(self.root)
        self.search = self.app.search
        self.root.update()

    def tearDown(self):
        for callback in self.root.tk.call('after', 'info'):
            self.root.after_cancel(callback)
        self.root.destroy()

    def wait_for(self, predicate):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            self.root.update()
            self.search.poll()
            if predicate():
                return
            time.sleep(.01)
        self.fail('Search UI timed out')

    def test_queue_context_menu_preserves_multi_selection_and_waits_for_stop(self):
        from types import SimpleNamespace

        from clip_downloader.jobs import Job
        jobs = [Job(SimpleNamespace(), str(i), state=state)
                for i, state in enumerate(('done', 'pending', 'running', 'error'))]
        jobs[2].process = object()
        self.app.downloads.jobs = jobs.copy()
        for job in jobs:
            self.app.table.insert('', 'end', iid=job.id)
        self.app.table.selection_set(('0', '1', '2'))
        with patch.object(self.app.table, 'identify_region', return_value='cell'), \
             patch.object(self.app.table, 'identify_row', return_value='1'), \
             patch.object(self.app.queue_menu, 'tk_popup'):
            self.app.popup_queue_menu(SimpleNamespace(x=1, y=1, x_root=1, y_root=1))
        self.assertEqual(set(self.app.table.selection()), {'0', '1', '2'})
        with patch.object(self.app.downloads, 'cancel') as cancel:
            self.app.queue_menu.invoke(0)
            self.assertEqual(cancel.call_count, 3)
        self.assertEqual(self.app.downloads.jobs, jobs[2:])
        self.assertTrue(self.app.table.exists('2'))
        jobs[2].process = None
        jobs[2].state = 'cancelled'
        self.app.finish_queue_removals()
        self.assertEqual(self.app.downloads.jobs, [jobs[3]])
        self.assertEqual(self.app.table.get_children(), ('3',))
        self.assertFalse(self.app.removing_jobs)

    def test_remove_completed_keeps_unfinished_jobs_and_files(self):
        from types import SimpleNamespace

        from clip_downloader.jobs import Job
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'video.mp4'
            output.write_bytes(b'video')
            jobs = [Job(SimpleNamespace(), str(i), state=state, folder=folder)
                    for i, state in enumerate(('done', 'skipped', 'running', 'pending', 'error', 'cancelled'))]
            self.app.downloads.jobs = jobs.copy()
            for job in jobs:
                self.app.table.insert('', 'end', iid=job.id)
            self.app.remove_completed()
            self.assertEqual(self.app.downloads.jobs, jobs[2:])
            self.assertEqual(self.app.table.get_children(), tuple(j.id for j in jobs[2:]))
            self.assertEqual(output.read_bytes(), b'video')
            self.app.remove_completed()
            self.assertEqual(self.app.downloads.jobs, jobs[2:])

    def test_calendar_queue_keeps_current_tab_and_reports_result(self):
        self.app.notebook.select(self.app.calendar.frame)
        self.app.calendar.selected = {'id': 'abcdefghijk', 'status': '動画'}
        with patch.object(self.app, 'start', return_value=True) as start:
            self.app.calendar.queue_video()
            start.assert_called_once_with(['https://www.youtube.com/watch?v=abcdefghijk'])
        self.assertEqual(self.app.notebook.select(), str(self.app.calendar.frame))
        self.assertIn('1件をDLキューに追加しました', self.app.calendar.status.get())
        with patch.object(self.app, 'start', return_value=False):
            self.app.calendar.queue_video()
        self.assertEqual(self.app.notebook.select(), str(self.app.calendar.frame))
        self.assertIn('追加できませんでした', self.app.calendar.status.get())

    def test_async_results_thumbnails_transfer_and_retry(self):
        release = threading.Event()
        rows = [SearchResult('abcdefghijk', 'Miko', 'hololive', 180),
                SearchResult('12345678901', 'Second', 'Channel', None)]

        def blocked_search(*_):
            release.wait(3)
            return rows

        with patch('clip_downloader.search.search_videos', side_effect=blocked_search), \
             patch('clip_downloader.search.thumbnail_image',
                   return_value=Image.new('RGB', (120, 68))):
            self.search.query.set('Miko')
            self.search.start()
            self.root.update()
            self.assertTrue(self.search.busy)
            self.app.notebook.select(self.app.download_frame)
            self.assertEqual(self.app.notebook.select(), str(self.app.download_frame))
            release.set()
            self.wait_for(lambda: len(self.search.images) == 2)
            self.assertFalse(self.search.busy)
            self.app.url_text.insert('1.0', 'https://example.com/keep\n' + rows[0].url)
            self.search.table.selection_set([row.id for row in rows])
            self.search.add_selected()
            self.assertEqual(self.app.notebook.tabs()[0], str(self.app.calendar.frame))
            self.assertEqual(self.app.notebook.tabs()[1], str(self.search.frame))
            self.assertEqual(self.app.notebook.select(), str(self.app.download_frame))
            value = self.app.url_text.get('1.0', 'end')
            self.assertIn('https://example.com/keep', value)
            self.assertEqual(value.count(rows[0].url), 1)
            self.assertIn(rows[1].url, value)
            self.assertEqual(self.app.downloads.jobs, [])
            self.assertEqual(self.app.notebook.select(), str(self.app.download_frame))
            with patch('clip_downloader.search.webbrowser.open', return_value=True) as browser:
                self.search.table.selection_set(rows[0].id)
                self.search.open_selected()
                browser.assert_called_once_with(rows[0].url)

        with patch('clip_downloader.search.search_videos', side_effect=RuntimeError('offline')):
            self.search.start()
            self.wait_for(lambda: not self.search.busy)
            self.assertIn('offline', self.search.status.get())
            self.assertFalse(self.search.search_button.instate(['disabled']))
        with patch('clip_downloader.search.search_videos', return_value=[]):
            old_revision = self.search.revision
            self.search.start()
            self.search.results.put((old_revision, 'rows', rows))
            self.wait_for(lambda: not self.search.busy)
            self.assertEqual(self.search.rows, {})
            self.assertIn('見つかりません', self.search.status.get())

    def test_missing_thumbnail_and_destroy_during_search(self):
        row = SearchResult('abcdefghijk', 'Still selectable', 'Channel', 20)
        with patch('clip_downloader.search.search_videos', return_value=[row]), \
             patch('clip_downloader.search.thumbnail_image', side_effect=OSError('offline')):
            self.search.query.set('test')
            self.search.start()
            self.wait_for(lambda: not self.search.busy)
            self.assertIn(row.id, self.search.table.get_children())
            self.assertEqual(self.search.images, {})
        self.search.frame.destroy()
        self.assertTrue(self.search.closed)
        self.assertTrue(self.search.cancelled.is_set())
        self.search.poll()


if __name__ == '__main__':
    unittest.main()
