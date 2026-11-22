"""Loopback-only video preview and range selection for the embedded player."""
import html
import json
import math
import os
import queue
import re
import secrets
import sqlite3
import tempfile
import threading
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from clip_downloader.caption_editor import CONTROLS, SCRIPT
from clip_downloader.captions import caption_sources, caption_track, import_rows, speaker_catalog
from clip_downloader.local_clip import LocalClipRequest

PAGE = r'''<!doctype html><html lang="ja"><meta charset="utf-8"><title>__SCREEN__</title>
<style>
body{background:#141923;color:#eef;font:16px sans-serif;max-width:1540px;margin:24px auto;padding:0 20px}
video{display:block;width:100%;max-height:65vh;background:black}
button,input{font:inherit;border-radius:6px;box-sizing:border-box}
button{cursor:pointer;padding:8px 10px;white-space:nowrap}
input{width:110px;padding:8px 6px;font-variant-numeric:tabular-nums}
.header-tools,.control-row,.time-fields,.time-field,.transport,.actions{display:flex;align-items:center;gap:8px}
.control-row{justify-content:space-between;flex-wrap:wrap;gap:12px;margin-top:12px;font-size:14px}
.time-fields{flex-wrap:wrap;gap:12px}.time-field{white-space:nowrap}
.transport{margin-left:auto;justify-content:flex-end;flex-wrap:wrap}
#clock{font-variant-numeric:tabular-nums;white-space:nowrap}
#toggle{min-width:60px}.actions{justify-content:flex-end;margin-top:12px}
#status{min-height:2em}h1{font-size:20px}
body{color-scheme:dark;font-family:"Segoe UI","Meiryo",sans-serif}
header h1{overflow-wrap:anywhere}.views,.toolbar{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.views{margin:14px 0}.views button[aria-pressed=true]{background:#274768;color:white;border-color:#76b8f1}
.workspace{display:grid;grid-template-columns:minmax(320px,.85fr) minmax(0,1.25fr);gap:16px;align-items:start}
.panel{min-width:0;padding:14px;border:1px solid #394353;border-radius:10px;background:#1c2430}
.panel h2{font-size:17px;margin:12px 0}.panel fieldset{min-width:0}.toolbar{margin:12px 0}
#topicName{width:min(100%,18em)}#ranges{padding-left:1.6em}#ranges button{max-width:100%;white-space:normal}
.actions{flex-wrap:wrap}.transport{margin-left:0}#cueList{display:block;width:100%;padding:4px}
#cueList option{padding:5px 3px}.panel textarea{box-sizing:border-box}.time-fields{min-width:0}
body.preview-mode .editing{display:none}body.preview-mode .workspace{display:block}
body.preview-mode #video{max-height:76vh}.panel select{max-width:100%}
@media(max-width:820px){.workspace{grid-template-columns:minmax(0,1fr)}}
</style>
<header style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap">
<h1 title="__TITLE__">__SCREEN__ · __TITLE__</h1><div class="header-tools"><label>表示倍率 <select id="zoom" style="font:inherit">
<option>75%</option><option selected>100%</option><option>125%</option><option>150%</option><option>200%</option>
</select></label><button id="fullVideo">全画面</button></div></header><div id="draft" data-state="__DRAFT__" role="status"></div>__VIEW_TABS__
<main class="workspace"><section class="panel"><div class="video-stage"><div id="monitor"><video id="video" controls controlslist="nofullscreen" preload="metadata" src="media"></video>
<img id="speakerIcon" alt="" hidden></div></div>
<div class="transport"><span>現在位置</span><strong id="clock">00:00:00.0</strong><button id="back">−5秒</button><button id="forward">＋5秒</button><button id="toggle">再生</button></div>
<div class="video-tools"><h2 class="editing">__RANGE_LABEL__</h2><div class="control-row">
 <div class="time-fields editing">
  <div class="time-field"><label for="start">開始</label><input id="start" value="00:00:00.0"><button id="markStart">ここから</button></div>
  <div class="time-field"><label for="end">終了</label><input id="end" value="00:00:30.0"><button id="markEnd">ここまで</button></div>
  <button id="range">選択範囲を再生</button><button id="addRange">区間を追加</button>
 </div>
</div>
<section class="editing">
__TOPIC_INPUT__
<div class="toolbar"><button id="updateRange" disabled>選択区間を更新</button></div>
<ol id="ranges"></ol></section><p id="summary"></p>
<div class="toolbar">__PREVIEW_BUTTON__<button id="export">切り出し開始</button></div>
<span id="previewProgress" role="status"></span></div></section>
__EDITOR__</main>
__PREVIEW_DIALOG__
<p id="status" role="status"></p><p>時刻はこのファイルの先頭から。元動画は残ります。切り出しの進捗・停止はアプリのキューで確認できます。</p>
<script>
const v=document.getElementById('video'),s=document.getElementById('start'),e=document.getElementById('end'),status=document.getElementById('status'),go=document.getElementById('export');
const draft=document.getElementById('draft'),zoom=document.getElementById('zoom');
const initial=JSON.parse(draft.dataset.state);
let {revision,ranges,selected}=initial;
const topicName=document.getElementById('topicName');
const titles=initial.topicTitles || ranges.map(()=>'');
if(topicName)topicName.value=initial.topicInput ?? titles[selected] ?? '';
if(topicName)topicName.oninput=saveDraft;
let stopAt=null;
function applyZoom(){document.documentElement.style.zoom=zoom.value}
function saveDraft(){
 try{
  const xhr=new XMLHttpRequest();
  xhr.open('POST','draft',false);
  xhr.setRequestHeader('Content-Type','application/json');
  xhr.send(JSON.stringify({revision,ranges,selected,...(topicName?{topicTitles:titles,topicInput:topicName.value}:{}),start:s.value,end:e.value,zoom:zoom.value,captions:track??undefined}));
  if(xhr.status!==200)throw Error(xhr.responseText?JSON.parse(xhr.responseText).error:'アプリとの接続を確認してください。');
  revision=JSON.parse(xhr.responseText).revision;
  draft.textContent='';
 }catch(err){draft.textContent='下書きを保存できませんでした。'+err.message}
}
zoom.onchange=()=>{applyZoom();saveDraft()};
s.oninput=e.oninput=saveDraft;

function renderRanges(save=true){
 const list=document.getElementById('ranges');list.replaceChildren();
 ranges.forEach(([a,b],i)=>{
  const row=document.createElement('li');row.style.marginBottom='8px';
  const label=document.createElement('button');label.textContent=`${i+1}. ${fmt(a)} ～ ${fmt(b)} (${fmt(b-a)})${i===selected?' 選択中':''}`;
  if(titles[i])label.textContent=titles[i]+'　'+label.textContent;
  label.onclick=()=>{selected=i;if(topicName)topicName.value=titles[i];s.value=fmt(a);e.value=fmt(b);stopAt=null;v.currentTime=a;renderRanges()};row.append(label);
  for(const [text,action,disabled] of [
   ['↑',()=>moveRange(i,-1),i===0],['↓',()=>moveRange(i,1),i===ranges.length-1],
   ['削除',()=>{ranges.splice(i,1);titles.splice(i,1);selected=-1;if(topicName)topicName.value='';renderRanges()},false]]){
   const button=document.createElement('button');button.textContent=text;button.disabled=disabled;button.onclick=action;row.append(button);
  }list.append(row);
 });
 document.getElementById('updateRange').disabled=selected<0;
 document.getElementById('summary').textContent=ranges.length?`${ranges.length}区間 / 合計 ${fmt(ranges.reduce((t,[a,b])=>t+b-a,0))}：上から順に結合します。未登録の入力値は出力に含みません。`:'登録区間なし：開始・終了の1区間を出力します。';
 if(save)saveDraft();
 go.textContent=ranges.length?'登録区間を結合して切り出し':'切り出し開始';
}
function moveRange(i,d){[ranges[i],ranges[i+d]]=[ranges[i+d],ranges[i]];[titles[i],titles[i+d]]=[titles[i+d],titles[i]];selected=i+d;if(topicName)topicName.value=titles[selected]; s.value=fmt(ranges[selected][0]);e.value=fmt(ranges[selected][1]);renderRanges()}
document.getElementById('addRange').onclick=()=>{try{if(ranges.length>=100)throw Error('区間は100件以内にしてください。');ranges.push(bounds());titles.push((topicName?.value||'').trim());selected=ranges.length-1;renderRanges();status.textContent='区間を追加しました。'}catch(err){status.textContent=err.message}};
document.getElementById('updateRange').onclick=()=>{try{if(selected<0)return;ranges[selected]=bounds();titles[selected]=(topicName?.value||'').trim();renderRanges();status.textContent='区間を更新しました。'}catch(err){status.textContent=err.message}};
function fmt(t){let n=Math.round(t*10);return `${String(Math.floor(n/36000)).padStart(2,'0')}:${String(Math.floor(n/600)%60).padStart(2,'0')}:${String(Math.floor(n/10)%60).padStart(2,'0')}.${n%10}`}
function parse(t){if(!/^\d+(?::\d{1,2}){0,2}(?:\.\d+)?$/.test(t.trim()))throw Error('時刻は時:分:秒または秒数で入力してください。');let a=t.trim().split(':').map(Number);if(a.slice(1).some(x=>x>=60))throw Error('分・秒は60未満にしてください。');return a.reduce((x,y)=>x*60+y,0)}
function bounds(){let a=parse(s.value),b=parse(e.value);if(!Number.isFinite(v.duration)||a<0||b<=a||b>v.duration+.05)throw Error('開始・終了が動画の範囲内か確認してください。');return [a,b]}
if(initial.analysisRange && !revision){
 s.value=String(initial.analysisRange[0]);e.value=String(initial.analysisRange[1]);
}
if(initial.start!==undefined){
 s.value=initial.start;e.value=initial.end;zoom.value=initial.zoom;applyZoom();
 draft.textContent='編集中の区間を復元しました。';
}
renderRanges(false);
v.addEventListener('loadedmetadata',()=>{
 if(initial.end===undefined && !initial.analysisRange)e.value=fmt(Math.min(30,v.duration));
 if(selected>=0)v.currentTime=ranges[selected][0];
 else if(initial.analysisRange)v.currentTime=initial.analysisRange[0];
});
v.addEventListener('timeupdate',()=>{document.getElementById('clock').textContent=fmt(v.currentTime);if(stopAt!==null&&v.currentTime>=stopAt){const end=stopAt;stopAt=null;v.pause();v.currentTime=end}});
v.addEventListener('error',()=>{status.textContent='この形式を内蔵プレーヤーで再生できません。一覧の右クリックから「時刻入力でクリップ」をお試しください。'});
const toggle=document.getElementById('toggle');
function syncToggle(){toggle.textContent=v.paused?'再生':'停止'}
v.addEventListener('play',syncToggle);v.addEventListener('pause',syncToggle);v.addEventListener('ended',syncToggle);
toggle.onclick=async()=>{try{if(v.paused){await v.play()}else{v.pause()}}catch(err){status.textContent=err.message}};
document.getElementById('back').onclick=()=>{stopAt=null;v.currentTime=Math.max(0,v.currentTime-5)};
document.getElementById('forward').onclick=()=>{stopAt=null;v.currentTime=Math.min(v.duration,v.currentTime+5)};
document.getElementById('markStart').onclick=()=>{s.value=fmt(v.currentTime);saveDraft()};
document.getElementById('markEnd').onclick=()=>{e.value=fmt(v.currentTime);saveDraft()};
document.getElementById('range').onclick=async()=>{try{let [a,b]=bounds();stopAt=b;v.currentTime=a;await v.play()}catch(err){status.textContent=err.message}};
go.onclick=async()=>{try{let intervals=ranges.length?ranges.map(pair=>[...pair]):[bounds()];go.disabled=true;status.textContent='キューへ追加中…';let r=await fetch('clip',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ranges:intervals,captions:track??undefined})});let data=await r.json();if(!r.ok)throw Error(data.error);for(let n=0;n<30;n++){await new Promise(r=>setTimeout(r,500));let response=await fetch('result/'+data.id);if(!response.ok)throw Error('アプリとの接続を確認してください。');let result=await response.json();if(result.error)throw Error(result.error);if(result.done){status.textContent='切り出しを開始しました。アプリのキューで進捗を確認できます。';return}}throw Error('受付結果を確認できません。再実行前にアプリのキューを確認してください。')}catch(err){status.textContent=err.message}finally{go.disabled=false}};
const el=id=>document.getElementById(id);
document.addEventListener('keydown',event=>{
 if(event.code!=='Space'||event.isComposing||event.altKey||event.ctrlKey||event.metaKey||
    event.target.closest?.('input,textarea,select,[contenteditable="true"],[role="textbox"]'))return;
 event.preventDefault();
 if(event.repeat)return;
 const player=el('previewDialog')?.open?el('finishedVideo'):v;
 if(player.paused)player.play().catch(err=>{status.textContent=err.message});else player.pause();
},true);
el('fullVideo').onclick=()=>document.fullscreenElement?document.exitFullscreen():el('monitor').requestFullscreen();
__CAPTION_SCRIPT__
</script></html>'''


