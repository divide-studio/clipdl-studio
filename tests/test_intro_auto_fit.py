import tempfile
import unittest
from pathlib import Path

from clip_downloader.captions import caption_font, intro_layout
from clip_downloader.preview import PreviewServer, editor_page


class IntroAutoFitTests(unittest.TestCase):
    def test_long_titles_keep_all_text_and_readable_size(self):
        for mode, title, english in [('ja', '長い日本語タイトル'*12, ''),
                                     ('en', '', 'A longer English title with natural word wrapping '*6),
                                     ('both', '長いタイトル'*8, 'A longer English title '*4)]:
            track = {'mode': mode, 'intro': {'title': title, 'title_en': english,
                                            'description': '', 'description_en': '', 'ids': []}}
            layout = intro_layout(track, 1280)
            self.assertGreaterEqual(layout['size'], 32)
            self.assertLessEqual(layout['size'], 44)
            expected = english if mode == 'en' else title if mode == 'ja' else english+'\n'+title
            self.assertEqual(''.join(layout['title'].split()), ''.join(expected.split()))
            font = caption_font(layout['size'])
            self.assertTrue(all(font.getlength(line) <= 1280*.76+1 for line in layout['title'].splitlines()))
            self.assertLessEqual(layout['titleY']+len(layout['title'].splitlines())*layout['size']*1.25, 600)

    def test_impossible_title_reports_minimum_instead_of_truncating(self):
        title = '長いタイトル'*150
        track = {'mode': 'ja', 'intro': {'title': title, 'ids': []}}
        with self.assertRaisesRegex(ValueError, '32px'):
            intro_layout(track, 1280)
        self.assertEqual(track['intro']['title'], title)

    def test_input_and_persistence_allow_more_than_old_limits(self):
        page = editor_page(True)
        self.assertIn('<textarea id="introTitle" rows="2"', page)
        self.assertIn('<textarea id="introTitleEn" rows="2"', page)
        self.assertIn('id="introFitStatus"', page)
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory)/'draft.db'
            server = PreviewServer(db)
            title = '長いタイトル'*50
            try:
                state = {'revision': 0, 'ranges': [], 'selected': -1, 'start': '0', 'end': '4', 'zoom': '100%',
                         'topicTitle': title, 'captions': {'mode': 'ja', 'position': 'bottom', 'size': 44,
                             'rows': [], 'intro': {'title': title, 'title_en': 'English '*20, 'ids': []}}}
                self.assertEqual(server.save_draft('intro', state), 1)
                self.assertEqual(server.load_draft('intro')['captions']['intro']['title'], title)
                self.assertEqual(server.load_draft('intro')['topicTitle'], title)
            finally:
                server.close()


if __name__ == '__main__':
    unittest.main()
