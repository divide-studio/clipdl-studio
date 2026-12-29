import html
import json
import re
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from clip_downloader.preview import PreviewServer


class PreviewTests(unittest.TestCase):
    def test_lite_blocks_publish_and_requires_opt_in_for_translation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'source.mp4'
            path.touch()
            server = PreviewServer(Path(directory) / 'lite.db', lite=True)
            try:
                url = server.add(path, directory, {}, studio=True)
                with urlopen(url) as response:
                    page = response.read().decode()
                self.assertNotIn('id="releaseOpen"', page)
                self.assertNotIn('id="releaseDialog"', page)
                for action in ('release-connect', 'release-prepare', 'release-upload', 'english'):
                    with self.assertRaises(HTTPError) as error:
                        urlopen(Request(url+action, b'{}', {'Content-Type': 'application/json'}))
                    self.assertEqual(error.exception.code, 403)
                with self.assertRaises(HTTPError) as error:
                    urlopen(url+'release-status')
                self.assertEqual(error.exception.code, 404)
            finally:
                server.close()

    def test_caption_presets_shared_between_videos_without_content(self):
        with tempfile.TemporaryDirectory() as directory:
            server = PreviewServer(Path(directory) / 'drafts.db')
            self.addCleanup(server.close)
            videos = [Path(directory) / name for name in ('one.mp4', 'two.mp4')]
            for video in videos:
                video.touch()
            first, second = [server.add(video, directory, {}, studio=True) for video in videos]
            style = {'size': 34, 'position': 'top', 'panelColor': '#202040', 'showIcons': False}

            def change(**fields):
                payload = json.dumps(dict(name='字幕', **fields)).encode()
                with urlopen(Request(first+'preset', payload, {'Content-Type': 'application/json'})) as response:
                    return json.load(response)
            saved = change(style=dict(style, rows=['private'], cropX=5))
            self.assertEqual(saved, [{'name': '字幕', 'style': style}])
            with urlopen(second) as response:
                page = response.read().decode()
            state = json.loads(html.unescape(re.search(r'data-state="([^"]+)"', page)[1]))
            self.assertEqual(state['presets'], saved)
            with self.assertRaises(HTTPError):
                change(style=dict(style, panelColor='bad'))
            self.assertEqual(change(delete=True), [])

    def test_waveform_uses_source_time_across_windows(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'audio.wav'
            with wave.open(str(path), 'wb') as audio:
                audio.setparams((1, 2, 8000, 0, 'NONE', ''))
                audio.writeframes(bytes(20 * 8000 * 2) + b'\x00\xc0' * 800)
            server = PreviewServer(Path(directory) / 'drafts.db')
            self.addCleanup(server.close)
            url = server.add(path, directory, {}, studio=True)
            with urlopen(url + 'waveform/0', timeout=5) as response:
                self.assertEqual(json.load(response), [0] * 2000)
            with urlopen(url + 'waveform/1', timeout=5) as response:
                self.assertEqual(json.load(response), [16384] * 10)
            with self.assertRaises(HTTPError):
                urlopen(url + 'waveform/-1', timeout=5)
            normal_range = server.add(path, directory, {})
            with self.assertRaises(HTTPError):
                urlopen(normal_range + 'waveform/1', timeout=5)
            lite = PreviewServer(Path(directory) / 'lite.db', lite=True)
            self.addCleanup(lite.close)
            lite_range = lite.add(path, directory, {})
            with urlopen(lite_range + 'waveform/1', timeout=5) as response:
                self.assertEqual(json.load(response), [16384] * 10)

    def test_cancel_uses_owned_job_and_reports_terminal_state(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'source.mp4'
            path.touch()
            server = PreviewServer(Path(directory) / 'drafts.db')
            try:
                url = server.add(path, directory, {}, studio=True)
                other = server.add(path, directory, {}, studio=True)
                def post(base, action, payload):
                    with urlopen(Request(base+action, data=json.dumps(payload).encode(),
                                         headers={'Content-Type': 'application/json'}), timeout=5) as response:
                        return json.load(response)
                key = post(url, 'clip', {'start': 0, 'end': 10})['id']
                with self.assertRaises(HTTPError):
                    post(other, 'cancel', {'id': key})
                self.assertTrue(post(url, 'cancel', {'id': key})['requested'])
                job = SimpleNamespace(state='pending', progress='受付中')
                cancelled = []
                def cancel(target):
                    cancelled.append(target)
                    target.state, target.progress = 'cancelled', 'キャンセルしました'
                server.poll(lambda request: job, cancel)
                self.assertEqual(cancelled, [job])
                with urlopen(url+'job-status/'+key, timeout=5) as response:
                    self.assertEqual(json.load(response)['state'], 'cancelled')
            finally:
                server.close()

    def test_range_and_studio_share_only_the_legacy_draft(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'source.mp4'
            path.touch()
            server = PreviewServer(Path(directory) / 'drafts.db')
            try:
                clip = server.add(path, directory, {})
                studio = server.add(path, directory, {}, studio=True)
                record = server.sources[clip.split('/')[-2]]
                legacy = {'ranges': [[1, 3]], 'selected': 0, 'start': '1', 'end': '3',
                          'revision': 0, 'zoom': '100%', 'topicTitles': ['トピック']}
                server.save_draft(record['legacy_key'], legacy)
                for url, editing in [(clip, False), (studio, True)]:
                    with urlopen(url, timeout=5) as response:
                        page = response.read().decode()
                    self.assertNotIn('id="topicStart"', page)
                    self.assertNotIn('id="topicEnd"', page)
                    self.assertIn('id="topicName"', page)
                    self.assertEqual('id="cueList"' in page, editing)
                    draft = json.loads(html.unescape(re.search(r'data-state="([^"]+)"', page)[1]))
                    self.assertEqual(draft['ranges'], [[1, 3]])
                    self.assertEqual('topicTitles' in draft, editing)
                    self.assertEqual(draft['revision'], 0)
                    key = server.sources[url.split('/')[-2]]['draft_key']
                    self.assertEqual(server.save_draft(key, dict(draft, ranges=[],
                                     selected=-1, topicTitles=[])), 1)
            finally:
                server.close()

    def test_reopen_range_draft_after_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source.mp4'
            source.touch()
            db = root / 'drafts.db'
            state = {'ranges': [[5, 8], [1, 2]], 'selected': 1, 'start': '1.2',
                     'end': '2', 'zoom': '150%', 'revision': 0,
                     'reviewPosition': 123.4, 'reviewRate': 1.5,
                     'topicTitles': ['候補その1', '候補その2'], 'topicInput': '候補その2', 'topicTitle': '全体のトピック'}
            server = PreviewServer(db)
            try:
                url = server.add(source, directory, {})
                request = Request(url+'draft', data=json.dumps(state).encode(),
                                  headers={'Content-Type': 'application/json'})
                with urlopen(request, timeout=5) as response:
                    self.assertEqual(json.load(response)['revision'], 1)
                with self.assertRaises(HTTPError) as conflict:
                    urlopen(request, timeout=5)
                self.assertEqual(conflict.exception.code, 409)
            finally:
                server.close()
            server = PreviewServer(db)
            try:
                other = root / 'other.mp4'
                other.touch()
                for path, revision in [(source, 1), (other, 0)]:
                    with urlopen(server.add(path, directory, {}), timeout=5) as response:
                        page = response.read().decode()
                    stored = json.loads(html.unescape(re.search(r'data-state="([^"]+)"', page)[1]))
                    self.assertEqual(stored['revision'], revision)
                    if path == source:
                        self.assertEqual(stored, dict(state, revision=1))
            finally:
                server.close()

    def test_range_auth_and_queue(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / '日本語.mp4'
            path.write_bytes(b'0123456789')
            server = PreviewServer()
            try:
                url = server.add(path, directory, {'title': '<script>not html</script>'})
                with urlopen(url, timeout=5) as response:
                    page = response.read().decode()
                    self.assertIn('&lt;script&gt;', page)
                for value, expected in [('bytes=2-5', b'2345'), ('bytes=7-', b'789'), ('bytes=-3', b'789')]:
                    with urlopen(Request(url+'media', headers={'Range': value}), timeout=5) as response:
                        self.assertEqual(response.status, 206)
                        self.assertEqual(response.read(), expected)
                for target, headers in [(server.origin+'/wrong/media', {}), (url+'media', {'Range': 'bytes=99-'})]:
                    with self.assertRaises(HTTPError):
                        urlopen(Request(target, headers=headers), timeout=5)
                payload = json.dumps({'start': 1.2, 'end': 3.4}).encode()
                with self.assertRaises(HTTPError) as denied:
                    urlopen(Request(url+'clip', data=payload, headers={
                        'Content-Type': 'application/json', 'Origin': 'https://example.com'}), timeout=5)
                self.assertEqual(denied.exception.code, 403)
                with urlopen(Request(url+'clip', data=payload, headers={
                        'Content-Type': 'application/json', 'Origin': server.origin}), timeout=5) as response:
                    key = json.load(response)['id']
                requests = []
                server.poll(requests.append)
                self.assertEqual(len(requests), 1)
                self.assertEqual((requests[0].start, requests[0].end), (1.2, 3.4))
                self.assertEqual(requests[0].url, str(path))
                def post_ranges(pairs):
                    return urlopen(Request(url+'clip', data=json.dumps({'ranges': pairs}).encode(),
                                           headers={'Content-Type': 'application/json'}), timeout=5)
                with post_ranges([[4, 5], [1, 2], [4, 4.5]]):
                    pass
                server.poll(requests.append)
                self.assertEqual(requests[-1].intervals, ((4, 5), (1, 2), (4, 4.5)))
                body = {'ranges': [[4, 5], [1, 2]], 'topicTitle': '全体の話題',
                        'rangeTitles': ['導入', '本編']}
                with urlopen(Request(url+'clip', data=json.dumps(body).encode(),
                                     headers={'Content-Type': 'application/json'})):
                    pass
                server.poll(requests.append)
                self.assertEqual(requests[-1].title, '全体の話題')
                self.assertEqual(requests[-1].range_titles, ('導入', '本編'))
                for invalid in ([], [[2, 1]], [[0]], [[0, float('nan')]], [[0, 1]]*101, 'bad'):
                    with self.assertRaises(HTTPError) as rejected:
                        post_ranges(invalid)
                    self.assertEqual(rejected.exception.code, 400)
                with urlopen(url+'result/'+key, timeout=5) as response:
                    self.assertTrue(json.load(response)['done'])
            finally:
                server.close()


if __name__ == '__main__':
    unittest.main()
