"""Private YouTube publication with persisted resumable upload state."""
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from clip_downloader.release_store import digest, file_digest, read_json, write_json
from clip_downloader.youtube_account import YouTubeAccount, _protect, read_client

SCOPE = 'https://www.googleapis.com/auth/youtube.force-ssl'
DEFAULT_CHANNEL = 'UC1xr0HaMIFj3GMGguKpHbOQ'
UPLOAD = 'https://www.googleapis.com/upload/youtube/v3/'


def account():
    home = Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'ClipDownloader'
    settings = read_json(home / 'settings.json')
    path = settings.get('youtube_oauth_file', '')
    if not path:
        raise ValueError('YouTube連携タブでOAuth JSONを設定してください。')
    return YouTubeAccount(read_client(path), home / 'youtube-publish-token.dat', SCOPE)


def verify(client, expected):
    if not re.fullmatch(r'UC[\w-]{22}', expected):
        raise ValueError('投稿先チャンネルIDを確認してください。')
    if not client.token or SCOPE not in client.token.get('scope', '').split():
        raise ValueError('投稿用YouTube接続を行ってください（閲覧用とは別の許可です）。')
    items = client.get('channels', part='snippet', mine='true').get('items', [])
    selected = next((item for item in items if item['id'] == expected), None)
    if not selected:
        raise ValueError('接続先が指定した投稿チャンネルと一致しません。投稿用接続で正しいアカウントを選択してください。')
    return {'id': selected['id'], 'name': selected['snippet']['title']}


def request(client, method, url, data=b'', headers=None):
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != 'https' or parsed.hostname != 'www.googleapis.com':
        raise ValueError('YouTubeのアップロードURLを確認できません。')
    values = {'Authorization': 'Bearer '+client._access_token(), **(headers or {})}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=values, method=method), timeout=90) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as error:
        if error.code == 308:
            return 308, error.headers, b''
        raise ValueError(f'YouTube APIエラー HTTP {error.code}。保存済みの投稿状態を保持しています。') from None
    except (urllib.error.URLError, TimeoutError):
        raise ValueError('YouTubeとの通信が中断しました。投稿状態を保持しました。同じ公開準備から再開してください。') from None


def multipart(metadata, content, mime):
    boundary = 'clip-'+uuid.uuid4().hex
    body = ('--'+boundary+'\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n').encode()
    body += json.dumps(metadata).encode()+('\r\n--'+boundary+'\r\nContent-Type: '+mime+'\r\n\r\n').encode()
    body += content+('\r\n--'+boundary+'--\r\n').encode()
    return body, {'Content-Type': 'multipart/related; boundary='+boundary}


def upload_video(client, bundle, root, state, report, cancel):
    video = Path(bundle['video'])
    total = video.stat().st_size
    session_file = root / 'youtube.upload-session.dat'
    session = None
    if session_file.is_file():
        session = _protect(session_file.read_bytes(), decrypt=True).decode()
    if not session:
        metadata = {'snippet': {'title': bundle['title'], 'description': bundle['description'], 'categoryId': '24'},
                    'status': {'privacyStatus': 'private', 'selfDeclaredMadeForKids': bundle['made_for_kids']}}
        _, headers, _ = request(client, 'POST', UPLOAD+'videos?uploadType=resumable&part=snippet,status',
                                 json.dumps(metadata).encode(), {'Content-Type': 'application/json; charset=UTF-8',
                                 'X-Upload-Content-Type': 'video/mp4', 'X-Upload-Content-Length': str(total)})
        session = headers.get('Location')
        if not session:
            raise ValueError('YouTubeの再開用セッションを取得できませんでした。')
        temporary = session_file.with_suffix('.tmp')
        temporary.write_bytes(_protect(session.encode()))
        temporary.replace(session_file)
    code, headers, body = request(client, 'PUT', session, headers={'Content-Length': '0', 'Content-Range': f'bytes */{total}'})
    offset = 0
    if code == 308 and headers.get('Range'):
        offset = int(headers['Range'].split('-')[-1])+1
    with video.open('rb') as file:
        while code == 308:
            if cancel.is_set():
                raise ValueError('投稿を中断しました。同じ公開準備から再開できます。')
            if offset >= total:
                raise ValueError('送信済み動画の処理状態を再確認してください。新しい動画は作成しません。')
            file.seek(offset)
            chunk = file.read(min(8*1024*1024, total-offset))
            code, headers, body = request(client, 'PUT', session, chunk,
                                          {'Content-Type': 'video/mp4', 'Content-Range': f'bytes {offset}-{offset+len(chunk)-1}/{total}'})
            if code == 308:
                confirmed = int(headers.get('Range', 'bytes=0--1').split('-')[-1])+1 if headers.get('Range') else 0
                if confirmed <= offset:
                    raise ValueError('送信位置が進みませんでした。同じ公開準備から再開してください。')
                offset = confirmed
                report(f'動画を非公開アップロード中… {offset/total:.0%}')
    result = json.loads(body)
    if not re.fullmatch(r'[\w-]{11}', result.get('id', '')):
        raise ValueError('動画IDを確認できません。再開用セッションを保持しました。')
    state['video_id'] = result['id']
    state['video_hash'] = bundle['hashes']['video']
    write_json(root / 'youtube.json', state)
    return result['id']


