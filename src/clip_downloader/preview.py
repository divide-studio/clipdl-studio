"""Loopback-only video preview and range selection for the embedded player."""
import html
import json
import math
import os
import queue
import re
import secrets
import sqlite3
import subprocess
import tempfile
import threading
from contextlib import closing
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from clip_downloader import codex_checks_ui, scouting, studio_design, timeline
from clip_downloader.caption_editor import CONTROLS, SCRIPT
from clip_downloader.captions import caption_sources, caption_track, import_rows, speaker_catalog
from clip_downloader.characters import profile_aliases
from clip_downloader.local_clip import LocalClipRequest
from clip_downloader.outro import intro_music_path, music_path
from clip_downloader.speaker_colors import COLORS
from clip_downloader.thumbnail_references import capture_reference, reference_folder, reference_path
from clip_downloader.waveform import PEAKS_PER_SECOND, WINDOW_SECONDS, waveform

PAGE = r'''<!doctype html><html lang="ja"><meta charset="utf-8"><title>__SCREEN__</title>
<style>
body{background:#f7f7f8;color:#252525;font:16px sans-serif;max-width:1540px;margin:24px auto;padding:0 20px}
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
body{color-scheme:light;font-family:"Segoe UI","Meiryo",sans-serif}
header h1{overflow-wrap:anywhere}.views,.toolbar{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.views{margin:0;flex-wrap:nowrap}.header-tools{flex-shrink:0}.views button[aria-pressed=true]{background:#dcece5;color:#252525;border-color:#abcabd}
.workspace{display:grid;grid-template-columns:minmax(320px,.85fr) minmax(0,1.25fr);gap:16px;align-items:start}
.panel{min-width:0;padding:14px;border:1px solid #dddddf;border-radius:16px;background:#ffffff}
.panel h2{font-size:17px;margin:12px 0}.panel fieldset{min-width:0}.toolbar{margin:12px 0}
#ranges li{display:flex;align-items:center;flex-wrap:wrap;gap:4px}#ranges .range-title{width:14em;max-width:100%;flex:1 1 9em}
#topicName{width:min(100%,18em)}#ranges{padding-left:1.6em}#ranges button{max-width:100%;white-space:normal}
.actions{flex-wrap:wrap}.transport{margin-left:0}#cueList{display:block;width:100%;padding:4px}
#cueList option{padding:5px 3px}.panel textarea{box-sizing:border-box}.time-fields{min-width:0}
body.preview-mode .editing{display:none}body.preview-mode .workspace{display:block}
body.preview-mode #video{max-height:76vh}.panel select{max-width:100%}
@media(max-width:820px){.workspace{grid-template-columns:minmax(0,1fr)}}
button,input,select,textarea{font-family:inherit;color:#252525;background:#ffffff;border:1px solid #dddddf;border-radius:10px}
button{transition:background .12s,border-color .12s}button:hover{background:#eeeeef;border-color:#c7c7ca}
button:disabled{opacity:.45;cursor:default}button:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible{outline:2px solid #648c79;outline-offset:2px}
fieldset{border:1px solid #dddddf;border-radius:12px}legend{color:#676767}select{padding:3px 6px}textarea{padding:8px}
*{scrollbar-color:#b4b4b8 #f7f7f8;scrollbar-width:thin}
</style>
<header style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap">
<h1 title="__TITLE__">__SCREEN__ · __TITLE__</h1><div class="header-tools"><label>表示倍率 <select id="zoom" style="font:inherit">
<option>75%</option><option selected>100%</option><option>125%</option><option>150%</option><option>200%</option>
</select></label>__VIEW_TABS__<button id="fullVideo">全画面</button></div></header>__RENDER_INDICATOR__<div id="draft" data-state="__DRAFT__" role="status"></div>
<main class="workspace"><section class="panel"><div class="video-stage"><div id="monitor"><video id="video" controls controlslist="nofullscreen" preload="metadata" src="media"></video>
<div class="caption-panel" data-edge="top" hidden></div><div class="caption-panel" data-edge="bottom" hidden></div><img class="speaker-icon" data-edge="top" alt="" hidden><img class="speaker-icon" data-edge="bottom" alt="" hidden></div></div>
<div class="transport"><span>現在位置</span><strong id="clock">00:00:00.0</strong><button id="back">−5秒</button><button id="forward">＋5秒</button><button id="toggle">再生</button>__FOLLOW_TL__</div>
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
<ol id="ranges"></ol></section><p id="summary"></p>__INTRO_SETTINGS__
<div class="toolbar">__PREVIEW_BUTTON__<button id="export">切り出し開始</button></div>
<span id="previewProgress" role="status"></span></div></section>
__EDITOR__</main>
__PREVIEW_DIALOG__
<p id="status" role="status"></p><p>時刻はこのファイルの先頭から。元動画は残ります。切り出しの進捗・停止はアプリのキューで確認できます。</p>
<script>
let v=document.getElementById('video');
let standbyVideo=null;
const videoListeners=[];
function bindVideo(player,type,callback){player.addEventListener(type,event=>{if(player===v)callback(event)})}
function onVideo(type,callback){videoListeners.push([type,callback]);bindVideo(v,type,callback);if(standbyVideo)bindVideo(standbyVideo,type,callback)}
const s=document.getElementById('start'),e=document.getElementById('end'),status=document.getElementById('status'),go=document.getElementById('export');
const draft=document.getElementById('draft'),zoom=document.getElementById('zoom');
const initial=JSON.parse(draft.dataset.state);
let {revision,ranges,selected}=initial;
const topicName=document.getElementById('topicName');
const topicTitle=document.getElementById('topicTitle');
if(topicTitle){topicTitle.value=initial.topicTitle||'';topicTitle.oninput=saveDraft}
const titles=initial.topicTitles || ranges.map(()=>'');
if(topicName)topicName.value=initial.topicInput ?? titles[selected] ?? '';
if(topicName)topicName.oninput=()=>{
 if(topicName.dataset.liveTitle==='true'&&selected>=0){titles[selected]=topicName.value.trim();renderRanges(false)}
 saveDraft();
};
let stopAt=null;
function applyZoom(){document.documentElement.style.zoom=zoom.value}
function saveDraft(){
 try{
  if(typeof flushCaptionEdit==='function'&&!flushCaptionEdit(false))return false;
  if(typeof invalidateCodexChecks==='function')invalidateCodexChecks();
  if(typeof refreshSectionTitles==='function')refreshSectionTitles();
  const xhr=new XMLHttpRequest();
  xhr.open('POST','draft',false);
  xhr.setRequestHeader('Content-Type','application/json');
  xhr.send(JSON.stringify({revision,ranges,selected,studioLayout:window.studioLayout,...(typeof codexReviewed!=='undefined'?{codexReviewed}:{}),...(topicTitle?{topicTitle:topicTitle.value}:track?.intro?{topicTitle:track.intro.title}:initial.topicTitle!==undefined?{topicTitle:initial.topicTitle}:{}),...(initial.clipTopicsLoaded?{clipTopicsLoaded:true}:{}),...window.rangeOutputState?.(),...(typeof reviewState==='function'?reviewState():{}),...(topicName?{topicTitles:titles,topicInput:topicName.value}:{}),start:s.value,end:e.value,zoom:zoom.value,captions:track??undefined}));
  if(xhr.status!==200)throw Error(xhr.responseText?JSON.parse(xhr.responseText).error:'アプリとの接続を確認してください。');
  revision=JSON.parse(xhr.responseText).revision;
  if(document.getElementById('saveState'))el('saveState').textContent='✓ 保存済み';
  draft.textContent='';return true;
 }catch(err){if(document.getElementById('saveState'))el('saveState').textContent='未保存';draft.textContent='下書きを保存できませんでした。'+err.message;return false}
}
zoom.onchange=()=>{applyZoom();saveDraft()};
s.oninput=e.oninput=saveDraft;

function renderRanges(save=true){
 const list=document.getElementById('ranges');list.replaceChildren();
 ranges.forEach(([a,b],i)=>{
  const row=document.createElement('li');row.style.marginBottom='8px';
  const label=document.createElement('button');label.textContent=`${i+1}. ${fmt(a)} ～ ${fmt(b)} (${fmt(b-a)})${i===selected?' 選択中':''}`;
  if(titles[i]&&topicName?.dataset.liveTitle!=='true')label.textContent=titles[i]+'　'+label.textContent;
  label.onclick=()=>selectRange(i);row.append(label);
  if(topicName?.dataset.liveTitle==='true'){
   const title=document.createElement('input');
   title.className='range-title';title.maxLength=100;title.value=titles[i]||'';
   title.placeholder='区間タイトル（任意）';title.setAttribute('aria-label',`区間${i+1}のタイトル`);
   title.oninput=()=>{titles[i]=title.value.trim();if(selected===i)topicName.value=title.value;saveDraft()};
   row.append(title);
   if(!document.getElementById('captions')){
   const endButton=document.createElement('button');
   endButton.className='range-end';endButton.textContent='終了5秒前';
   endButton.setAttribute('aria-label',`区間${i+1}の終了5秒前へ移動`);
   endButton.onclick=()=>selectRange(i,true);row.append(endButton);
   }
  }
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
 window.refreshClipRanges?.();
}
function selectRange(i,nearEnd=false){
 const [a,b]=ranges[i];selected=i;
 if(topicName)topicName.value=titles[i]||'';
 s.value=fmt(a);e.value=fmt(b);stopAt=null;
 v.currentTime=nearEnd?Math.max(a,b-5):a;
 renderRanges();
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

}
renderRanges(false);
onVideo('loadedmetadata',()=>{
 if(initial.end===undefined && !initial.analysisRange)e.value=fmt(Math.min(30,v.duration));
 if(typeof restoreReview==='function'&&restoreReview())return;
 if(selected>=0)v.currentTime=ranges[selected][0];
 else if(initial.analysisRange)v.currentTime=initial.analysisRange[0];
});
onVideo('timeupdate',()=>{document.getElementById('clock').textContent=fmt(v.currentTime);if(stopAt!==null&&v.currentTime>=stopAt){const end=stopAt;stopAt=null;v.pause();v.currentTime=end}});
onVideo('error',()=>{status.textContent='この形式を内蔵プレーヤーで再生できません。一覧の右クリックから「時刻入力でクリップ」をお試しください。'});
const toggle=document.getElementById('toggle');
function syncToggle(){toggle.textContent=v.paused?'再生':'停止'}
onVideo('play',syncToggle);onVideo('pause',syncToggle);onVideo('ended',syncToggle);
toggle.onclick=async()=>{try{if(v.paused){await v.play()}else{v.pause()}}catch(err){status.textContent=err.message}};
document.getElementById('back').onclick=()=>{stopAt=null;v.currentTime=Math.max(0,v.currentTime-5)};
document.getElementById('forward').onclick=()=>{stopAt=null;v.currentTime=Math.min(v.duration,v.currentTime+5)};
document.getElementById('markStart').onclick=()=>{s.value=fmt(v.currentTime);saveDraft()};
document.getElementById('markEnd').onclick=()=>{e.value=fmt(v.currentTime);saveDraft()};
document.getElementById('range').onclick=async()=>{try{let [a,b]=bounds();stopAt=b;v.currentTime=a;await v.play()}catch(err){status.textContent=err.message}};
go.onclick=async()=>{if(typeof renderId!=='undefined'&&renderId){status.textContent='進行中の書き出しを完了またはキャンセルしてください。';return}try{let intervals=ranges.length?ranges.map(pair=>[...pair]):[bounds()];go.disabled=true;status.textContent='キューへ追加中…';let r=await fetch('clip',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ranges:intervals,captions:track??undefined,...{rangeTitles:ranges.length?titles:['']},...(topicTitle?{topicTitle:topicTitle.value}:track?.intro?.title?{topicTitle:track.intro.title}:initial.topicTitle?{topicTitle:initial.topicTitle}:{} )})});let data=await r.json();if(!r.ok)throw Error(data.error);if(typeof monitorRender==='function')monitorRender(data.id);for(let n=0;n<30;n++){await new Promise(r=>setTimeout(r,500));let response=await fetch('result/'+data.id);if(!response.ok)throw Error('アプリとの接続を確認してください。');let result=await response.json();if(result.error)throw Error(result.error);if(result.done){status.textContent='切り出しを開始しました。進捗は画面上部とアプリのキューで確認できます。';return}}throw Error('受付結果を確認できません。再実行前にアプリのキューを確認してください。')}catch(err){status.textContent=err.message}finally{go.disabled=false}};
const el=id=>document.getElementById(id);
document.addEventListener('keydown',event=>{
 if(event.code!=='Space'||event.isComposing||event.altKey||event.ctrlKey||event.metaKey||el('production')?.open||
    event.target.closest?.('input,textarea,select,[contenteditable="true"],[role="textbox"]'))return;
 event.preventDefault();
 if(event.repeat)return;
 if(el('referenceDialog')?.open)return;
 const player=el('previewDialog')?.open?el('finishedVideo'):v;
 if(player===v&&(document.body.classList.contains('preview-mode')||(typeof outroActive!=='undefined'&&outroActive))){el('toggle').click();return}
 if(player.paused)player.play().catch(err=>{status.textContent=err.message});else player.pause();
},true);
el('fullVideo').onclick=()=>document.fullscreenElement?document.exitFullscreen():el('monitor').requestFullscreen();
__CAPTION_SCRIPT__
</script></html>'''


