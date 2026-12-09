import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk

from clip_downloader.operation_history import OperationHistory, OperationStore


class OperationHistoryTests(unittest.TestCase):
    def test_restart_update_and_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'operations.db'
            store = OperationStore(path)
            store.add({'screen': 'ClipStudio', 'path': 'test.mp4', 'subtitles': 'analysis.json',
                       'title': '旧名', 'secret': 'never store'})
            store.add({'screen': 'ClipStudio', 'path': 'test.mp4', 'subtitles': 'analysis.json', 'title': '新名'})
            rows = OperationStore(path).rows()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0][2]['title'], '新名')
            self.assertNotIn('secret', rows[0][2])
            store.add({'screen': '下見・範囲クリップ', 'path': 'test.mp4'})
            self.assertEqual(len(store.rows()), 2)
            for i in range(205):
                store.add({'screen': 'ClipStudio', 'path': str(i)})
            self.assertEqual(len(store.rows()), 200)

    def test_gui_reopens_and_missing_file_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            root = tk.Tk()
            try:
                video = Path(directory) / 'video.mp4'
                video.touch()
                opened = []
                history = OperationHistory(ttk.Notebook(root), Path(directory) / 'history.db', opened.append)
                entry = {'screen': '下見・範囲クリップ', 'path': str(video), 'title': '動画'}
                history.record(entry)
                key = next(iter(history.entries))
                history.table.selection_set(key)
                history.open_selected()
                self.assertEqual(opened, [entry])
                video.unlink()
                history.open_selected()
                self.assertEqual(len(opened), 1)
                self.assertIn('移動・削除', history.status.get())
                self.assertEqual(len(history.store.rows()), 1)
            finally:
                root.destroy()


if __name__ == '__main__':
    unittest.main()
