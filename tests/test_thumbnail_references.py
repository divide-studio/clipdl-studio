import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import imageio_ffmpeg
from PIL import Image

from clip_downloader.preview import PreviewServer
from clip_downloader.thumbnail_references import capture_reference, reference_folder


class ThumbnailReferenceTests(unittest.TestCase):
    def test_capture_registration_restart_and_source_isolation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'reference.mp4'
            subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-v', 'error', '-f', 'lavfi', '-i',
                            'color=red:s=320x180:r=10:d=2', '-c:v', 'libx264', str(source)],
                           check=True, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            db = root / 'draft.db'
            server = PreviewServer(db)
            try:
                url = server.add(source, directory, {}, studio=True)
                def post(action, data, origin=None):
                    headers = {'Content-Type': 'application/json'}
                    if origin:
                        headers['Origin'] = origin
                    with urlopen(Request(url+action, data=json.dumps(data).encode(), headers=headers), timeout=15) as response:
                        return json.load(response)
                with self.assertRaises(HTTPError):
                    post('thumbnail', {'time': .5}, 'https://example.com')
                result = post('thumbnail', {'time': .5})
                self.assertTrue(Path(result['path']).is_file())
                with urlopen(url+result['image'], timeout=5) as response:
                    self.assertEqual(response.headers['Content-Type'], 'image/png')
                    self.assertEqual(response.read(), Path(result['path']).read_bytes())
                with Image.open(result['path']) as image:
                    self.assertEqual(image.size, (320, 180))
                    self.assertGreater(image.getpixel((160, 90))[0], 200)
                self.assertEqual(post('thumbnail', {'time': .5})['path'], result['path'])
                with self.assertRaises(HTTPError):
                    post('thumbnail', {'time': 3})
                with self.assertRaises(ValueError):
                    capture_reference(source, directory, float('nan'))
                other = root / 'other.mp4'
                other.write_bytes(source.read_bytes())
                self.assertNotEqual(reference_folder(other, directory), reference_folder(source, directory))
                track = {'mode': 'both', 'position': 'bottom', 'size': 44, 'rows': [
                    {'start': 0, 'end': 1, 'ja': 'TL', 'en': '', 'thumbnailAt': 0, 'highlight': True}],
                         'thumbnail_reference_times': [.5]}
                state = {'revision': 0, 'ranges': [], 'selected': -1, 'start': '0', 'end': '2',
                         'zoom': '100%', 'captions': track}
                self.assertEqual(post('draft', state)['revision'], 1)
                key = server.sources[url.split('/')[-2]]['draft_key']
            finally:
                server.close()
            server = PreviewServer(db)
            try:
                self.assertEqual(server.load_draft(key)['captions']['thumbnail_reference_times'], [.5])
                self.assertEqual(server.load_draft(key)['captions']['rows'], track['rows'])
                self.assertTrue(Path(result['path']).is_file())
            finally:
                server.close()