def editor_page(studio, *, lite=False, english=False):
    screen = 'ClipDL Studio' if studio else '下見・範囲クリップ'
    page = PAGE.replace('__SCREEN__', screen).replace('__RANGE_LABEL__', 'トピック・区間編集' if studio else '切り出す区間')
    if not studio:
        page = page.replace('</style>', """
body{margin:8px auto}
header{flex-wrap:nowrap!important;gap:8px!important;margin-bottom:6px}
header h1{flex:1;min-width:0;margin:0;font-size:16px;line-height:1.35;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
header .header-tools{gap:6px;font-size:14px}
header button{padding:4px 8px}
#ranges li{display:flex;align-items:center;flex-wrap:wrap;gap:4px}
#ranges .range-title{width:24em;max-width:100%;flex:1 1 220px}
</style>""", 1)

    for key, markup in {
        '__FOLLOW_TL__': '<button id="followTL" class="editing">再生中のTLへ移動</button><button id="thumbnailReference" class="preview-only">サムネ参考</button>',
        '__VIEW_TABS__': '<nav class="views" aria-label="画面レイアウト"><button id="editView" aria-pressed="true">字幕編集・トピック作成</button>\n<button id="previewView" aria-pressed="false">プレビュー</button></nav>',
        '__TOPIC_INPUT__': '<label>区間タイトル <input id="topicName" data-live-title="true" maxlength="100" placeholder="選択区間・自動保存"></label><button id="allClip">クリップ全て</button>',
        '__INTRO_SETTINGS__': '<fieldset id="introSettings" class="editing"><legend>イントロ設定</legend>'
            '<label>イントロタイトル（4秒）<textarea id="introTitle" rows="2" placeholder="日本語・自動改行／手動改行も可・空欄で省略"></textarea></label>'
            '<label>イントロ解説<textarea id="introDescription" maxlength="80" rows="2" placeholder="タイトルの下に表示"></textarea></label>'
            '<p id="introFitStatus" role="status" style="font-size:12px;margin:3px 0"></p>'
            '<label>イントロTL番号<input id="introTL" placeholder="例 3, 8, 12"></label>'
            '<button id="translateIntro">イントロ・選択TLをまとめて英語化</button>'
            '<details id="introEnglish"><summary>英語の確認・編集</summary>'
            '<label>イントロタイトル（英語）<textarea id="introTitleEn" rows="2"></textarea></label>'
            '<label>イントロ解説（英語）<textarea id="introDescriptionEn" maxlength="160" rows="2"></textarea></label>'
            '</details></fieldset>',
        '__RENDER_INDICATOR__': '<div id="renderIndicator" hidden style="flex-shrink:0;padding:6px 10px;border:1px solid #596477;border-radius:6px"><span id="renderStatus" role="status"></span> <progress id="renderProgress" max="100" style="width:180px;max-width:40%;vertical-align:middle"></progress></div>',
        '__PREVIEW_BUTTON__': '<label><input id="includeOutro" type="checkbox" style="width:auto">アウトロを追加（6秒）</label><button id="instantPreview">イントロから再生</button><button id="previewCut">完成プレビュー</button><button id="cancelRender" disabled>書き出しをキャンセル</button>',
        '__EDITOR__': '<section class="panel editing">' + CONTROLS.replace('<div class="bulk-speakers">', codex_checks_ui.HTML+'<div class="bulk-speakers">', 1) + '</section>',
        '__PREVIEW_DIALOG__': '<dialog id="referenceDialog"><button id="closeReferences">閉じる</button><h2>サムネ参考</h2>'
            '<p>元動画の時刻を指定してPNGを保存します。</p><label>時刻（秒）<input id="referenceTime" type="number" min="0" step="0.01"></label>'
            '<button id="captureReference">この時刻を登録・保存</button><button id="openReferences">保存フォルダーを開く</button>'
            '<p id="referenceStatus" role="status"></p><p id="referencePath"></p><div id="referenceList"></div></dialog>'
            '<dialog id="previewDialog"><button id="closePreview">閉じる</button><video id="finishedVideo" controls></video></dialog>',
    }.items():
        page = page.replace(key, markup if studio else '')
    if not studio:
        page = page.replace('<section class="editing">', '<section class="editing"><label>トピックタイトル <input id="topicTitle" maxlength="100" placeholder="この区間構成全体のタイトル・自動保存" style="width:32em;max-width:100%"></label><button id="applySavedTitles">結合済み動画にタイトルを適用</button><input id="topicName" type="hidden" data-live-title="true" maxlength="100">', 1)
        page = page.replace('<div class="video-tools">', scouting.HTML+'<div class="video-tools">')
        scripts = 'const track=null;' + scouting.SCRIPT
        if lite:
            from clip_downloader import range_editor
            page = page.replace('<p id="status"', range_editor.HTML + '<p id="status"')
            scripts += range_editor.SCRIPT
        else:
            page = page.replace('class="workspace"', 'class="workspace" style="display:block;max-width:1050px;margin:auto"')
    else:
        release_markup = release_script = ''
        if not lite:
            from clip_downloader import release_ui
            release_markup, release_script = release_ui.HTML, release_ui.SCRIPT
            page = page.replace('<button id="export">', '<button id="releaseOpen">公開準備</button><button id="export">')
        page = page.replace('<p id="status"', studio_design.STYLE+release_markup+timeline.HTML+'<p id="status"')
        scripts = SCRIPT + codex_checks_ui.SCRIPT + release_script + studio_design.SCRIPT + timeline.SCRIPT
    if lite:
        page = page.replace('ClipDL Studio', 'ClipDL Studio Lite')
        page = page.replace('イントロから再生', '選択区間を再生').replace('選択TL・イントロを英語化', '選択TLを英語化')
        hidden = ['#introTab', '#introSettings', 'label:has(#includeOutro)', '#thumbnailReference',
                  'label:has(#markThumbnail)', 'label:has(#thumbnailOnly)']
        if not english:
            hidden.extend(['#translateEnglish', '#translateIntro', '#introEnglish',
                           'label:has(>textarea#en)', 'label:has(>textarea[id$="En"])', '#inline-en'])
            page = page.replace('<option value="both">日本語＋英語</option>', '').replace(
                '<option value="en">英語</option>', '')
        page = page.replace('</style>', ','.join(hidden)+'{display:none!important}</style>', 1)
    return page.replace('__CAPTION_SCRIPT__', scripts)