def editor_page(studio):
    screen = 'ClipStudio' if studio else '範囲クリップ'
    page = PAGE.replace('__SCREEN__', screen).replace('__RANGE_LABEL__', 'トピック・区間編集' if studio else '切り出す区間')
    for key, markup in {
        '__VIEW_TABS__': '<nav class="views" aria-label="画面レイアウト"><button id="editView" aria-pressed="true">字幕編集・トピック作成</button>\n<button id="previewView" aria-pressed="false">プレビュー</button></nav>',
        '__TOPIC_INPUT__': '<label>トピック名 <input id="topicName" maxlength="100" placeholder="任意"></label>',
        '__PREVIEW_BUTTON__': '<button id="previewCut">完成プレビュー</button>',
        '__EDITOR__': '<section class="panel editing">' + CONTROLS + '</section>',
        '__PREVIEW_DIALOG__': '<dialog id="previewDialog"><button id="closePreview">閉じる</button><video id="finishedVideo" controls></video></dialog>',
    }.items():
        page = page.replace(key, markup if studio else '')
    if not studio:
        page = page.replace('class="workspace"', 'class="workspace" style="display:block;max-width:1050px;margin:auto"')
    return page.replace('__CAPTION_SCRIPT__', SCRIPT if studio else 'const track=null;')