def upload_bundle(bundle, report, cancel):
    root = Path(bundle['folder'])
    if set(bundle.get('cc', {})) != {'en', 'id', 'th', 'zh-TW', 'es', 'ru'}:
        raise ValueError('6言語CCが揃っていません。')
    if (not 1 <= len(bundle.get('title', '')) <= 100 or not 1 <= len(bundle.get('description', '')) <= 5000
            or type(bundle.get('made_for_kids')) is not bool):
        raise ValueError('公開文・視聴者設定を確認してください。')
    client = account()
    channel = verify(client, bundle['channel_id'])
    if not bundle.get('approved_hash') or bundle['approved_hash'] != bundle['visual_hash']:
        raise ValueError('字幕の承認版を確認してください。')
    for key, path in [('video', bundle['video']), ('thumbnail', bundle['thumbnail']), *bundle['cc'].items()]:
        if file_digest(path) != bundle['hashes'][key]:
            raise ValueError('準備後に成果物が変更されています。公開準備をやり直してください。')
    state = read_json(root / 'youtube.json')
    upload_hash = digest([bundle['channel_id'], bundle['title'], bundle['description'], bundle['made_for_kids'], bundle['hashes']['video']])
    if state.get('upload_hash') != upload_hash and (state.get('video_id') or (root / 'youtube.upload-session.dat').exists()):
        raise ValueError('アップロード開始時の動画・公開文と異なります。元の内容へ戻してください。新しい動画は作成しません。')
    state.update(upload_hash=upload_hash, complete=False, original_metadata={key: bundle[key] for key in ('title', 'description', 'made_for_kids', 'channel_id')})
    write_json(root / 'youtube.json', state)
    if state.get('video_id') and state.get('video_hash') != bundle['hashes']['video']:
        raise ValueError('投稿済み動画と書き出しが異なります。自動で再投稿はしません。')
    video_id = state.get('video_id') or upload_video(client, bundle, root, state, report, cancel)
    info = client.get('videos', part='snippet,status', id=video_id).get('items', [])
    if not info or info[0]['snippet']['channelId'] != channel['id']:
        raise ValueError('投稿動画の所有チャンネルを確認できません。')
    state['privacy'] = info[0]['status']['privacyStatus']
    if state['privacy'] != 'private':
        raise ValueError('動画の公開状態が変更されています。自動変更せず停止しました。')
    existing = client.get('captions', part='snippet', videoId=video_id).get('items', [])
    for lang, path in bundle['cc'].items():
        if cancel.is_set():
            raise ValueError('字幕設定を中断しました。動画を再投稿せず続きから再開できます。')
        name = 'ClipDownloader '+lang+' '+bundle['hashes'][lang][:12]
        match = next((entry for entry in existing if entry['snippet'].get('name') == name), None)
        if not match:
            report('CCを登録中… '+lang)
            metadata = {'snippet': {'videoId': video_id, 'language': lang, 'name': name, 'isDraft': False}}
            body, headers = multipart(metadata, Path(path).read_bytes(), 'application/octet-stream')
            _, _, raw = request(client, 'POST', UPLOAD+'captions?part=snippet&uploadType=multipart', body, headers)
            match = json.loads(raw)
        state.setdefault('captions', {})[lang] = match['id']
        write_json(root / 'youtube.json', state)
    if state.get('thumbnail_hash') != bundle['hashes']['thumbnail']:
        report('サムネイルを設定中…')
        request(client, 'POST', UPLOAD+'thumbnails/set?videoId='+video_id,
                Path(bundle['thumbnail']).read_bytes(), {'Content-Type': 'image/jpeg'})
        state['thumbnail_hash'] = bundle['hashes']['thumbnail']
        write_json(root / 'youtube.json', state)
    tracks = client.get('captions', part='snippet', videoId=video_id).get('items', [])
    if not set(state['captions'].values()).issubset({item['id'] for item in tracks}):
        raise ValueError('登録済みCCの照合に失敗しました。動画を再投稿せず再開してください。')
    state.update(channel=channel, url='https://studio.youtube.com/video/'+video_id+'/edit', complete=True)
    write_json(root / 'youtube.json', state)
    return state
