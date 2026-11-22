import base64
import html
import io
import json
import os
import re
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from urllib.request import Request, urlopen

import imageio_ffmpeg
from PIL import Image

from clip_downloader.jobs import DownloadQueue
from clip_downloader.preview import PreviewServer


class CaptionTests(unittest.TestCase):
    def test_studio_import_preview_and_final_render(self):
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / '日本語.mp4'
            subprocess.run([ffmpeg, '-v', 'error', '-f', 'lavfi', '-i',
                            'color=black:s=640x360:r=25:d=3', '-c:v', 'libx264', str(source)],
                           check=True, creationflags=flags)
            analysis = root / 'analysis' / 'run'
            studio = analysis / 'studio' / 'job'
            studio.mkdir(parents=True)
            (analysis / 'analysis.json').write_text(json.dumps({
                'kind': 'whisper_analysis', 'original_source_file': str(source),
                'segments': [{'start': 2, 'end': 3, 'text': '原文'}]}), encoding='utf-8')
            visible = {'start': 2, 'end': 3, 'source_text': '日本語', 'translations': {'en': 'English'}}
            (studio / 'result.json').write_text(json.dumps({'segments': [
                visible, dict(visible, hidden=True)]}), encoding='utf-8')
            server = PreviewServer(root / 'drafts.db')
            queue = DownloadQueue()
            url = server.add(source, directory, {}, studio=True)

            def get(action):
                with urlopen(url+action, timeout=5) as response:
                    return json.load(response)

            def render(action, data):
                req = Request(url+action, data=json.dumps(data).encode(),
                              headers={'Content-Type': 'application/json'})
                with urlopen(req, timeout=5) as response:
                    key = json.load(response)['id']
                server.poll(queue.add)
                deadline = time.monotonic()+30
                while queue.busy and time.monotonic() < deadline:
                    queue.poll(lambda *_: None)
                    time.sleep(.05)
                job = queue.jobs[-1]
                if job.state != 'done' and job.folder:
                    self.fail((Path(job.folder) / 'ffmpeg.log').read_text(encoding='utf-8', errors='replace')[-5000:])
                self.assertEqual(job.state, 'done', job.progress)
                return key, Path(queue.jobs[-1].terminal['result']['output'])

            def frame(path, at):
                return subprocess.run([ffmpeg, '-v', 'error', '-ss', str(at), '-i', str(path),
                                       '-frames:v', '1', '-pix_fmt', 'gray', '-f', 'rawvideo', '-'],
                                      check=True, capture_output=True, creationflags=flags).stdout

            try:
                with urlopen(url, timeout=5) as response:
                    page = response.read().decode()
                self.assertNotIn('id="importCaptions"', page)
                state = json.loads(html.unescape(re.search(r'data-state="([^"]+)"', page)[1]))
                self.assertEqual(state['captions']['size'], 44)
                self.assertEqual(len(get('speakers')), 34)
                rows = state['captions']['rows']
                self.assertEqual(rows, [{'start': 2, 'end': 3, 'ja': '日本語', 'en': 'English'}])
                rows[0]['ja'] = '修正した日本語'
                rows.append({'start': 2, 'end': 3, 'ja': '長い日本語の解説文' * 8, 'en': '',
                             'commentary_only': True})
                rows[0]['speaker'] = '話者'
                icon = io.BytesIO()
                Image.new('RGB', (96, 96), 'white').save(icon, format='PNG')
                icons = {'話者': base64.b64encode(icon.getvalue()).decode('ascii')}
                data = {'ranges': [[2.5, 3], [0, 1], [2, 2.5]],
                        'captions': {'mode': 'both', 'position': 'top', 'size': 44, 'rows': rows, 'icons': icons}}
                key, preview = render('preview', data)
                with urlopen(url+get('result/'+key)['media'], timeout=5) as response:
                    self.assertEqual(response.read(), preview.read_bytes())
                _, final = render('clip', data)
                for at, visible in [(.25, True), (.9, False), (1.75, True)]:
                    pixels = frame(final, at)
                    self.assertEqual(pixels, frame(preview, at))
                    self.assertEqual(pixels[30*640+32] > 150, visible)
                    self.assertEqual(max(pixels[:640*180]) > 150, visible)
                    lower = Image.frombytes('L', (640, 360), pixels).crop((0, 180, 640, 360))
                    bounds = lower.point(lambda value: 255 if value > 150 else 0).getbbox()
                    self.assertEqual(bool(bounds), visible)
                    if bounds:
                        self.assertGreaterEqual(bounds[0], 30)
                        self.assertLessEqual(bounds[2], 610)
                        self.assertGreater(bounds[3] - bounds[1], 30)
            finally:
                server.close()
