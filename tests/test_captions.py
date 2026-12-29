import array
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
from unittest.mock import patch
from urllib.request import Request, urlopen

import imageio_ffmpeg
from PIL import Image

from clip_downloader.jobs import DownloadQueue
from clip_downloader.preview import PreviewServer


class CaptionTests(unittest.TestCase):
    def test_drag_anchor_override_and_export(self):
        from clip_downloader.captions import caption_track, panel_origin, write_ass
        row = {'start': 0, 'end': 1, 'ja': '字幕', 'en': '', 'speaker': 'A'}
        track = {'mode': 'ja', 'position': 'bottom', 'size': 26, 'rows': [row], 'speakerAnchors': {'A': [1, .5]}}
        self.assertEqual(panel_origin(caption_track(track), row, 1000, 120, 0), (296, 300))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'captions.ass'
            for width in (405, 1280):
                row['anchor'] = [.5, 0]
                write_ass(path, caption_track(track), 0, 1, width)
                self.assertIn(rf'\pos({width*.148:.3f},0.000)', path.read_text(encoding='utf-8-sig'))
        for bad in ([True, 0], [0, 1.1], [0], [float('nan'), 0], None):
            row['anchor'] = bad
            with self.assertRaises(ValueError):
                caption_track(track)


    def test_dragged_panel_and_icon_pixels(self):
        from clip_downloader.local_clip import LocalClipRequest, run_local_clip
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'input.mp4'
            ffmpeg = [imageio_ffmpeg.get_ffmpeg_exe(), '-v', 'error']
            flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            subprocess.run([*ffmpeg, '-f', 'lavfi', '-i', 'color=black:s=1280x720:d=0.5', str(source)],
                           creationflags=flags, check=True)
            icon = io.BytesIO()
            Image.new('RGB', (96, 96), 'red').save(icon, 'PNG')
            track = {'mode': 'ja', 'size': 26, 'position': 'bottom', 'panelColor': '#0000ff',
                     'icons': {'A': base64.b64encode(icon.getvalue()).decode('ascii')},
                     'speakerAnchors': {'A': [1, 0]},
                     'rows': [{'start': 0, 'end': .5, 'ja': '字幕', 'en': '', 'speaker': 'A'}]}
            for width, height in [(1280, 720), (720, 1280)]:
                if width < height:
                    track['cropX'] = 50
                request = LocalClipRequest(str(source), directory, 0, .5, captions=track)
                output = run_local_clip(request, lambda event: None)['output']
                pixels = subprocess.check_output([*ffmpeg, '-i', output, '-frames:v', '1',
                                                  '-pix_fmt', 'rgb24', '-f', 'rawvideo', 'pipe:1'],
                                                 creationflags=flags)
                frame = Image.frombytes('RGB', (width, height), pixels)
                self.assertGreater(frame.getpixel((int(width*.328), 40))[0], 180)
                self.assertGreater(frame.getpixel((int(width*.85), 40))[2], 100)
                self.assertLess(frame.getpixel((int(width*.2), 40))[2], 20)

    def test_rendered_bilingual_block_is_centered_and_inside_background(self):
        from clip_downloader.local_clip import LocalClipRequest, run_local_clip
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source.mp4'
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            subprocess.run([ffmpeg, '-v', 'error', '-f', 'lavfi', '-i', 'color=black:s=1280x720:r=30',
                            '-t', '0.5', '-c:v', 'libx264', str(source)], check=True,
                           creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            track = {'mode':'both','position':'bottom','size':44,'outro':False,'rows':[
                {'start':0,'end':.5,'ja':'出ちゃってたんだ やっぱねー オカユニウムによってちょっと解放されちゃったんだいつものスバルが',
                 'en':'It slipped out. That Okayumiun thing brought out your usual self.'}]}
            output = run_local_clip(LocalClipRequest(str(source), directory, 0, .5, captions=track), lambda _:None)['output']
            frame = subprocess.run([ffmpeg, '-v', 'error', '-ss', '0.2', '-i', output, '-frames:v', '1',
                                    '-f', 'image2pipe', '-vcodec', 'png', '-'], check=True, capture_output=True,
                                   creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0).stdout
            with Image.open(io.BytesIO(frame)).convert('RGB') as image:
                points = [(x,y) for y in range(720) for x in range(1280)
                          if min(image.getpixel((x,y)))>100 and max(image.getpixel((x,y)))>180]
            left,right=min(x for x,y in points),max(x for x,y in points)
            self.assertAlmostEqual((left+right)/2,640,delta=14)
            self.assertGreater(left,1280*.148+8)
            self.assertLess(right,1280*.852-8)
            self.assertLess(max(y for x,y in points),720*.96-8)

    def test_intro_description_validation_and_title_rendering(self):
        from clip_downloader.captions import caption_track, intro_text, write_ass
        track = {'mode': 'ja', 'position': 'top', 'size': 44,
                 'intro': {'title': 'タイトル', 'description': '解説文', 'ids': []},
                 'rows': [{'start': 0, 'end': 4, 'ja': 'タイトル', 'en': ''}]}
        self.assertEqual(caption_track(track)['intro']['description'], '解説文')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'title.ass'
            write_ass(path, dict(track, titleDescription='解説文'), 0, 4, centered=True)
            self.assertIn('解説文', path.read_text(encoding='utf-8-sig'))
        track['intro']['title_en'] = 'Title'
        track['mode'] = 'en'
        self.assertEqual(intro_text(track, 'title'), 'Title')
        track['mode'] = 'both'
        self.assertEqual(intro_text(track, 'title'), 'Title\nタイトル')
        track['intro']['description'] = 123
        with self.assertRaises(ValueError):
            caption_track(track)

    def test_bilingual_intro_limits_and_fixed_card(self):
        from clip_downloader.captions import intro_layout
        track = {'mode': 'both', 'intro': {'title': '語'*32, 'title_en': 'W'*64,
                                         'description': '説'*80, 'description_en': 'W'*160}}
        layout = intro_layout(track, 1280)
        self.assertGreaterEqual(layout['size'], 32)
        self.assertGreaterEqual(layout['bodySize'], 24)
        self.assertLessEqual(layout['bodyY'] + len(layout['description'].splitlines())*layout['bodySize']*1.3, 600)
        self.assertEqual(layout['title'].replace('\n', ''), 'W'*64+'語'*32)
        track['intro']['title'] += '超'
        self.assertGreaterEqual(intro_layout(track, 1280)['size'], 32)
        self.assertEqual(len(track['intro']['title']), 33)

    def test_untranslated_commentary_stays_visible_in_english_mode(self):
        from clip_downloader.captions import display_rows, write_ass
        track = {'mode': 'en', 'position': 'bottom', 'size': 44,
                 'rows': [{'start': 0, 'end': 2, 'ja': '会話', 'en': 'Speech'},
                          {'start': 0, 'end': 2, 'ja': '日本語の解説', 'en': '', 'commentary_only': True}]}
        self.assertEqual(len(display_rows(track)), 2)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'captions.ass'
            write_ass(path, track, 0, 2)
            text = path.read_text(encoding='utf-8-sig')
            self.assertIn('日本語の解説', text)
            self.assertIn('Speech', text)

    def test_icons_can_be_hidden_without_losing_speaker_style(self):
        from clip_downloader.captions import caption_track, icon_filter, write_ass
        track = {'mode': 'en', 'position': 'bottom', 'size': 44, 'showIcons': False,
                 'characters': {'speaker': {'ja': '話者', 'en': 'Speaker', 'color': '#123456'}},
                 'rows': [{'start': 0, 'end': 2, 'ja': '', 'en': 'Longer line\nShort', 'speaker': 'speaker'}]}
        self.assertFalse(caption_track(track)['showIcons'])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertIsNone(icon_filter(root, track, 0, 2))
            write_ass(root / 'captions.ass', track, 0, 2)
            text = (root / 'captions.ass').read_text(encoding='utf-8-sig')
            self.assertNotIn('Speaker', text)
            self.assertIn('563412', text)
            self.assertIn(r'\an7', text)

    def test_same_lane_switches_without_resuming_previous_caption(self):
        from clip_downloader.captions import display_rows
        rows = [
            {'start': 0, 'end': 10, 'ja': '前', 'en': ''},
            {'start': 2, 'end': 4, 'ja': '次', 'en': ''},
            {'start': 3, 'end': 8, 'ja': '上の解説', 'en': '', 'commentary_only': True},
            {'start': 2, 'end': 5, 'ja': '同時刻の後の行', 'en': ''},
        ]
        track = {'mode': 'ja', 'position': 'bottom', 'rows': rows}
        actual = display_rows(track)
        self.assertCountEqual([(r['ja'], r['end']) for r in actual],
                         [('前', 2), ('同時刻の後の行', 5), ('上の解説', 8)])
        self.assertEqual(rows[0]['end'], 10)

    def test_studio_import_preview_and_final_render(self):
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.enterContext(patch.dict(os.environ, {'LOCALAPPDATA': str(root)}))
            music = root / 'ClipDownloader' / 'assets' / 'opening-bgm.ogg'
            music.parent.mkdir(parents=True)
            subprocess.run([ffmpeg, '-v', 'error', '-f', 'lavfi', '-i',
                            'sine=frequency=440:duration=8', str(music)],
                           check=True, creationflags=flags)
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
                    self.assertEqual(pixels[30*640+110] > 150, visible)
                    self.assertLess(pixels[22*640+37], 70)
                    self.assertEqual(max(pixels[:640*180]) > 150, visible)
                    lower = Image.frombytes('L', (640, 360), pixels).crop((0, 180, 640, 360))
                    bounds = lower.point(lambda value: 255 if value > 150 else 0).getbbox()
                    self.assertEqual(bool(bounds), visible)
                    if bounds:
                        self.assertGreaterEqual(bounds[0], 30)
                        self.assertLessEqual(bounds[2], 610)
                        self.assertGreater(bounds[3] - bounds[1], 30)
                data['captions']['speakerPositions'] = {'話者': 'bottom'}
                data['captions']['rows'] = [rows[0]]
                _, bottom = render('clip', data)
                pixels = frame(bottom, .25)
                self.assertGreater(pixels[310*640+110], 150)
                self.assertLess(pixels[30*640+110], 50)
                rows[0]['id'] = 'intro-test'
                data['captions']['intro'] = {'title': 'タイトルテスト', 'description': 'タイトルの解説', 'ids': ['intro-test']}
                _, introduction = render('clip', data)
                from clip_downloader.local_clip import duration_of
                self.assertAlmostEqual(duration_of(introduction), 6, delta=.15)
                def audio_energy(at):
                    raw = subprocess.run([ffmpeg, '-v', 'error', '-ss', str(at), '-i', str(introduction),
                                          '-t', '0.15', '-ac', '1', '-ar', '8000', '-f', 's16le', '-'],
                                         check=True, capture_output=True, creationflags=flags).stdout
                    samples = array.array('h', raw)
                    return sum(value*value for value in samples)/len(samples)
                steady = audio_energy(2)
                self.assertGreater(steady, 100)
                self.assertLess(audio_energy(3.8), steady*.1)

            finally:
                server.close()
