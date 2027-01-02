import copy
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from clip_downloader import youtube_publish as yt
from clip_downloader.preview import PreviewServer
from clip_downloader.release import (
    LANGUAGES,
    ReleaseManager,
    cc_files,
    release_lock,
    snapshot,
    srt,
    timeline,
)
from clip_downloader.release_store import digest, file_digest, read_json, write_json

TEST_CHANNEL = 'UC' + 'a' * 22


def track():
    return {'mode': 'both', 'position': 'bottom', 'size': 44, 'rows': [
        {'id': 'a', 'start': 1, 'end': 5, 'ja': 'あ', 'en': 'A'},
        {'id': 'b', 'start': 3, 'end': 6, 'ja': 'い', 'en': 'B'},
        {'id': 'c', 'start': 2, 'end': 4, 'ja': '解説', 'en': 'Explanation', 'commentary_only': True}]}


class ReleaseTests(unittest.TestCase):
    def test_timeline_intro_ranges_excludes_commentary_and_cuts_overlap(self):
        captions = track()
        captions['intro'] = {'title': '題', 'title_en': 'Title', 'description': '解説', 'description_en': 'Body', 'ids': ['b']}
        cues = timeline(captions, [[1, 6], [1, 3]], 10)
        self.assertEqual([(c['start'], c['end'], c['text']) for c in cues],
                         [(0, 3, 'B'), (3, 7, 'Title\nBody'), (7, 9, 'A'), (9, 12, 'B'), (12, 14, 'A')])
        self.assertIn('00:00:03,000 --> 00:00:07,000', srt(cues, [c['text'] for c in cues]))
        captions['rows'][2]['en'] = ''
        with self.assertRaisesRegex(ValueError, '不足'):
            timeline(captions, [[1, 6]], 10)

    def test_translation_cache_only_translates_changed_english(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / 'bundle'
            root.mkdir()
            cues = [{'start': 0, 'end': 1, 'text': 'A'}, {'start': 2, 'end': 3, 'text': 'A'}]
            with patch('clip_downloader.release.run_json', return_value=['Translated']) as codex:
                paths = cc_files(root, cues, lambda _: None, lambda: None)
                self.assertEqual(codex.call_count, 5)
                self.assertEqual(set(paths), set(LANGUAGES))
                cc_files(root, cues, lambda _: None, lambda: None)
                self.assertEqual(codex.call_count, 5)
                cues[0]['text'] = 'Changed'
                cc_files(root, cues, lambda _: None, lambda: None)
                self.assertEqual(codex.call_count, 10)

    def test_snapshot_approval_and_os_lock(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'source.mp4'
            source.write_bytes(b'media')
            record = {'path': str(source), 'directory': temp, 'draft_key': 'source', 'source_url': '', 'title': 'Test'}
            data = {'captions': track(), 'ranges': [[1, 6]]}
            key = snapshot(record, data)[0]
            data['captions']['rows'][0].update(thumbnailAt=1, highlight=True)
            self.assertEqual(snapshot(record, data)[0], key)
            self.assertTrue(data['captions']['rows'][0]['highlight'])
            data['captions']['rows'][0]['en'] = 'Edited'
            self.assertNotEqual(snapshot(record, data)[0], key)
            manager = ReleaseManager(record)
            with self.assertRaisesRegex(ValueError, '承認'):
                manager.prepare(data)
            with release_lock(manager.root), self.assertRaises(ValueError), release_lock(manager.root):
                pass

    def test_prepare_resume_reuses_video_and_survives_restart(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, video, thumb = [root / name for name in ('source.mp4', 'final.mp4', 'thumb.jpg')]
            for path in (source, video, thumb):
                path.write_bytes(b'artifact')
            record = {'path': str(source), 'directory': temp, 'draft_key': 'source', 'source_url': 'https://youtu.be/12345678901', 'title': 'Test'}
            data = {'captions': track(), 'ranges': [[1, 6]], 'approved_ja': True, 'approved_en': True,
                    'made_for_kids': False, 'channel_id': TEST_CHANNEL}
            with patch('clip_downloader.release.media_info', return_value=(10, 1280)), \
                 patch('clip_downloader.release.youtube_publish.account'), \
                 patch('clip_downloader.release.youtube_publish.verify', return_value={'id': TEST_CHANNEL, 'name': 'Test'}), \
                 patch('clip_downloader.release.source_credit', return_value={'url': record['source_url']}), \
                 patch('clip_downloader.release.metadata', return_value=('Title', 'Description', 'Hook. Context.')), \
                 patch('clip_downloader.release.thumbnail', return_value=str(thumb)), \
                 patch('clip_downloader.release.run_json', return_value=['Translated A', 'Translated B']), \
                 patch('clip_downloader.release.run_local_clip', return_value={'output': str(video)}) as render:
                manager = ReleaseManager(record)
                bundle = manager.prepare(data)
                self.assertEqual(bundle['approved_hash'], bundle['visual_hash'])
                restored = ReleaseManager(record)
                self.assertEqual(restored.status()['bundle']['video'], str(video))
                restored.prepare(data)
                self.assertEqual(render.call_count, 1)
                self.assertEqual(set(bundle['cc']), set(LANGUAGES))

    def test_http_panel_and_assets_are_owned_by_source(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'source.mp4'
            source.write_bytes(b'0123456789')
            server = PreviewServer(Path(temp) / 'drafts.db')
            try:
                url = server.add(source, temp, {}, studio=True)
                with urlopen(url) as response:
                    page = response.read().decode()
                    self.assertIn('id="releaseOpen"', page)
                    self.assertIn('id="editorialReview"', page)
                memo = "二役の声の違いを比較する"
                request = Request(url+'release-editorial', data=json.dumps({'memo': memo}).encode(),
                                  headers={'Content-Type': 'application/json'})
                with urlopen(request) as response:
                    self.assertTrue(json.load(response)['accepted'])
                with urlopen(url+'release-status') as response:
                    status = json.load(response)
                    self.assertEqual(status['editorial'], memo)
                    self.assertNotIn('editorial', status['bundle'])
                with urlopen(url+'release-status') as response:
                    self.assertFalse(json.load(response)['busy'])
                record = server.sources[url.split('/')[-2]]
                server.release(record).state['bundle'] = {'video': str(source)}
                with urlopen(Request(url+'release-asset/video?v=hash', headers={'Range': 'bytes=2-4'})) as response:
                    self.assertEqual(response.read(), b'234')
                other = Path(temp) / 'other.mp4'
                other.touch()
                other_url = server.add(other, temp, {}, studio=True)
                with urlopen(other_url+'release-status') as response:
                    self.assertEqual(json.load(response)['editorial'], '')
                with self.assertRaises(HTTPError):
                    urlopen(other_url+'release-asset/video')
                with self.assertRaises(HTTPError):
                    urlopen(Request(url+'release-connect', data=b'{}', headers={'Content-Type': 'application/json', 'Origin': 'https://evil.example'}))
            finally:
                server.close()


class PublicationTests(unittest.TestCase):
    def bundle(self, root):
        files = {}
        for key in ['video', 'thumbnail', *LANGUAGES]:
            path = root / key
            path.write_bytes(key.encode())
            files[key] = str(path)
        return {'folder': str(root), 'visual_hash': 'visual', 'approved_hash': 'visual', 'channel_id': TEST_CHANNEL,
                'title': 'Title', 'description': 'Description', 'made_for_kids': False,
                'video': files['video'], 'thumbnail': files['thumbnail'], 'cc': {key: files[key] for key in LANGUAGES},
                'hashes': {key: file_digest(path) for key, path in files.items()}}

    def test_resumable_reuses_session_and_confirms_private_body(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bundle = self.bundle(root)
            state = {}
            # A lost final response must query the existing session, never insert again.
            calls = []
            def first(client, method, url, data=b'', headers=None):
                calls.append((method, data))
                if method == 'POST':
                    self.assertEqual(json.loads(data)['status']['privacyStatus'], 'private')
                    return 200, {'Location': 'https://www.googleapis.com/session'}, b''
                if not data:
                    return 308, {}, b''
                raise ValueError('connection interrupted')
            with patch.object(yt, 'request', side_effect=first), patch.object(yt, '_protect', side_effect=lambda data, **kw: data):
                with self.assertRaisesRegex(ValueError, 'interrupted'):
                    yt.upload_video(Mock(), bundle, root, state, lambda _: None, threading.Event())
                self.assertEqual(sum(method == 'POST' for method, _ in calls), 1)
                with patch.object(yt, 'request', return_value=(200, {}, b'{"id":"12345678901"}')) as resume:
                    identifier = yt.upload_video(Mock(), bundle, root, state, lambda _: None, threading.Event())
                    self.assertEqual(identifier, '12345678901')
                    self.assertEqual(resume.call_count, 1)
                    self.assertEqual(resume.call_args.args[1], 'PUT')
                    self.assertEqual(read_json(root / 'youtube.json')['video_id'], identifier)

    def test_caption_retry_reuses_video_and_rejects_changed_metadata(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bundle = self.bundle(root)
            upload_hash = digest([bundle['channel_id'], bundle['title'], bundle['description'], False, bundle['hashes']['video']])
            write_json(root / 'youtube.json', {'video_id': '12345678901', 'video_hash': bundle['hashes']['video'], 'upload_hash': upload_hash})
            tracks = []
            client = Mock()
            def get(endpoint, **params):
                if endpoint == 'videos':
                    return {'items': [{'snippet': {'channelId': TEST_CHANNEL}, 'status': {'privacyStatus': 'private'}}]}
                return {'items': tracks.copy()}
            client.get.side_effect = get
            failed = False
            def request(client, method, url, data=b'', headers=None):
                nonlocal failed
                if 'captions?' in url:
                    if len(tracks) == 1 and not failed:
                        failed = True
                        raise ValueError('caption interrupted')
                    lang = LANGUAGES[len(tracks)]
                    item = {'id': lang, 'snippet': {'name': 'ClipDownloader '+lang+' '+bundle['hashes'][lang][:12]}}
                    tracks.append(item)
                    return 200, {}, json.dumps(item).encode()
                self.assertIn('thumbnails/set', url)
                return 200, {}, b'{}'
            with patch.object(yt, 'account', return_value=client), patch.object(yt, 'verify', return_value={'id': TEST_CHANNEL}), \
                 patch.object(yt, 'request', side_effect=request), patch.object(yt, 'upload_video') as video:
                with self.assertRaisesRegex(ValueError, 'interrupted'):
                    yt.upload_bundle(bundle, lambda _: None, threading.Event())
                result = yt.upload_bundle(bundle, lambda _: None, threading.Event())
                self.assertTrue(result['complete'])
                self.assertEqual(len(tracks), 6)
                video.assert_not_called()
                changed = copy.deepcopy(bundle)
                changed['title'] = 'Changed'
                with self.assertRaisesRegex(ValueError, '開始時'):
                    yt.upload_bundle(changed, lambda _: None, threading.Event())
                Path(bundle['video']).write_bytes(b'tampered')
                with self.assertRaisesRegex(ValueError, '成果物'):
                    yt.upload_bundle(bundle, lambda _: None, threading.Event())

    def test_channel_mismatch_and_readonly_scope_fail(self):
        client = Mock(token={'scope': yt.SCOPE})
        client.get.return_value = {'items': []}
        with self.assertRaisesRegex(ValueError, '一致'):
            yt.verify(client, TEST_CHANNEL)
        client.token['scope'] = 'https://www.googleapis.com/auth/youtube.readonly'
        with self.assertRaisesRegex(ValueError, '別の許可'):
            yt.verify(client, TEST_CHANNEL)
