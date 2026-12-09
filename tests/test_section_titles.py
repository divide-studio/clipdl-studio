import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import imageio_ffmpeg
from PIL import Image

from clip_downloader.captions import section_rows, section_top, write_ass
from clip_downloader.download import deno_path
from clip_downloader.local_clip import LocalClipRequest, run_local_clip
from clip_downloader.section_titles_ui import INTRO_SCRIPT


class SectionTitlesTests(unittest.TestCase):
    def test_intro_seed_preserves_manual_edits(self):
        checks = r"""
const t={intro:{title:'',ids:[]}};
seedTopicIntro(t,'トピック');if(t.intro.title!=='トピック')throw Error('not seeded');
t.intro.title='';seedTopicIntro(t,'トピック');if(t.intro.title!=='')throw Error('manual clear lost');
const edited={intro:{title:'手動設定',ids:[]}};seedTopicIntro(edited,'トピック');
if(edited.intro.title!=='手動設定')throw Error('manual edit lost');
"""
        result = subprocess.run([deno_path(), 'eval', INTRO_SCRIPT+checks],
                                capture_output=True, text=True, timeout=20, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_ass_heading_without_subtitles_and_upper_offset(self):
        track = {'mode': 'off', 'position': 'top', 'size': 44, 'rows': [], 'sectionTitle': '区間タイトル'}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'title.ass'
            self.assertTrue(write_ass(path, track, 0, 2))
            text = path.read_text(encoding='utf-8-sig')
            self.assertIn('区間タイトル', text)
            self.assertIn(r'\pos(0,0)', text)
            self.assertIn(r'\1a&H59&', text)
            self.assertGreater(section_top(track, 1280), 720*.04)
            self.assertFalse(write_ass(path, dict(track, sectionTitle=''), 0, 2))
            write_ass(path, track, 0, 6)
            events = [line for line in path.read_text(encoding='utf-8-sig').splitlines() if line.startswith('Dialogue:')]
            self.assertTrue(all(',0:00:00.00,0:00:03.00,' in line for line in events))
            self.assertEqual(section_top(track, 1280, 3), 720*.04)
            spoken = dict(track, mode='ja', rows=[{'start': 10, 'end': 16, 'ja': '上段字幕', 'en': ''}])
            self.assertEqual([(r['start'], r['end']) for r in section_rows(spoken, 10, 16)], [(10, 13), (13, 16)])

    def test_mp4_has_different_headings_on_each_range(self):
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root/'source.mp4'
            subprocess.run([ffmpeg, '-v', 'error', '-f', 'lavfi', '-i', 'color=blue:s=640x360:r=25',
                            '-t', '8.5', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', str(source)],
                           check=True, capture_output=True)
            result = run_local_clip(LocalClipRequest(str(source), directory, 0, 4,
                ranges=((0, 4), (4, 8)), range_titles=('FIRST SECTION', 'SECOND SECTION')), lambda _: None)
            frames = []
            for moment in ('0.2', '3.4', '4.2', '7.4'):
                data = subprocess.run([ffmpeg, '-v', 'error', '-ss', moment, '-i', result['output'],
                    '-frames:v', '1', '-f', 'image2pipe', '-vcodec', 'png', '-'],
                    capture_output=True, check=True).stdout
                frame = Image.open(io.BytesIO(data)).convert('RGB')
                if moment in ('3.4', '7.4'):
                    self.assertGreater(frame.getpixel((10, 2))[2], 230)
                    continue
                self.assertLess(frame.getpixel((10, 2))[2], 180)
                crop = frame.crop((0, 0, 640, 44))
                self.assertGreater(sum(min(pixel)>180 for pixel in crop.get_flattened_data()), 20)
                frames.append(crop.tobytes())
            self.assertNotEqual(frames[0], frames[1])
            metadata = json.loads(Path(result['output']).with_name('clip.json').read_text(encoding='utf-8'))
            self.assertEqual(metadata['range_titles'], ['FIRST SECTION', 'SECOND SECTION'])


if __name__ == '__main__':
    unittest.main()
