import json
import tempfile
import unittest
from pathlib import Path

from clip_downloader.clip_metadata import apply_titles, matching_clips


class ClipMetadataTests(unittest.TestCase):
    def test_titles_only_preserve_video_and_other_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source.mp4'
            source.write_bytes(b'original')
            output = root / 'joined.mp4'
            output.write_bytes(b'joined-video')
            path = root / 'clip.json'
            data = {'kind': 'local_clip', 'source_file': str(source), 'output': str(output),
                    'output_size': output.stat().st_size, 'title': '旧名',
                    'requested_ranges': [[1, 5], [10, 20]], 'captions': {'keep': True}}
            path.write_text(json.dumps(data), encoding='utf-8')
            before = path.read_bytes()
            video_before = (output.read_bytes(), output.stat().st_mtime_ns)
            matches = matching_clips(source, root, [[1, 5], [10, 20]])
            self.assertEqual(len(matches), 1)
            apply_titles(path, source, [[1, 5], [10, 20]], 'トピック', ['導入', '本編'], before)
            updated = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(updated, dict(data, title='トピック', range_titles=['導入', '本編']))
            self.assertEqual((output.read_bytes(), output.stat().st_mtime_ns), video_before)
            self.assertEqual(next(root.glob('*.bak')).read_bytes(), before)
            with self.assertRaises(ValueError):
                apply_titles(path, source, [[1, 5], [10, 20]], '上書き', ['', ''], before)
            self.assertEqual(matching_clips(source, root, [[10, 20], [1, 5]]), [])
            output.unlink()
            self.assertEqual(matching_clips(source, root, [[1, 5], [10, 20]]), [])

    def test_api_selects_only_matching_target(self):
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen

        from clip_downloader.preview import PreviewServer
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source.mp4'
            source.write_bytes(b'source')
            output = root / 'joined.mp4'
            output.write_bytes(b'joined')
            metadata = root / 'clip.json'
            metadata.write_text(json.dumps({'kind': 'local_clip', 'source_file': str(source),
                'output': str(output), 'requested_ranges': [[1, 3]], 'title': 'old'}))
            server = PreviewServer(root / 'draft.db')
            try:
                url = server.add(source, directory, {})
                def post(action, body):
                    with urlopen(Request(url+action, data=json.dumps(body).encode(),
                                         headers={'Content-Type': 'application/json'})) as response:
                        return json.load(response)
                targets = post('metadata-targets', {'ranges': [[1, 3]]})['targets']
                self.assertEqual(len(targets), 1)
                body = {'id': targets[0]['id'], 'ranges': [[1, 3]],
                        'topicTitle': '話題', 'rangeTitles': ['場面']}
                with self.assertRaises(HTTPError):
                    post('metadata-apply', dict(body, id='arbitrary/path'))
                post('metadata-apply', body)
                self.assertEqual(json.loads(metadata.read_text(encoding='utf-8'))['title'], '話題')
                self.assertEqual(output.read_bytes(), b'joined')
            finally:
                server.close()


if __name__ == '__main__':
    unittest.main()
