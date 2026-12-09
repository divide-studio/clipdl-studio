import tempfile
import unittest
from pathlib import Path

from clip_downloader.captions import caption_track, display_rows, write_ass
from clip_downloader.preview import PreviewServer


class HiddenCaptionTests(unittest.TestCase):
    def test_export_skips_hidden_and_does_not_shorten_previous(self):
        rows = [{'start': 0, 'end': 10, 'ja': '表示する字幕', 'en': ''},
                {'start': 2, 'end': 4, 'ja': '非表示にする字幕', 'en': '', 'hidden': True}]
        track = {'mode': 'ja', 'position': 'bottom', 'size': 44, 'rows': rows}
        self.assertEqual(display_rows(caption_track(track)), [rows[0]])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'captions.ass'
            write_ass(path, track, 0, 10)
            text = path.read_text(encoding='utf-8-sig')
            self.assertIn('表示する字幕', text)
            self.assertNotIn('非表示にする字幕', text)
        rows[1]['hidden'] = False
        self.assertEqual(len(display_rows(track)), 2)
        rows[1]['hidden'] = 'yes'
        with self.assertRaises(TypeError):
            caption_track(track)

    def test_hidden_flag_and_text_survive_reopen(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / 'draft.db'
            row = {'start': 1, 'end': 2, 'ja': '聞き取りにくい', 'en': '', 'hidden': True}
            state = {'ranges': [], 'selected': -1, 'revision': 0, 'start': '0', 'end': '30',
                     'zoom': '100%', 'captions': {'mode': 'both', 'position': 'bottom', 'size': 44, 'rows': [row]}}
            server = PreviewServer(db)
            try:
                server.save_draft('source', state)
            finally:
                server.close()
            reopened = PreviewServer(db)
            try:
                self.assertEqual(reopened.load_draft('source')['captions']['rows'], [row])
            finally:
                reopened.close()


if __name__ == '__main__':
    unittest.main()