class PreviewServer:
    def __init__(self, draft_db=None):
        self.draft_db = draft_db or (Path(os.environ.get('LOCALAPPDATA', Path.home()))
                                     / 'ClipDownloader' / 'clip-drafts.db')
        self.sources = {}
        self.results = {}
        self.preview_folder = tempfile.TemporaryDirectory(prefix='clip-preview-')
        self.pending = queue.SimpleQueue()
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def reply(self, code, data):
                body = json.dumps(data).encode()
                self.send_response(code)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(body)

            def source(self):
                if self.headers.get('Host') != f'127.0.0.1:{owner.server.server_port}':
                    return None, None
                parts = self.path.split('/')
                return owner.sources.get(parts[1]) if len(parts) >= 3 else None, '/'.join(parts[2:])

            def do_GET(self):
                record, action = self.source()
                if record is None:
                    self.send_error(404)
                    return
                if action == 'speakers':
                    try:
                        self.reply(200, speaker_catalog(record['caption_path']))
                    except (OSError, ValueError, TypeError, KeyError, IndexError) as error:
                        self.reply(400, {'error': str(error)})
                    return
                if action.startswith('result/'):
                    job = record['previews'].get(action[7:])
                    if job is not None:
                        if job.state == 'done':
                            self.reply(200, {'media': 'render/'+action[7:]})
                        elif job.state in ('error', 'cancelled'):
                            self.reply(400, {'error': job.progress})
                        else:
                            self.reply(200, {'progress': job.progress})
                        return
                    self.reply(200, owner.results.get(action[7:], {'error': '受付が見つかりません。'}))
                    return
                if not action:
                    try:
                        draft = owner.load_draft(record['draft_key'])
                        if not record['subtitles'] and not draft['revision']:
                            old = owner.load_draft(record['legacy_key'])
                            if record['studio']:
                                draft.update(old, revision=0)
                            else:
                                draft.update({k: old[k] for k in ('ranges', 'selected', 'start', 'end', 'zoom') if k in old})
                        if record['subtitles']:
                            draft['analysisRange'] = record['analysis_range']
                        if record['initial_track'] is not None:
                            draft.setdefault('captions', record['initial_track'])
                    except (OSError, sqlite3.Error) as error:
                        self.send_error(500, explain=html.escape(str(error)))
                        return
                    template = editor_page(record['studio'])
                    values = {'__TITLE__': html.escape(record['title']),
                              '__DRAFT__': html.escape(json.dumps(draft, ensure_ascii=False))}
                    body = re.sub(r'__TITLE__|__DRAFT__', lambda m: values[m[0]], template).encode()
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/html; charset=utf-8')
                    self.send_header('Content-Length', str(len(body)))
                    self.send_header('Referrer-Policy', 'no-referrer')
                    self.end_headers()
                    self.wfile.write(body)
                    return
                media = record['path']
                if action.startswith('render/'):
                    job = record['previews'].get(action[7:])
                    if job is None or job.state != 'done':
                        self.send_error(404)
                        return
                    media = job.terminal['result']['output']
                elif action != 'media':
                    self.send_error(404)
                    return
                try:
                    with Path(media).open('rb') as file:
                        size = file.seek(0, 2)
                        start, end = 0, size-1
                        range_header = self.headers.get('Range')
                        if range_header:
                            match = re.fullmatch(r'bytes=(\d*)-(\d*)', range_header)
                            if not match or not any(match.groups()):
                                self.send_error(416)
                                return
                            left, right = match.groups()
                            start = int(left) if left else max(0, size-int(right))
                            end = min(size-1, int(right)) if left and right else size-1
                            if start > end or start >= size:
                                self.send_error(416)
                                return
                        self.send_response(206 if range_header else 200)
                        self.send_header('Content-Type', 'video/mp4')
                        self.send_header('Accept-Ranges', 'bytes')
                        self.send_header('Content-Length', str(end-start+1))
                        if range_header:
                            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
                        self.end_headers()
                        file.seek(start)
                        remaining = end-start+1
                        while remaining:
                            data = file.read(min(256*1024, remaining))
                            if not data:
                                break
                            self.wfile.write(data)
                            remaining -= len(data)
                except (ConnectionError, OSError):
                    return

            def do_POST(self):
                record, action = self.source()
                origin = self.headers.get('Origin')
                if record is None or action not in ('clip', 'draft', 'preview') or origin not in (None, owner.origin):
                    self.send_error(403)
                    return
                try:
                    size = int(self.headers.get('Content-Length', '0'))
                    if not 0 < size <= 8 * 1024 * 1024 or self.headers.get('Content-Type') != 'application/json':
                        raise ValueError('不正なリクエストです。')
                    data = json.loads(self.rfile.read(size))
                    if action == 'draft':
                        revision = owner.save_draft(record['draft_key'], data)
                        if revision is None:
                            self.reply(409, {'error': '別の画面で更新されています。動画を開き直してください。'})
                        else:
                            self.reply(200, {'revision': revision})
                        return
                    pairs = data.get('ranges', [[data.get('start'), data.get('end')]])
                    if not isinstance(pairs, list) or not 1 <= len(pairs) <= 100:
                        raise ValueError('区間は1〜100件で指定してください。')
                    if any(not isinstance(pair, list) or len(pair) != 2 for pair in pairs):
                        raise ValueError('各区間の開始・終了を指定してください。')
                    ranges = tuple((float(a), float(b)) for a, b in pairs)
                    directory = owner.preview_folder.name if action == 'preview' else record['directory']
                    request = LocalClipRequest(record['path'], directory, *ranges[0],
                                               record['title'], record['source_url'], ranges, data.get('captions'))
                    request.validate()
                except (ValueError, TypeError, KeyError, AttributeError, OSError, sqlite3.Error) as error:
                    self.reply(400, {'error': str(error)})
                    return
                key = secrets.token_urlsafe(18)
                owner.results[key] = {'done': False}
                owner.pending.put((key, request, record if action == 'preview' else None))
                self.reply(202, {'id': key})

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.origin = f'http://127.0.0.1:{self.server.server_port}'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def load_draft(self, key):
        empty = {'revision': 0, 'ranges': [], 'selected': -1}
        if not self.draft_db.exists():
            return empty
        with closing(sqlite3.connect(self.draft_db)) as db:
            self.prepare_drafts(db)
            row = db.execute('SELECT revision, state FROM drafts WHERE source=?', (key,)).fetchone()
        return dict(json.loads(row[1]), revision=row[0]) if row else empty

    @staticmethod
    def prepare_drafts(db):
        db.execute('CREATE TABLE IF NOT EXISTS drafts '
                   '(source TEXT PRIMARY KEY, revision INTEGER NOT NULL, state TEXT NOT NULL)')

    def save_draft(self, key, data):
        ranges, selected, revision = data['ranges'], data['selected'], data['revision']
        if (not isinstance(ranges, list) or len(ranges) > 100
                or any(not isinstance(pair, list) or len(pair) != 2
                       or not all(type(x) in (int, float) and math.isfinite(x) for x in pair)
                       or not 0 <= pair[0] < pair[1] for pair in ranges)
                or type(selected) is not int or not -1 <= selected < len(ranges)
                or type(revision) is not int or revision < 0
                or any(not isinstance(data[k], str) or len(data[k]) > 128 for k in ('start', 'end'))
                or data['zoom'] not in ('75%', '100%', '125%', '150%', '200%')):
            raise ValueError('下書きの形式を確認してください。')
        fields = {k: data[k] for k in ('ranges', 'selected', 'start', 'end', 'zoom')}
        if 'topicTitles' in data:
            titles, name = data['topicTitles'], data.get('topicInput', '')
            if (not isinstance(titles, list) or len(titles) != len(ranges)
                    or any(not isinstance(t, str) or len(t) > 100 for t in [*titles, name])):
                raise ValueError('トピック名を確認してください。')
            fields.update(topicTitles=titles, topicInput=name)
        if 'captions' in data:
            fields['captions'] = caption_track(data['captions'])
        state = json.dumps(fields, ensure_ascii=False)
        self.draft_db.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.draft_db)) as db, db:
            self.prepare_drafts(db)
            if revision == 0:
                cursor = db.execute('INSERT OR IGNORE INTO drafts VALUES (?, 1, ?)', (key, state))
            else:
                cursor = db.execute('UPDATE drafts SET revision=revision+1, state=? '
                                    'WHERE source=? AND revision=?', (state, key, revision))
            return revision + 1 if cursor.rowcount else None

    def add(self, path, directory, record, *, subtitles=None, studio=False):
        key = secrets.token_urlsafe(24)
        stat = path.stat()
        identity = [os.path.normcase(str(path.resolve())), stat.st_size, stat.st_mtime_ns]
        legacy_key = json.dumps(identity)
        if not subtitles:
            identity.append("studio" if studio else "range")
        if subtitles:
            identity.append(os.path.normcase(str(subtitles.resolve())))
        draft_key = json.dumps(identity)
        initial_track = None
        caption_path = subtitles
        if studio or subtitles:
            draft = self.load_draft(draft_key)
            if not draft['revision'] and not subtitles:
                draft = self.load_draft(legacy_key)
            if 'captions' not in draft:
                if not caption_path:
                    sources = caption_sources(path)
                    if sources:
                        caption_path = sources[0][1]
                if caption_path:
                    initial_track = {'mode': 'both', 'position': 'bottom', 'size': 44,
                                     'rows': import_rows(caption_path)}
        self.sources[key] = {'draft_key': draft_key, 'path': str(path), 'previews': {}, 'directory': directory,
                             'studio': bool(studio or subtitles), 'legacy_key': legacy_key,
                             'subtitles': subtitles, 'initial_track': initial_track, 'caption_path': caption_path,
                             'analysis_range': record.get('range'),
                             'title': str(record.get('title') or path.stem),
                             'source_url': record.get('source_url', '')}
        return f'{self.origin}/{key}/'

    def poll(self, submit):
        while True:
            try:
                key, request, *preview = self.pending.get_nowait()
            except queue.Empty:
                return
            try:
                job = submit(request)
                if preview and preview[0] is not None:
                    renders = preview[0]['previews']
                    for old_key, old_job in list(renders.items()):
                        if old_job.state == 'done':
                            output = Path(old_job.terminal['result']['output'])
                            if output.is_relative_to(self.preview_folder.name):
                                try:
                                    output.unlink(missing_ok=True)
                                except OSError:
                                    continue
                            del renders[old_key]
                    renders[key] = job
                self.results[key] = {'done': True}
            except (ValueError, OSError) as error:
                self.results[key] = {'error': str(error)}

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.preview_folder.cleanup()
