import html
import json
import re
import tempfile
import unittest
from pathlib import Path
from urllib.request import Request, urlopen

from clip_downloader.clip_topics import exported_topics
from clip_downloader.preview import PreviewServer


class ClipTopicsTests(unittest.TestCase):
    def test_joined_timeline_and_existing_edits(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            video = root/'joined.mp4'
            video.write_bytes(b'video')
            data = {'kind': 'local_clip', 'output': str(video), 'output_size': 5,
                    'requested_ranges': [[457.2, 509], [1008.9, 1076.2], [1077.3, 1992.1]],
                    'range_titles': ['最初', '途中', '最後'], 'title': '全体のトピック'}
            (root/'clip.json').write_text(json.dumps(data))
            topics = exported_topics(video)
            self.assertEqual(topics['ranges'], [[0, 51.8], [51.8, 119.1], [119.1, 1033.9]])
            self.assertEqual(topics['topicTitles'], data['range_titles'])
            server = PreviewServer(root/'draft.db')
            def state(url):
                with urlopen(url) as response:
                    page = response.read().decode()
                return json.loads(html.unescape(re.search(r'data-state="([^"]+)"', page)[1]))
            try:
                url = server.add(video, directory, {}, studio=True)
                first = state(url)
                self.assertEqual(first['ranges'], topics['ranges'])
                self.assertEqual(first['topicTitle'], data['title'])
                self.assertTrue(first['clipTopicsLoaded'])
                # Saved cleared ranges must stay cleared, rather than resurrecting.
                payload = dict(first, ranges=[], topicTitles=[], selected=-1, zoom='100%')
                with urlopen(Request(url+'draft', data=json.dumps(payload).encode(),
                                     headers={'Content-Type': 'application/json'})):
                    pass
                self.assertEqual(state(url)['ranges'], [])
            finally:
                server.close()

    def test_intro_offset_and_no_false_sidecar_match(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            video = root/'joined.mp4'
            video.touch()
            data = {'kind': 'local_clip', 'output': str(video),
                    'requested_ranges': [[50, 52], [56, 60], [100, 110], [200, 220]],
                    'range_titles': ['A', 'B'], 'title': '題名',
                    'captions': {'mode': 'ja', 'intro': {'title': 'タイトル', 'ids': ['row']}}}
            path = root/'clip.json'
            path.write_text(json.dumps(data))
            self.assertEqual(exported_topics(video)['ranges'], [[6, 16], [16, 36]])
            data['output'] = str(root/'another.mp4')
            path.write_text(json.dumps(data))
            self.assertIsNone(exported_topics(video))

    def test_same_source_range_draft_initializes_studio_once(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            video = root/'source.mp4'
            video.touch()
            server = PreviewServer(root/'draft.db')
            try:
                url = server.add(video, directory, {})
                key = server.sources[url.rstrip('/').split('/')[-1]]['draft_key']
                server.save_draft(key, {'revision': 0, 'ranges': [[10, 20]], 'selected': 0,
                    'start': '10', 'end': '20', 'zoom': '100%', 'topicTitles': ['場面'], 'topicTitle': '話題'})
                studio = server.add(video, directory, {}, studio=True)
                with urlopen(studio) as response:
                    page = response.read().decode()
                state = json.loads(html.unescape(re.search(r'data-state="([^"]+)"', page)[1]))
                self.assertEqual(state['ranges'], [[10, 20]])
                self.assertEqual(state['topicTitles'], ['場面'])
            finally:
                server.close()


if __name__ == '__main__':
    unittest.main()
