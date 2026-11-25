import array
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen

import imageio_ffmpeg

from clip_downloader.local_clip import LocalClipRequest, media_info, run_local_clip
from clip_downloader.outro import card
from clip_downloader.preview import PreviewServer


class OutroTests(unittest.TestCase):
    def test_silent_source_gets_six_second_card_audio_and_can_disable(self):
        with tempfile.TemporaryDirectory() as temporary, patch.dict(os.environ, LOCALAPPDATA=temporary):
            root = Path(temporary)
            assets = root / 'ClipDownloader/assets'
            assets.mkdir(parents=True)
            source = root / 'source.mp4'
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            def ff(*args):
                return subprocess.run([ffmpeg, '-v', 'error', *map(str, args)], check=True,
                    capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            ff('-f', 'lavfi', '-i', 'color=c=blue:s=640x360:r=30', '-t', '1', '-c:v', 'libx264', source)
            ff('-f', 'lavfi', '-i', 'sine=frequency=440:duration=7', assets / 'outro-jingle.mp3')
            track = {'mode':'both','position':'bottom','size':44,'outro':True,
                     'rows':[{'start':0,'end':1,'ja':'テスト','en':'Test'}]}
            events = []
            result = run_local_clip(LocalClipRequest(str(source), str(root), 0, 1, captions=track),events.append)
            self.assertAlmostEqual(media_info(result['output'])[0], 7, delta=.12)
            self.assertEqual(result['render_style']['outro_seconds'], 6)
            self.assertTrue(any(e.get('type') == 'clip_progress' for e in events))
            def energy(time):
                samples=array.array('f',ff('-ss',time,'-i',result['output'],'-t','0.15','-vn','-ac','1','-f','f32le','-').stdout)
                return sum(x*x for x in samples)/max(1,len(samples))
            self.assertLess(energy(.2),1e-7)
            self.assertGreater(energy(2),1e-5)
            self.assertLess(energy(6.8),energy(2)*.15)
            record=json.loads((Path(result['output']).parent/'clip.json').read_text(encoding='utf-8'))
            self.assertEqual(record['render_style']['body_expansion'], .35)
            track['outro']=False
            result=run_local_clip(LocalClipRequest(str(source),str(root),0,1,captions=track),lambda _:None)
            self.assertAlmostEqual(media_info(result['output'])[0],1,delta=.1)
            card(root/'card.png',1280,720)
            server=PreviewServer(root/'drafts.db')
            try:
                url=server.add(source,str(root),{},studio=True)
                with urlopen(url+'outro-card') as response:
                    self.assertEqual(response.headers['Content-Type'],'image/png')
                    self.assertTrue(response.read().startswith(b'\x89PNG'))
                with urlopen(url+'outro-music') as response:
                    self.assertEqual(response.headers['Content-Type'],'audio/mpeg')
            finally:
                server.close()