class PreviewServer:
    def __init__(self, draft_db=None, *, lite=False, english=False):
        self.lite = lite
        self.english = not lite or english
        self.draft_db = draft_db or (Path(os.environ.get('LOCALAPPDATA', Path.home()))
                                     / ('ClipDLStudioLite' if lite else 'ClipDownloader') / 'clip-drafts.db')
        self.sources = {}
        self.releases = {}
        self.release_lock = threading.Lock()
        self.results = {}
        self.jobs = {}
        self.cancellations = queue.SimpleQueue()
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
                try:
                    self.end_headers()
                    self.wfile.write(body)
                except ConnectionError:
                    # WebView2 may close immediately after posting its final playback position.
                    self.close_connection = True

            def source(self):
                if self.headers.get('Host') != f'127.0.0.1:{owner.server.server_port}':
                    return None, None
                parts = self.path.split('/')
                return owner.sources.get(parts[1]) if len(parts) >= 3 else None, '/'.join(parts[2:])

            def do_GET(self):
                record, action = self.source()
                if record is None or (owner.lite and action.startswith('release-')):
                    self.send_error(404)
                    return
                if owner.lite and not record['studio'] and re.fullmatch(r'candidate/[0-9]{1,12}', action):
                    from clip_downloader.thumbnail_references import candidate_frame
                    try:
                        frame = candidate_frame(record['path'], int(action.split('/')[1]))
                    except (OSError, subprocess.SubprocessError):
                        frame = None
                    if not frame:
                        self.send_error(404)
                        return
                    self.send_response(200)
                    self.send_header('Content-Type', 'image/jpeg')
                    self.send_header('Cache-Control', 'private, max-age=3600')
                    self.send_header('Content-Length', str(len(frame)))
                    try:
                        self.end_headers()
                        self.wfile.write(frame)
                    except ConnectionError:
                        self.close_connection = True
                    return
                if (record['studio'] or owner.lite) and re.fullmatch(r'waveform/[0-9]{1,6}', action):
                    try:
                        peaks = waveform(record['path'], int(action.split('/')[1]))
                    except (OSError, subprocess.SubprocessError):
                        peaks = []
                    self.reply(200, peaks)
                    return
                if action == 'release-status':
                    self.reply(200, owner.release(record).status())
                    return
                if action == 'speakers':
                    try:
                        self.reply(200, speaker_catalog(record['caption_path']))
                    except (OSError, ValueError, TypeError, KeyError, IndexError) as error:
                        self.reply(400, {'error': str(error)})
                    return
                if action.startswith('job-status/'):
                    key = action[11:]
                    if key not in record.get('job_ids', set()):
                        self.send_error(404)
                        return
                    job = owner.jobs.get(key)
                    error = owner.results.get(key, {}).get('error')
                    self.reply(200, {'state': job.state if job else ('error' if error else 'pending'),
                                     'progress': job.progress if job else (error or '受付中')})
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
                        if record['studio'] and record.get('initial_topics') and not draft.get('clipTopicsLoaded'):
                            if not draft.get('ranges'):
                                draft.update(record['initial_topics'])
                            draft['clipTopicsLoaded'] = True
                        if record['subtitles']:
                            draft['analysisRange'] = record['analysis_range']
                        if record['studio']:
                            from clip_downloader.codex_checks import review_checks
                            draft['codexReview'] = review_checks(record['caption_path'])
                            draft['speakerColors'] = COLORS
                            draft['characters'] = profile_aliases()
                            draft['outroAvailable'] = not owner.lite and music_path().is_file()
                            draft['japaneseOnly'] = not owner.english
                            draft['introAvailable'] = intro_music_path().is_file()
                            draft['presets'] = owner.caption_presets()
                        if record['studio'] or owner.lite:
                            draft['waveform'] = {'seconds': WINDOW_SECONDS, 'rate': PEAKS_PER_SECOND}
                        if record['initial_track'] is not None:
                            draft.setdefault('captions', record['initial_track'])
                    except (OSError, sqlite3.Error) as error:
                        self.send_error(500, explain=html.escape(str(error)))
                        return
                    if not owner.english and (draft.get('captions') or {}).get('mode') in ('both', 'en'):
                        draft['captions'] = dict(draft['captions'], mode='ja')
                    template = editor_page(record['studio'], lite=owner.lite, english=owner.english)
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
                if action.startswith('release-asset/'):
                    bundle = owner.release(record).status()['bundle']
                    name = action[14:].split('?', 1)[0]
                    media = bundle.get(name) if name in ('video', 'thumbnail') else bundle.get('cc', {}).get(name)
                    if not media:
                        self.send_error(404)
                        return
                elif action.startswith('render/'):
                    job = record['previews'].get(action[7:])
                    if job is None or job.state != 'done':
                        self.send_error(404)
                        return
                    media = job.terminal['result']['output']
                elif action == 'outro-card':
                    from clip_downloader.outro import card
                    media = Path(owner.preview_folder.name) / 'outro.png'
                    if not media.exists():
                        card(media)
                elif action == 'outro-music':
                    media = music_path()
                    if not media.exists():
                        self.send_error(404)
                        return
                elif action == 'intro-music':
                    media = intro_music_path()
                    if not media.is_file():
                        self.send_error(404)
                        return
                elif action.startswith('thumbnail/'):
                    try:
                        media = reference_path(record['path'], record['directory'], float(action[10:]))
                    except (ValueError, OSError):
                        self.send_error(404)
                        return
                    if not media.is_file():
                        self.send_error(404)
                        return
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
                        self.send_header('Content-Type', ('image/jpeg' if name == 'thumbnail' else 'video/mp4' if name == 'video' else 'text/plain; charset=utf-8') if action.startswith('release-asset/') else 'image/png' if action.startswith('thumbnail/') or action == 'outro-card' else 'audio/mpeg' if action == 'outro-music' else 'audio/ogg' if action == 'intro-music' else 'video/mp4')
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
                if (owner.lite and action.startswith('release-')) or (action == 'english' and not owner.english):
                    self.send_error(403)
                    return
                origin = self.headers.get('Origin')
                if record is None or action not in ('clip', 'draft', 'preview', 'preset', 'english', 'cancel', 'metadata-targets', 'metadata-apply', 'intro-layout', 'thumbnail', 'thumbnail-folder', 'release-editorial', 'release-connect', 'release-prepare', 'release-upload', 'release-cancel', 'release-folder') or origin not in (None, owner.origin):
                    self.send_error(403)
                    return
                try:
                    size = int(self.headers.get('Content-Length', '0'))
                    if not 0 < size <= 8 * 1024 * 1024 or self.headers.get('Content-Type') != 'application/json':
                        raise ValueError('不正なリクエストです。')
                    data = json.loads(self.rfile.read(size))
                    if action == 'preset':
                        if not record['studio']:
                            raise ValueError('字幕編集画面から操作してください。')
                        self.reply(200, owner.caption_presets(data))
                        return
                    if action in ('metadata-targets', 'metadata-apply'):
                        from clip_downloader.clip_metadata import apply_titles, matching_clips
                        if record['studio']:
                            raise ValueError('下見・範囲クリップから実行してください。')
                        if action == 'metadata-targets':
                            pairs = data.get('ranges')
                            if not isinstance(pairs, list) or not 1 <= len(pairs) <= 100:
                                raise ValueError('適用する区間を指定してください。')
                            targets = {}
                            entries = []
                            for path, item, output in matching_clips(record['path'], record['directory'], pairs):
                                token = secrets.token_urlsafe(18)
                                targets[token] = (path, pairs, path.read_bytes())
                                entries.append({'id': token, 'title': item.get('title', ''),
                                                'output': str(output)})
                            record['metadata_targets'] = targets
                            self.reply(200, {'targets': entries})
                        else:
                            target = record.get('metadata_targets', {}).get(data.get('id'))
                            if not target:
                                raise ValueError('適用先を選び直してください。')
                            path, pairs, expected = target
                            if pairs != data.get('ranges'):
                                raise ValueError('区間構成が変わっています。対象を選び直してください。')
                            output = apply_titles(path, record['path'], pairs,
                                                  data.get('topicTitle'), data.get('rangeTitles'), expected)
                            record['metadata_targets'] = {}
                            self.reply(200, {'output': output})
                        return
                    if action.startswith('release-'):
                        if not record['studio']:
                            raise ValueError('ClipDL Studioで公開準備を開いてください。')
                        manager = owner.release(record)
                        operation = action[8:]
                        if operation == 'editorial':
                            manager.save_editorial(data)
                        elif operation == 'cancel':
                            manager.cancel.set()
                        elif operation == 'folder':
                            if not manager.root.is_dir():
                                raise ValueError('素材を準備してから開いてください。')
                            os.startfile(str(manager.root))
                        else:
                            if operation == 'prepare' and any(job.state not in ('done', 'error', 'cancelled') for job in owner.jobs.values()):
                                raise ValueError('キューの書き出しが完了してから実行してください。')
                            manager.start(operation, data)
                        self.reply(200, {'accepted': True})
                        return
                    if action == 'thumbnail':
                        self.reply(200, capture_reference(record['path'], record['directory'], data.get('time')))
                        return
                    if action == 'thumbnail-folder':
                        folder = reference_folder(record['path'], record['directory'])
                        if not folder.is_dir():
                            raise ValueError('参考画像を保存してから開いてください。')
                        os.startfile(str(folder))
                        self.reply(200, {'opened': True})
                        return
                    if action == 'cancel':
                        key = data.get('id')
                        if key not in record.setdefault('job_ids', set()):
                            raise ValueError('停止する書き出しが見つかりません。')
                        owner.cancellations.put(key)
                        self.reply(200, {'requested': True})
                        return
                    if action == 'intro-layout':
                        from clip_downloader.captions import caption_track, intro_layout
                        self.reply(200, intro_layout(caption_track(data.get('captions')), float(data.get('width', 1280))))
                        return
                    if action == 'english':
                        from clip_downloader.english import translate_rows
                        self.reply(200, {'english': translate_rows(data.get('rows'))})
                        return
                    if action == 'draft':
                        revision = owner.save_draft(record['draft_key'], data)
                        if revision is None:
                            self.reply(409, {'error': '別の画面で更新されています。動画を開き直してください。'})
                        else:
                            self.reply(200, {'revision': revision})
                        return
                    if not owner.lite and owner.release(record).status()['busy']:
                        raise ValueError('公開準備の完了または停止を待ってください。')
                    pairs = data.get('ranges', [[data.get('start'), data.get('end')]])
                    if not isinstance(pairs, list) or not 1 <= len(pairs) <= 100:
                        raise ValueError('区間は1〜100件で指定してください。')
                    if any(not isinstance(pair, list) or len(pair) != 2 for pair in pairs):
                        raise ValueError('各区間の開始・終了を指定してください。')
                    ranges = tuple((float(a), float(b)) for a, b in pairs)
                    directory = owner.preview_folder.name if action == 'preview' else record['directory']
                    topic_title = data.get('topicTitle', '')
                    if not isinstance(topic_title, str) or len(topic_title) > 4000:
                        raise ValueError('トピックタイトルは4000文字以内で入力してください。')
                    after = data.get('afterExport', 'none')
                    split = data.get('split', False)
                    if not isinstance(split, bool) or ((split or after != 'none') and
                            (not owner.lite or record['studio'] or action != 'clip')):
                        raise ValueError('Lite版の範囲クリップで指定してください。')
                    request = LocalClipRequest(record['path'], directory, *ranges[0],
                                               topic_title.strip() or record['title'], record['source_url'], ranges, data.get('captions'),
                                               tuple(data.get('rangeTitles', ())), after_export=after)
                    request.validate()
                    requests = [request]
                    if split:
                        names = request.range_titles or ('',) * len(ranges)
                        requests = [replace(request, start=a, end=b, ranges=((a, b),),
                                            title=name.strip() or f'{request.title} {i:02}',
                                            range_titles=(name,))
                                    for i, ((a, b), name) in enumerate(zip(ranges, names, strict=True), 1)]
                except (ValueError, TypeError, KeyError, AttributeError, OSError, sqlite3.Error) as error:
                    self.reply(400, {'error': str(error)})
                    return
                ids = []
                for item in requests:
                    key = secrets.token_urlsafe(18)
                    ids.append(key)
                    record.setdefault('job_ids', set()).add(key)
                    owner.results[key] = {'done': False}
                    owner.pending.put((key, item, record if action == 'preview' else None))
                self.reply(202, {'id': ids[0], 'ids': ids} if split else {'id': ids[0]})

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.origin = f'http://127.0.0.1:{self.server.server_port}'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def release(self, record):
        from clip_downloader.release import ReleaseManager
        with self.release_lock:
            key = record['draft_key']
            if key not in self.releases:
                self.releases[key] = ReleaseManager(record)
            return self.releases[key]

    def caption_presets(self, change=None):
        self.draft_db.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.draft_db)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS caption_presets (name TEXT PRIMARY KEY, style TEXT NOT NULL)')
            if change is not None:
                name = change['name'].strip()
                if not 1 <= len(name) <= 40:
                    raise ValueError('プリセット名は1〜40文字で指定してください。')
                if change.get('delete') is True:
                    db.execute('DELETE FROM caption_presets WHERE name=?', (name,))
                else:
                    style = {k: change['style'][k] for k in ('size', 'position', 'showIcons', 'panelColor')}
                    caption_track(dict(style, rows=[], mode='off'))
                    db.execute('INSERT OR REPLACE INTO caption_presets VALUES (?,?)', (name, json.dumps(style)))
            return [{'name': name, 'style': json.loads(style)}
                    for name, style in db.execute('SELECT name,style FROM caption_presets ORDER BY name')]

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
        if 'studioLayout' in data:
            layout = data['studioLayout']
            bounds = {'top': 25, 'list': 30, 'video': 28}
            if not isinstance(layout, dict) or any(
                    key not in bounds or type(value) is not int or not bounds[key] <= value <= 68
                    for key, value in layout.items()):
                raise ValueError('編集パネルのサイズが不正です。')
            fields['studioLayout'] = layout
        if 'clipTopicsLoaded' in data:
            if not isinstance(data['clipTopicsLoaded'], bool):
                raise ValueError('区間の読込状態が不正です。')
            fields['clipTopicsLoaded'] = data['clipTopicsLoaded']
        if 'codexReviewed' in data:
            reviewed = data['codexReviewed']
            if (not isinstance(reviewed, dict) or len(reviewed) > 10000
                    or any(not isinstance(k, str) or len(k) > 200
                           or not isinstance(v, str) or len(v) > 5000 for k, v in reviewed.items())):
                raise ValueError('確認済みの記録が不正です。')
            fields['codexReviewed'] = reviewed
        if 'topicTitle' in data:
            if not isinstance(data['topicTitle'], str) or len(data['topicTitle']) > 4000:
                raise ValueError('トピックタイトルは4000文字以内で入力してください。')
            fields['topicTitle'] = data['topicTitle']
        if 'topicTitles' in data:
            titles, name = data['topicTitles'], data.get('topicInput', '')
            if (not isinstance(titles, list) or len(titles) != len(ranges)
                    or any(not isinstance(t, str) or len(t) > 100 for t in [*titles, name])):
                raise ValueError('トピック名を確認してください。')
            fields.update(topicTitles=titles, topicInput=name)
        if 'included' in data:
            flags = data['included']
            if not isinstance(flags, list) or len(flags) != len(ranges) or not all(isinstance(x, bool) for x in flags):
                raise ValueError('出力する区間を確認してください。')
            fields['included'] = flags
        if 'reviewPosition' in data or 'reviewRate' in data:
            position, rate = data.get('reviewPosition'), data.get('reviewRate')
            if (type(position) not in (int, float) or not math.isfinite(position) or not 0 <= position <= 1e9
                    or type(rate) not in (int, float) or rate not in (0.5, 0.75, 1, 1.25, 1.5, 1.75, 2)):
                raise ValueError('下見の再生位置・速度が不正です。')
            fields.update(reviewPosition=position, reviewRate=rate)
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
        from clip_downloader.clip_topics import exported_topics
        initial_topics = exported_topics(path) if studio or subtitles else None
        if (studio or subtitles) and not initial_topics:
            range_key = json.dumps([*json.loads(legacy_key), 'range'])
            prior = self.load_draft(range_key)
            if prior.get('ranges'):
                initial_topics = {k: prior[k] for k in
                    ('ranges', 'topicTitles', 'topicTitle', 'topicInput', 'selected', 'start', 'end') if k in prior}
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
                    initial_track = {'mode': 'both' if self.english else 'ja', 'position': 'bottom', 'size': 44,
                                     'rows': import_rows(caption_path)}
        self.sources[key] = {'draft_key': draft_key, 'path': str(path), 'previews': {}, 'directory': directory,
                             'studio': bool(studio or subtitles), 'legacy_key': legacy_key,
                             'subtitles': subtitles, 'initial_track': initial_track, 'caption_path': caption_path,
                             'initial_topics': initial_topics,
                             'analysis_range': record.get('range'),
                             'title': str((initial_topics or {}).get('topicTitle') or record.get('title') or path.stem),
                             'source_url': record.get('source_url', '')}
        return f'{self.origin}/{key}/'

    def poll(self, submit, cancel=None):
        while True:
            try:
                key, request, *preview = self.pending.get_nowait()
            except queue.Empty:
                break
            try:
                job = submit(request)
                self.jobs[key] = job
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

        while True:
            try:
                key = self.cancellations.get_nowait()
            except queue.Empty:
                break
            job = self.jobs.get(key)
            if job is not None and cancel is not None:
                cancel(job)

    def close(self):
        for manager in self.releases.values():
            manager.cancel.set()
        self.server.shutdown()
        self.server.server_close()
        self.preview_folder.cleanup()
