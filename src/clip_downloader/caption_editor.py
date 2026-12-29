"""WebView controls for editing source-timed bilingual captions."""
from clip_downloader.caption_input import SCRIPT as INPUT_SCRIPT
from clip_downloader.section_titles_ui import SCRIPT as SECTION_SCRIPT
from clip_downloader.speaker_shortcuts import SCRIPT as SHORTCUT_SCRIPT
from clip_downloader.speaker_undo import SCRIPT as UNDO_SCRIPT
from clip_downloader.tl_navigation import SCRIPT as NAVIGATION_SCRIPT

CONTROLS = '''
<div id="captions">
<div class="control-row"><label>表示 <select id="language"><option value="off">字幕なし</option>
<option value="both">日本語＋英語</option><option value="ja">日本語</option><option value="en">英語</option></select></label>
<label>位置 <select id="placement"><option value="bottom">下</option><option value="top">上</option></select></label>
<label>文字サイズ <select id="captionSize"><option value="26">小</option><option value="34">標準</option><option value="44">大</option></select></label><label><input id="showIcons" type="checkbox">アイコンを表示</label><label title="オフにすると再生中のTLを編集対象として選択します"><input id="playbackPreviewOnly" type="checkbox">再生中TLは仮選択のみ</label><div class="cue-navigation"><button type="button" id="previousCue">前の字幕</button><button type="button" id="nextCue">次の字幕</button><button type="button" id="commentaryAtPlayhead">解説を追加</button></div></div>
<div id="presetTools" style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
 <label>動画上でドラッグ <select id="dragScope"><option value="row">字幕ごと</option><option value="speaker">話者ごと</option></select></label>
 <button type="button" id="resetAnchor" title="選択中の字幕または話者のドラッグ位置を解除">選択位置を戻す</button>
 <label>字幕背景 <input id="panelColor" type="color" style="width:48px"></label>
 <input id="presetName" maxlength="40" placeholder="プリセット名" aria-label="プリセット名" style="width:10em">
 <button id="savePreset">デザインを保存</button>
 <select id="presetList" aria-label="保存したデザイン" style="max-width:14em"></select>
 <button id="applyPreset">適用</button><button id="deletePreset">削除</button>
 <small id="presetStatus" role="status">位置・サイズ・アイコン表示・背景色を保存します。</small>
</div>
<div class="cue-panes"><section class="cue-pane"><div class="bulk-speakers">
<label><input id="hideHiddenTL" type="checkbox">非表示TLを一覧から隠す</label>
<label><input id="unassignedOnly" type="checkbox">話者未選択のみ</label>
<label><input id="thumbnailOnly" type="checkbox">サムネ参照シーンのみ</label>
<label><input id="highlightOnly" type="checkbox">注目シーンのみ</label>
<label><input id="checkAll" type="checkbox">全選択</label>
<input id="bulkName" list="speakerNames" maxlength="80" placeholder="話者名" aria-label="一括設定する話者">
<select id="bulkUsed" aria-label="一括設定の使用中の話者"></select>
<button id="translateEnglish">選択TL・イントロを英語化</button><button id="applySpeaker" disabled>選択した字幕に適用</button></div><div id="speakerShortcutHint" style="font-size:12px;max-height:3em;overflow:auto;overflow-wrap:anywhere" aria-label="話者の数字キー対応"></div><div id="cueList" role="group" aria-label="字幕一覧" tabindex="0"></div>
<div id="cueMenu" popover aria-label="字幕の操作">
<details id="cueSpeakerMenu"><summary>この動画の話者</summary><div id="cueSpeakerChoices" role="group" aria-label="この動画の話者"></div></details>
<div id="sceneChecks">
<label><input id="markThumbnail" type="checkbox">サムネ参照シーン</label>
<label><input id="markHighlight" type="checkbox">注目シーン</label>
</div><button id="newCue">字幕を追加</button><button id="newCommentary">解説を追加</button><button id="removeCue">この字幕を削除</button></div>
</section><div id="fieldHome"><fieldset id="cueFields"><legend id="cueLegend">選択中の字幕</legend>
<label>話者 <input id="speaker" maxlength="80" list="speakerNames" placeholder="未割当"></label><datalist id="speakerNames"></datalist>
<label>この動画の話者<select id="usedSpeaker"></select></label>
<label>この話者の字幕位置<select id="speakerPosition"><option value="">共通設定</option><option value="top">上</option><option value="bottom">下</option></select></label>
<label>アイコン画像 <input id="iconFile" type="file" accept="image/png,image/jpeg,image/webp"></label>
<div class="cue-time"><div class="cue-time-heading"><label for="cueStart">開始（秒）</label><button type="button" id="setCueStartNow">現在位置を設定</button></div><input type="number" step="0.1" min="0" id="cueStart"></div>
<div class="cue-time"><div class="cue-time-heading"><label for="cueEnd">終了（秒）</label><button type="button" id="setCueEndNow">現在位置を設定</button></div><input type="number" step="0.1" min="0" id="cueEnd"></div>
<div class="cue-audition"><button id="playCueStart">字幕の開始から再生</button>
<button id="playCueEnd">終了2秒前から再生</button></div>
<label>日本語<textarea id="ja" maxlength="4000"></textarea></label>
<label>英語<textarea id="en" maxlength="4000"></textarea></label></fieldset></div>
</div></div>
<style>#previewSidebar{display:none}
body.preview-mode .workspace{display:grid;grid-template-columns:minmax(0,1.7fr) minmax(300px,1fr);align-items:start;gap:14px}
body.preview-mode #previewSidebar{display:block;min-width:0;max-height:82vh;overflow:auto}
body.preview-mode .workspace>.panel:first-child{min-width:0;margin:0}
body.preview-mode #monitor:not(:fullscreen){aspect-ratio:var(--media-ratio,1.777778);width:100%}
body.preview-mode #monitor:not(:fullscreen) video{width:100%;height:100%;object-fit:contain;max-height:none}
body.preview-mode .transport,body.preview-mode .video-tools .toolbar{flex-wrap:wrap}
#previewSidebar fieldset{margin:0 0 12px;min-width:0;padding:10px;border:1px solid #596477;border-radius:6px}
#previewSidebar label{display:grid;gap:3px;margin:6px 0;min-width:0}
#previewSidebar input,#previewSidebar textarea{width:100%;box-sizing:border-box;font:inherit}
#previewSidebar textarea{min-height:4em;resize:vertical}
#previewSidebar .preview-times{display:grid;grid-template-columns:1fr 1fr;gap:8px}
#previewSidebar button{padding:4px 8px;font:inherit}
#previewSidebar .preview-note{font-size:13px;color:#b9c3d1}
@media(max-width:800px){body.preview-mode .workspace{grid-template-columns:minmax(0,1fr)}body.preview-mode #previewSidebar{max-height:none}}
.preview-only{display:none}body.preview-mode .preview-only{display:inline-block}
#referenceDialog{width:min(850px,85vw);max-height:85vh;overflow:auto;background:#ffffff;color:#252525;border:1px solid #596477;border-radius:8px}
#referenceList{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px}
#referenceList img{display:block;width:100%;max-height:150px;object-fit:contain}#referencePath{overflow-wrap:anywhere}
#introSettings{min-width:0;margin:8px 0;padding:8px 10px;border:1px solid #596477;border-radius:6px;box-sizing:border-box}
#introSettings label{display:flex;flex-direction:column;gap:4px;margin:6px 0;min-width:0}
#introSettings input,#introSettings textarea{display:block;width:100%;max-width:100%;box-sizing:border-box;font:inherit}
#introSettings textarea{resize:vertical;padding:6px;line-height:1.4}
#introSettings #introTitle{padding:5px 8px}
#introDescription,#introDescriptionEn{height:4em;min-height:4em}
#introSettings button{margin:4px 0}
.intro-card{position:absolute;inset:0;z-index:5;display:grid;place-items:center;padding:5% 8%;background:rgba(238,248,253,.62);backdrop-filter:blur(2px);text-align:center;color:#102b4f}
.intro-card[hidden]{display:none}.intro-card{padding:0;overflow:hidden;box-sizing:border-box}
.intro-content{position:absolute;left:6%;top:10%;width:88%;height:80%;box-sizing:border-box;border:2px solid #ffbd59;border-radius:28px;background:white;color:#102b4f;overflow:hidden;box-shadow:0 18px 55px #102b4f29}
.intro-content>div{position:absolute;left:6.818%;width:86.364%;margin:0;white-space:pre;text-align:center;font-family:Meiryo,sans-serif;font-weight:bold}
.intro-count{font-size:12px;color:#b9c3d1}.intro-count[data-over=true]{color:#ff8585}

#cueMenu{position:fixed;inset:auto;margin:0;padding:4px;border:1px solid #596477;border-radius:6px;background:#ffffff}
#sceneChecks{border-block:1px solid #e5e7eb;margin:4px 0;padding:4px 0}
#sceneChecks label{display:flex;align-items:center;gap:6px;cursor:pointer;padding:6px;border-radius:6px}
#sceneChecks label:hover{background:#edf6f3}
#cueMenu button{display:block;width:100%;text-align:left}
#cueSpeakerMenu summary{cursor:pointer;padding:5px 8px;list-style:none;border-radius:6px}
#cueSpeakerMenu summary::after{content:" ▸"}#cueSpeakerMenu[open] summary::after{content:" ▾"}
#cueSpeakerMenu summary[aria-disabled=true]{color:#888;cursor:default}
#cueSpeakerChoices{max-height:35vh;overflow:auto;padding-left:10px;max-width:min(340px,70vw)}
#cueSpeakerChoices button{white-space:normal;overflow-wrap:anywhere}
#cueSpeakerChoices button[aria-pressed=true]{background:#e6f1ff}
#cueList:empty::before{content:"右クリックで字幕を追加";display:block;padding:12px;color:#b9c3d1}
#cueList{max-height:36vh;overflow:auto;box-sizing:border-box}
#cueList .cue-row{display:block;width:100%;text-align:left;white-space:normal;overflow-wrap:anywhere;box-sizing:border-box}
.bulk-speakers{max-height:12dvh;overflow:auto;flex-shrink:0;display:flex;align-items:center;flex-wrap:wrap;gap:4px;margin-bottom:4px;font-size:14px}
.bulk-speakers button,.bulk-speakers input{padding:2px 5px}.bulk-speakers select{max-width:100%}
#captions input[type=checkbox]{width:auto}.cue-line{display:grid;grid-template-columns:auto minmax(0,1fr) auto;align-items:center;gap:4px}.cue-hide{display:flex;align-items:center;white-space:nowrap;font-size:13px}.cue-hidden{border-style:dashed!important;color:#777!important}
#inlineCue{grid-column:2}
.cue-insert{display:flex;align-items:center;gap:5px;height:20px;margin-left:22px}
.cue-insert::before,.cue-insert::after{content:"";height:1px;background:#596477;flex:1}
#captions .cue-insert button{font-size:11px;line-height:16px;padding:0 6px;min-height:18px;border-radius:9px}
.cue-row.playback-current{outline:2px dashed #5188bd;outline-offset:-3px;background:#edf5fd}.cue-row[aria-pressed=true]{background:#dcece5;color:#252525}
#monitor video[hidden]{display:none!important}
#monitor{position:relative;background:black}#monitor:fullscreen{display:grid;align-items:center}
#monitor:fullscreen video{max-height:100vh;height:100%}.caption-panel{position:absolute;pointer-events:auto;background:rgba(6,10,17,.6)}
.caption-panel{touch-action:none;user-select:none;cursor:grab}
.caption-panel:hover,.caption-panel.moving{outline:2px dashed #57e5cd}
.caption-panel.moving{cursor:grabbing}
.speaker-icon{border-radius:50%;position:absolute;pointer-events:none;object-fit:contain}
#iconFile{width:auto;max-width:100%}#captions{margin:1em 0}#captions select,#captions textarea{font:inherit}
#captions summary{cursor:pointer}#captions textarea{display:block;width:98%;min-height:3em}
#video::cue{font: bold var(--cue-size, 22px) Meiryo,sans-serif;color:transparent;background:transparent;
text-shadow:none}
#previewDialog{width:min(90vw,1100px);background:#ffffff}#finishedVideo{max-height:78vh}/* Keep both editing panes in view; each scrolls independently of the video. */
body:not(.preview-mode){position:fixed;inset:0;box-sizing:border-box;margin:0 auto;padding:8px 12px;
 display:flex;flex-direction:column;gap:6px}
body:not(.preview-mode) header{flex-wrap:nowrap!important}
body:not(.preview-mode) header h1{min-width:0;white-space:nowrap;text-overflow:ellipsis;overflow:hidden;margin:0}
body:not(.preview-mode) header label{white-space:nowrap}
body:not(.preview-mode) .views{margin:0}
body:not(.preview-mode) #draft:empty,body:not(.preview-mode) #status:empty,
body:not(.preview-mode) #status+p{display:none}
body:not(.preview-mode) #status{min-height:0;margin:0}
body:not(.preview-mode) .workspace{flex:1;min-height:0;grid-template-columns:minmax(0,1fr);
 grid-template-rows:minmax(0,2.2fr) minmax(0,3fr);align-items:stretch;gap:8px}
body:not(.preview-mode) .workspace>.panel:first-child{display:grid;min-height:0;padding:8px;
 container-type:size;grid-template-columns:auto minmax(0,1fr);grid-template-rows:minmax(0,1fr) auto;gap:4px 10px}
body:not(.preview-mode) .video-stage{container-type:size;display:grid;grid-area:1/1;
 width:min(60cqw,max(320px,calc((100cqh - 28px) * var(--media-ratio,1.777778))))}
body:not(.preview-mode) .panel>.transport{grid-area:2/1;width:0;min-width:100%;gap:3px 6px;font-size:14px}
body:not(.preview-mode) .transport button{font:inherit;padding:1px 6px;min-height:24px}
body:not(.preview-mode) .transport #toggle{min-width:0}
@container(max-width:700px){body:not(.preview-mode) .panel>.transport{font-size:12px;gap:2px 4px}}
body:not(.preview-mode) .panel>.video-tools{grid-area:1/2/3/3}
body:not(.preview-mode) #monitor:not(:fullscreen){align-self:end;justify-self:end;min-width:0;
 width:min(100cqw,calc(100cqh * var(--media-ratio,1.777778)));aspect-ratio:var(--media-ratio,1.777778)}
body:not(.preview-mode) #monitor video{width:100%;height:100%;min-height:0;max-height:none;object-fit:contain}
.video-tools{min-width:0}
body:not(.preview-mode) .video-tools{overflow:auto;min-height:0;font-size:14px;line-height:1.35}
body:not(.preview-mode) .video-tools :is(.control-row,.time-fields,.transport,.toolbar,.time-field){gap:4px 6px}
body:not(.preview-mode) .video-tools .control-row{margin-top:0;align-items:flex-start;flex-direction:column}
body:not(.preview-mode) .video-tools :is(.toolbar,h2,p,ol){margin-block:2px}
body:not(.preview-mode) .video-tools h2{font-size:1.05em}
body:not(.preview-mode) .video-tools :is(button,input){font:inherit;padding:1px 6px;min-height:24px}
body:not(.preview-mode) .video-tools .time-field input{width:6.7em}
body:not(.preview-mode) .video-tools #ranges:empty{display:none}
body:not(.preview-mode) .video-tools #ranges li{margin-bottom:3px!important}
body:not(.preview-mode) .video-tools section.editing{display:flex;align-items:center;flex-wrap:wrap;gap:3px 6px;margin-top:4px}
body:not(.preview-mode) .video-tools section.editing .toolbar{display:contents}
body:not(.preview-mode) .video-tools #topicName{width:8em}
body:not(.preview-mode) .video-tools #ranges{flex-basis:100%;margin-block:1px}
body:not(.preview-mode) .video-tools #summary{line-height:1.2}
.video-tools .time-field{flex-wrap:wrap}
.workspace>.editing:has(#captions){box-sizing:border-box;min-height:0;padding:8px 12px}
#captions{height:100%;margin:0;display:grid;grid-template-rows:auto minmax(0,1fr);gap:6px}
#captions>.control-row{justify-content:flex-start;margin:0;max-height:11dvh;overflow:auto}
.cue-panes{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:12px;min-height:0}
.cue-pane{display:flex;flex-direction:column;min-height:0}
.cue-navigation{margin-inline-start:auto;display:flex;gap:6px;flex-wrap:wrap}.cue-navigation button{white-space:nowrap}
#cueList{max-height:none;flex:1;min-height:0;overflow:auto}
#fieldHome{min-width:0;height:100%;overflow:auto}#cueFields{margin:0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px 12px}
.cue-time{display:grid;gap:2px;min-width:0}.cue-time-heading{display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap}.cue-time-heading button{padding:3px 6px;font-size:13px}
.cue-audition{grid-column:1/-1;display:flex;flex-wrap:wrap;gap:6px}
.cue-audition button{padding:3px 8px}
#cueFields label{display:grid;gap:2px;min-width:0;align-content:start}
#cueFields label:has(textarea){grid-column:1/-1}
#cueFields input,#cueFields textarea{box-sizing:border-box;width:100%;min-width:0}
#fieldHome{container-type:inline-size}
@container(max-width:270px){#cueFields{grid-template-columns:minmax(0,1fr)}}
#captions #inlineCue textarea{width:100%}
#monitor.outro-playing{background:black}#monitor.outro-playing>video,#monitor.outro-playing>.caption-panel,#monitor.outro-playing>.speaker-icon,#monitor.outro-playing>#sectionHeading{visibility:hidden}.caption-body{position:relative}.caption-body::after{content:attr(data-text);position:absolute;inset:0;color:white;-webkit-text-stroke:var(--body-stroke) white;text-shadow:none;paint-order:stroke fill;pointer-events:none}
</style>
'''

SCRIPT = r'''
if(!initial.introAvailable){
 const hint=document.createElement('p');
 hint.textContent='イントロを使うには「設定」でイントロBGMを登録し、編集画面を開き直してください。';
 el('introSettings').prepend(hint);
}
const introMusic=new Audio('intro-music');introMusic.preload='metadata';introMusic.volume=.20;introMusic.loop=true;
const titleOverlay=document.createElement('div');titleOverlay.hidden=true;titleOverlay.className='intro-card';
const titleContent=document.createElement('div');titleContent.className='intro-content';
const titleHeading=document.createElement('div'),titleDescription=document.createElement('div');

titleContent.append(titleHeading,titleDescription);titleOverlay.append(titleContent);el('monitor').append(titleOverlay);
let sequence=null,sequenceIndex=0,sequenceFrame=0,restoreMuted=false,sequenceGeneration=0,sequenceSeeking=false;
let sequenceAbort=null,preparedPart=null,sequenceTransition=false;
function resetSequence(){
 stopOutro();
 sequenceTransition=false;sequenceGeneration++;sequenceAbort?.abort();sequenceAbort=null;preparedPart=null;
 sequenceSeeking=false;cancelAnimationFrame(sequenceFrame);sequence=null;v.pause();v.muted=restoreMuted;
 standbyVideo?.pause();introMusic.pause();titleOverlay.hidden=true;showSpeaker();
}
function mediaReady(player,condition,signal){
 return new Promise((resolve,reject)=>{
  const events=['loadedmetadata','loadeddata','canplay','seeked','error'];
  const timer=setTimeout(()=>finish(Error('映像の準備がタイムアウトしました。')),10000);
  function finish(error){clearTimeout(timer);events.forEach(type=>player.removeEventListener(type,check));signal.removeEventListener('abort',abort);error?reject(error):resolve()}
  function abort(){finish(new DOMException('Cancelled','AbortError'))}
  function check(){if(player.error)finish(Error('映像を読み込めません。'));else if(condition())finish()}
  events.forEach(type=>player.addEventListener(type,check));signal.addEventListener('abort',abort);
  if(signal.aborted)abort();else check();
 });
}
function ensureStandby(){
 if(standbyVideo)return standbyVideo;
 standbyVideo=document.createElement('video');standbyVideo.id='bufferVideo';standbyVideo.hidden=true;
 standbyVideo.controls=true;standbyVideo.preload='auto';standbyVideo.muted=true;
 videoListeners.forEach(([type,callback])=>bindVideo(standbyVideo,type,callback));
 el('monitor').prepend(standbyVideo);standbyVideo.src=v.currentSrc||v.src;
 return standbyVideo;
}
function preparePart(index){
 const part=sequence?.[index];preparedPart=null;
 if(!part || Math.abs(part.start-sequence[index-1].end)<=.08)return;
 const player=ensureStandby(),signal=sequenceAbort.signal;
 player.pause();player.muted=true;
 const pending={index,player};preparedPart=pending;
 pending.promise=(async()=>{
  await mediaReady(player,()=>player.readyState>=1,signal);
  player.currentTime=part.start;
  await mediaReady(player,()=>!player.seeking&&player.readyState>=2,signal);
 })().then(()=>{pending.ready=true;return null},error=>error);
}
async function nextSequence(){
 if(!sequence)return;
 const part=sequence[sequenceIndex];
 if(!part){const ending=track.outro;resetSequence();if(ending){try{await playOutro()}catch(error){stopOutro();status.textContent='アウトロを再生できません。'+error.message}}return}
 sequenceTransition=true;
 const generation=sequenceGeneration,signal=sequenceAbort.signal;
 const current=()=>generation===sequenceGeneration&&sequence;
 stopAt=null;
 const pending=preparedPart?.index===sequenceIndex?preparedPart:null;
 if(pending){
  if(!pending.ready){sequenceSeeking=true;v.pause()}
  const error=await pending.promise;if(!current())return;if(error)throw error;
  const old=v,next=pending.player;
  v=next;standbyVideo=old;
  old.pause();old.muted=true;old.hidden=true;old.id='bufferVideo';
  next.id='video';next.hidden=false;
  next.volume=old.volume;next.playbackRate=old.playbackRate;
 }else if(Math.abs(v.currentTime-part.start)>.08||v.ended){
  sequenceSeeking=true;showSpeaker();v.currentTime=part.start;
  await mediaReady(v,()=>!v.seeking&&v.readyState>=2,signal);
  if(!current())return;
 }
 sequenceSeeking=false;v.muted=part.title?true:restoreMuted;
 titleOverlay.hidden=!part.title;titleHeading.textContent=part.title||'';
 titleDescription.textContent=part.description||'';titleDescription.hidden=!part.description;
 if(part.layout){titleHeading.textContent=part.layout.title;titleDescription.textContent=part.layout.description;fitTitle(part.layout)}
 fitMonitor();showSpeaker();refreshPreviewSidebar();
 if(!part.opening)introMusic.pause();
 else if(introMusic.paused)await introMusic.play();
 if(!current())return;
 if(v.paused)await v.play();
 if(!current())return;
 sequenceTransition=false;preparePart(sequenceIndex+1);
 function watch(){
  if(!current())return;
  updateIntroVolume();
  if(!v.seeking&&(v.ended||v.currentTime>=part.end)){
   sequenceIndex++;nextSequence().catch(error=>{if(current()){resetSequence();status.textContent=error.message}});return;
  }
  sequenceFrame=requestAnimationFrame(watch);
 }
 watch();
}
function updateIntroVolume(){
 const part=sequence?.[sequenceIndex];
 if(!part?.opening)return;
 const remaining=Math.max(0,part.end-v.currentTime)+sequence.slice(sequenceIndex+1).filter(p=>p.opening).reduce((sum,p)=>sum+p.end-p.start,0);
 const total=sequence.filter(p=>p.opening).reduce((sum,p)=>sum+p.end-p.start,0);
 introMusic.volume=.2*Math.min(1,remaining/Math.min(1,total));
}
function fitTitle(layout=sequence?.[sequenceIndex]?.layout){
 if(!layout)return;const factor=el('monitor').clientHeight/720;
 titleContent.style.borderRadius=28*factor+'px';titleContent.style.borderWidth=2*factor+'px';
 for(const [node,size,y,spacing] of [[titleHeading,layout.size,layout.titleY,1.25],[titleDescription,layout.bodySize,layout.bodyY,1.3]]){
  Object.assign(node.style,{fontSize:size*factor+'px',lineHeight:size*factor*spacing+'px',top:(y-72)*factor+'px'});
 }
}
new ResizeObserver(()=>fitTitle()).observe(el('monitor'));
function introText(key){
 const ja=track.intro[key]||'',en=track.intro[key+'_en']||'';
 return track.mode==='en'?(en||ja):track.mode==='both'?[en,ja].filter(Boolean).join('\n'):ja;
}
el('instantPreview').onclick=async()=>{
 const wasMuted=sequence?restoreMuted:v.muted;
 resetSequence();restoreMuted=wasMuted;sequenceAbort=new AbortController();
 const generation=sequenceGeneration;
 try{
  const intervals=ranges.length?ranges.map(pair=>[...pair]):[bounds()];
  const byId=new Map(track.rows.map(row=>[row.id,row]));
  const opening=track.intro.ids.map(id=>{const row=byId.get(id);if(!row)throw Error('指定TLが見つかりません。');
   return {start:row.start,end:row.end,rowId:id,opening:true}});
  if(introText('title').trim()){
   const response=await fetch('intro-layout',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({captions:track,width:720*v.videoWidth/v.videoHeight})});
   const layout=await response.json();if(!response.ok)throw Error(layout.error);
   if(generation!==sequenceGeneration)return;
   const begin=Math.max(0,intervals[0][0]-4);
   opening.push({start:begin,end:Math.min(v.duration,begin+4),title:introText('title'),description:introText('description'),layout,opening:true});
  }
  sequence=[...opening,...intervals.map(([start,end],rangeIndex)=>({start,end,rangeIndex}))];sequenceIndex=0;
  introMusic.volume=.2;introMusic.currentTime=0;await nextSequence();
 }catch(error){if(generation===sequenceGeneration){resetSequence();status.textContent='再生できませんでした。'+error.message}}
};
onVideo('pause',()=>{if(v.paused&&!sequenceTransition&&!sequenceSeeking&&!v.ended)introMusic.pause()});
onVideo('play',()=>{const generation=sequenceGeneration;if(!v.paused&&!sequenceTransition&&!sequenceSeeking&&sequence?.[sequenceIndex]?.opening&&introMusic.paused)introMusic.play().catch(error=>{if(generation===sequenceGeneration){resetSequence();status.textContent=error.message}})});
window.addEventListener('pagehide',()=>{sequenceAbort?.abort();standbyVideo?.pause();introMusic.pause();cancelAnimationFrame(sequenceFrame)});
let renderId=null;
async function monitorRender(id){
 renderId=id;el('cancelRender').disabled=false;
 const indicator=el('renderIndicator'),bar=el('renderProgress'),label=el('renderStatus');
 indicator.hidden=false;bar.removeAttribute('value');label.textContent='書き出し：受付中…';
 try{
  while(renderId===id){
   await new Promise(resolve=>setTimeout(resolve,500));
   const response=await fetch('job-status/'+id);if(!response.ok)throw Error('アプリとの接続を確認してください。');
   const result=await response.json();
   label.textContent='書き出し：'+(result.progress||'受付中…');
   el('previewProgress').textContent=label.textContent;
   const percent=String(result.progress||'').match(/(\d+(?:\.\d+)?)%/);
   if(result.state==='done'){bar.value=100}else if(percent){bar.value=Math.min(100,Number(percent[1]))}else{bar.removeAttribute('value')}
   if(['error','cancelled'].includes(result.state))bar.value=0;
   if(['done','error','cancelled','skipped'].includes(result.state)){
    el('previewProgress').textContent=result.progress;break;
   }
  }
 }catch(error){bar.value=0;label.textContent='書き出しの状態を確認できません。'+error.message;el('previewProgress').textContent=label.textContent}
 finally{if(renderId===id){renderId=null;el('cancelRender').disabled=true}}
}
el('cancelRender').onclick=async()=>{
 if(!renderId)return;
 try{
  const response=await fetch('cancel',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:renderId})});
  const result=await response.json();if(!response.ok)throw Error(result.error);
  el('previewProgress').textContent='書き出しを停止中…';
 }catch(error){el('previewProgress').textContent=error.message}
};

function setView(preview){
 document.body.classList.toggle('preview-mode',preview);
 if(preview)refreshPreviewSidebar();
 document.getElementById('editView').setAttribute('aria-pressed',String(!preview));
 document.getElementById('previewView').setAttribute('aria-pressed',String(preview));
}
document.getElementById('editView').onclick=()=>setView(false);
document.getElementById('previewView').onclick=()=>setView(true);
const normalToggle=el('toggle').onclick;
el('toggle').onclick=()=>{if(outroActive){toggleOutro();return}if(document.body.classList.contains('preview-mode')&&!sequence&&v.paused)el('instantPreview').click();else normalToggle()};

const track=initial.captions || {mode:'off',position:'bottom',size:44,rows:[]};
track.playbackPreviewOnly=track.playbackPreviewOnly!==false;
track.hideHiddenTL=track.hideHiddenTL===true;
el('hideHiddenTL').checked=track.hideHiddenTL;
track.speakerAnchors=Object.assign(Object.create(null),track.speakerAnchors||{});
track.speakerPositions=Object.assign(Object.create(null),track.speakerPositions||{});
let cueIndex=track.rows.length?0:-1;
track.intro=track.intro||{title:'',ids:[]};
seedTopicIntro(track,initial.topicTitle);
track.thumbnail_reference_times=track.thumbnail_reference_times||[];
const previewSidebar=document.createElement('aside');previewSidebar.id='previewSidebar';previewSidebar.className='panel';
previewSidebar.setAttribute('aria-label','再生中のTL・解説の編集');document.querySelector('.workspace').append(previewSidebar);
const previewEditors=[];
for(const commentary of [false,true]){
 const prefix=commentary?'previewCommentary':'previewTL';
 const section=document.createElement('section');
 section.innerHTML=`<fieldset><legend>再生中の${commentary?'解説':'TL'}</legend><p class="preview-note"></p>
 <div class="preview-times"><label>開始（秒）<input id="${prefix}Start" type="number" min="0" step="0.1"></label><label>終了（秒）<input id="${prefix}End" type="number" min="0" step="0.1"></label></div>
 <label>話者<input id="${prefix}Speaker" list="speakerNames" maxlength="80"></label>
 <label>日本語<textarea id="${prefix}Ja" maxlength="4000"></textarea></label><label>英語<textarea id="${prefix}En" maxlength="4000"></textarea></label></fieldset>
 <button id="${prefix}Add">現在位置に${commentary?'解説':'TL'}を追加</button>`;
 previewSidebar.append(section);
 const editor={commentary,section,row:null,fields:{}};previewEditors.push(editor);
 for(const [suffix,key] of [['Start','start'],['End','end'],['Speaker','speaker'],['Ja','ja'],['En','en']]){
  const field=el(prefix+suffix);editor.fields[key]=field;
  field.addEventListener('focus',()=>{v.pause();introMusic.pause()});
  field.addEventListener(['start','end','speaker'].includes(key)?'change':'input',event=>{
   const row=editor.row;if(!row||!track.rows.includes(row))return;
   if(key==='start'||key==='end'){
    const value=Math.round(field.valueAsNumber*10)/10;
    const start=key==='start'?value:row.start,end=key==='end'?value:row.end;
    if(!Number.isFinite(value)||start<0||end<=start||end>v.duration){status.textContent='開始・終了時刻を確認してください。';field.value=row[key].toFixed(1);return}
    row[key]=value;
   }else row[key]=field.value;
   cueIndex=track.rows.indexOf(row);
   if(key==='ja'||key==='en')queueCaptionEdit(event,true);
   else{rebuildLiveCues();refreshCueList();saveDraft()}
  });
 }
 el(prefix+'Add').onclick=()=>{
  if(sequence?.[sequenceIndex]?.title){status.textContent='本編の追加したい位置に移動してください。';return}
  if(track.rows.length>=10000){status.textContent='字幕は1万件までです。';return}
  v.pause();introMusic.pause();const start=Math.floor(v.currentTime*10)/10,end=Math.min(start+3,v.duration);
  if(!(end>start)){status.textContent='動画の終了より前を選んでください。';return}
  const row={start,end,ja:'',en:'',...(commentary?{commentary_only:true}:{})};track.rows.push(row);cueIndex=track.rows.length-1;
  enableCaptions();rebuildLiveCues();refreshCueList();saveDraft();editor.row=row;refreshPreviewSidebar(true);editor.fields.ja.focus();
 };
}
function refreshPreviewSidebar(force=false){
 if(!document.body.classList.contains('preview-mode'))return;
 const part=sequence?.[sequenceIndex];
 for(const editor of previewEditors){
  const editing=editor.section.contains(document.activeElement)&&track.rows.includes(editor.row);
  if(editing&&!force)continue;
  let row=null;
  if(!part?.title){
   for(const [index,candidate] of track.rows.entries()){
    if(!!candidate.commentary_only!==editor.commentary)continue;
    if(part?.rowId&&candidate.id!==part.rowId)continue;
    if(candidate.start<=v.currentTime&&v.currentTime<(part?.rowId?candidate.end:(displayEnds.get(index)??candidate.end))&&(!row||candidate.start>=row.start))row=candidate;
   }
  }
  if(force&&editor.row&&track.rows.includes(editor.row)&&editor.row.start<=v.currentTime&&v.currentTime<editor.row.end)row=editor.row;
  editor.row=row;
  editor.section.querySelector('.preview-note').textContent=part?.title?'イントロタイトルを表示中':row?'TL '+(track.rows.indexOf(row)+1)+' · 編集すると自動保存します':'この位置に'+(editor.commentary?'解説':'TL')+'はありません';
  for(const [key,field] of Object.entries(editor.fields)){field.disabled=!row;field.value=row?(['start','end'].includes(key)?row[key].toFixed(1):row[key]||''):''}
  editor.section.querySelector('button').disabled=!!part?.title;
 }
}
onVideo('timeupdate',()=>refreshPreviewSidebar());onVideo('seeked',()=>refreshPreviewSidebar());

function referenceTimes(){
 const marked=track.rows.filter(r=>r.thumbnailAt!=null).map(r=>r.thumbnailAt);
 return [...new Set([...track.thumbnail_reference_times,...marked])].sort((a,b)=>a-b);
}
async function captureScene(time){
 const response=await fetch('thumbnail',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({time})});
 const result=await response.json();if(!response.ok)throw Error(result.error);
 return result;
}
function refreshReferences(){
 const list=el('referenceList');list.replaceChildren();
 for(const time of referenceTimes()){
  const item=document.createElement('div'),seek=document.createElement('button'),remove=document.createElement('button'),img=document.createElement('img');
  img.src='thumbnail/'+time.toFixed(2);img.alt='サムネ参考 '+fmt(time);img.loading='lazy';
  img.onerror=()=>{img.alt='画像が見つかりません。同じ時刻で再保存できます。'};
  seek.textContent=fmt(time);seek.onclick=()=>{v.pause();stopAt=null;v.currentTime=time;el('referenceTime').value=time};
  remove.textContent='登録を削除';remove.onclick=()=>{
   const previous=track.thumbnail_reference_times;track.thumbnail_reference_times=previous.filter(t=>t!==time);
   const marked=track.rows.filter(r=>r.thumbnailAt===time);
   for(const row of marked)delete row.thumbnailAt;
   if(!saveDraft()){
    for(const row of marked)row.thumbnailAt=time;
    track.thumbnail_reference_times=previous;el('referenceStatus').textContent=draft.textContent;return;
   }
   if(marked.length)refreshCueList();
   refreshReferences();el('referenceStatus').textContent='登録を削除しました。保存済みPNGは残しています。';
  };
  item.append(img,seek,remove);list.append(item);
 }
 if(!list.children.length)list.textContent='参考ポイントは未登録です。';
}
el('thumbnailReference').onclick=()=>{
 if(sequence?.[sequenceIndex]?.title){status.textContent='タイトル画面の後で、元動画の参考にしたい位置を指定してください。';return}
 if(sequence)resetSequence();else v.pause();
 el('referenceTime').value=Math.max(0,Math.min(v.currentTime,v.duration-.1)).toFixed(2);
 el('referenceTime').max=v.duration;el('referenceStatus').textContent='';refreshReferences();el('referenceDialog').showModal();
};
el('closeReferences').onclick=()=>el('referenceDialog').close();
el('captureReference').onclick=async()=>{
 const button=el('captureReference');button.disabled=true;
 try{
  const raw=el('referenceTime').value;if(!raw.trim())throw Error('時刻を入力してください。');
  let time=Number(raw);if(!Number.isFinite(time)||time<0||time>=v.duration)throw Error('動画内の時刻を指定してください。');
  const existing=referenceTimes().find(t=>Math.abs(t-time)<=.25);
  if(existing!==undefined)time=existing;
  if(existing===undefined&&referenceTimes().length>=100)throw Error('参考ポイントは100件までです。');
  el('referenceStatus').textContent='参考画像を保存中…';
  const result=await captureScene(time);
  const previous=track.thumbnail_reference_times;
  track.thumbnail_reference_times=[...new Set([...previous,result.time])].sort((a,b)=>a-b);
  el('referencePath').textContent=result.path;
  if(!saveDraft()){track.thumbnail_reference_times=previous;throw Error('PNGは保存しましたが、時刻の登録に失敗しました。'+draft.textContent)}
  refreshReferences();el('referenceStatus').textContent='サムネ参考を保存しました。';
 }catch(error){el('referenceStatus').textContent=error.message}finally{button.disabled=false}
};
el('openReferences').onclick=async()=>{
 try{const response=await fetch('thumbnail-folder',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
 const result=await response.json();if(!response.ok)throw Error(result.error);
 }catch(error){el('referenceStatus').textContent=error.message}
};

function refreshIntro(){
 track.rows.forEach(row=>{if(!row.id)row.id=crypto.randomUUID()});
 const existing=new Set(track.rows.map(row=>row.id));
 track.intro.ids=track.intro.ids.filter(id=>existing.has(id));
 el('introTL').value=track.intro.ids.map(id=>track.rows.findIndex(row=>row.id===id)+1).join(', ');
}
for(const [id,key] of [['introTitleEn','title_en'],['introDescriptionEn','description_en']]){
 el(id).value=track.intro[key]||'';el(id).oninput=event=>{track.intro[key]=el(id).value;queueCaptionEdit(event)};
}
el('introDescription').value=track.intro.description||'';
el('introDescription').oninput=()=>{track.intro.description=el('introDescription').value;saveDraft()};
el('introTitle').value=track.intro.title;
el('introTitle').oninput=event=>{track.intro.title=el('introTitle').value;queueCaptionEdit(event)};
function updateIntroCounts(){
 for(const id of ['introTitle','introDescription','introTitleEn','introDescriptionEn']){
  const field=el(id);let counter=el(id+'Count');if(!counter){counter=document.createElement('span');counter.id=id+'Count';counter.className='intro-count';field.after(counter)}
  const count=Array.from(field.value).length,limited=field.maxLength>=0;counter.textContent=limited?count+' / '+field.maxLength+'文字'+(count>field.maxLength?'：短くしてください':''):count+'文字・自動改行';counter.dataset.over=String(limited&&count>field.maxLength);
 }
}
for(const id of ['introTitle','introDescription','introTitleEn','introDescriptionEn'])el(id).addEventListener('input',updateIntroCounts);
updateIntroCounts();
let introFitTimer=null,introFitRevision=0;
function scheduleIntroFit(event){
 clearTimeout(introFitTimer);const generation=++introFitRevision;
 if(event?.isComposing||captionComposing.size)return;
 introFitTimer=setTimeout(async()=>{
  if(captionComposing.size)return;
  const note=el('introFitStatus');
  try{
   const response=await fetch('intro-layout',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({captions:track,width:track.cropX!==undefined?405:v.videoWidth&&v.videoHeight?720*v.videoWidth/v.videoHeight:1280})});
   const layout=await response.json();if(generation!==introFitRevision)return;
   if(!response.ok)throw Error(layout.error);
   note.textContent='自動調整：見出し '+layout.size+'px（720p基準）・'+layout.title.split('\n').length+'行';
   note.style.color='#676767';
  }catch(error){if(generation!==introFitRevision)return;note.textContent=error.message;note.style.color='#b42318'}
 },450);
}
for(const id of ['introTitle','introDescription','introTitleEn','introDescriptionEn']){
 el(id).addEventListener('input',scheduleIntroFit);el(id).addEventListener('compositionend',()=>scheduleIntroFit());
}
scheduleIntroFit();onVideo('loadedmetadata',()=>scheduleIntroFit());
el('introTL').onchange=()=>{
 const raw=el('introTL').value.trim();
 const numbers=raw?raw.split(/[,、\s]+/).map(Number):[];
 if(numbers.length>10||numbers.some(n=>!Number.isInteger(n)||n<1||n>track.rows.length)){
  status.textContent='イントロTLは一覧の番号を最大10件、カンマで区切って指定してください。';refreshIntro();return;
 }
 track.intro.ids=[...new Set(numbers.map(n=>track.rows[n-1].id))];saveDraft();
};
el('allClip').onclick=()=>{
 if(!(v.duration>0))return;
 if(selected<0&&ranges.length>=100){status.textContent='区間は100件以内にしてください。';return}
 s.value='0';e.value=String(v.duration);
 if(selected>=0){ranges[selected]=[0,v.duration];titles[selected]=(topicName.value||'クリップ全て').trim()}
 else{ranges.push([0,v.duration]);titles.push((topicName.value||'クリップ全て').trim());selected=ranges.length-1}
 renderRanges();status.textContent='クリップの全時間をトピックに設定しました。';
};
// Let WebView2 keep captions on the media clock during playback, seeking and fullscreen.
const liveTrack=v.addTextTrack('captions','ClipDL Studio');
let liveCues=[];
let displayEnds=new Map();
function updateCueSize(){
 const height=v.videoWidth?Math.min(v.clientHeight,v.clientWidth*v.videoHeight/v.videoWidth):v.clientHeight;
 v.style.setProperty('--cue-size',Math.max(1,height*track.size/720)+'px');
}
function fitMonitor(){
 if(v.videoWidth&&v.videoHeight)el('monitor').closest('.panel').style.setProperty('--media-ratio',v.videoWidth/v.videoHeight);
}
onVideo('resize',fitMonitor);onVideo('loadedmetadata',fitMonitor);fitMonitor();
new ResizeObserver(updateCueSize).observe(v);
onVideo('loadedmetadata',rebuildLiveCues);
const measure=document.createElement('canvas').getContext('2d');
const clusters=new Intl.Segmenter(undefined,{granularity:'grapheme'});
function wrapCue(text,spoken,lang){
 const width=720*(v.videoHeight?v.videoWidth/v.videoHeight:16/9)*(spoken&&track.showIcons!==false&&track.icons?.[spoken]?0.624:0.684)-4;
 measure.font='bold '+track.size*(lang==='ja'&&track.mode==='both'?.75:1)+'px Meiryo,sans-serif';
 return text.split(/\r\n?|\n/).map(paragraph=>{
  const lines=[];
  let line='';
  for(const token of paragraph.match(/\s+|[!-~]+|./gu)||[]){
   if(measure.measureText(line+token).width<=width){line+=token;continue}
   if(line.trim())lines.push(line.trimEnd());
   line=token.trimStart();
   if(measure.measureText(line).width<=width)continue;
   line='';
   for(const {segment} of clusters.segment(token.trimStart())){
    if(line&&measure.measureText(line+segment).width>width){lines.push(line);line=''}
    line+=segment;
   }
  }
  lines.push(line.trimEnd());return lines.join('\n');
 }).join('\n');
}
function cueLanguages(row){
 if(row.commentary_only&&['both','en'].includes(track.mode))return [row.en.trim()?'en':'ja'];
 return track.mode==='both'?['en','ja']:[track.mode];
}
function syncLiveCue(i,detached=false){
 const row=track.rows[i];
 const end=detached?row.end:(displayEnds.get(i)??row.end);
 const languages=cueLanguages(row);
 const text=languages.map(lang=>wrapCue((row[lang]||'').trim(),row.speaker,lang)).filter(Boolean).join('\n')
  .replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
 let cue=detached?null:liveCues[i];
 if(row.hidden||!text||end<=row.start){
  if(cue){liveTrack.removeCue(cue);liveCues[i]=null}
  return;
 }
 if(!cue){
  cue=new VTTCue(row.start,end,text);if(!detached){liveTrack.addCue(cue);liveCues[i]=cue;}
 }else{
  cue.startTime=row.start;cue.endTime=end;cue.text=text;
 }
 const position=track.speakerPositions[row.speaker]||track.position;
 const top=row.commentary_only?position!=='top':position==='top';
 const lines=text.split('\n').length;
 const width=720*(v.videoHeight?v.videoWidth/v.videoHeight:16/9);
 const block=Math.max(Math.min(width*.065,720*.12),lines*track.size*1.2);
 cue.snapToLines=false;cue.line=(top?4:Math.max(4,96-(block+24)/720*100))+12/720*100;cue.lineAlign='start';
 cue.region=null;
 cue._row=row;
 cue._top=top;
 cue._parts=languages.filter(lang=>(row[lang]||'').trim()).map(lang=>({
  lang,text:wrapCue(row[lang].trim(),row.speaker,lang)}));
 cue.id=row.speaker||'';
 cue.position=row.speaker?14:50;cue.positionAlign=row.speaker?'line-left':'center';
 cue.size=row.speaker?79:86;cue.align=row.speaker?'left':'center';return cue;
}
function rebuildLiveCues(){
 displayEnds=new Map();
 const lanes=[[],[]];
 track.rows.forEach((row,i)=>{
  if(row.hidden)return;
  const languages=cueLanguages(row);
  if(!languages.some(lang=>(row[lang]||'').trim()))return;
  const top=((track.speakerPositions[row.speaker]||track.position)==='top')!==!!row.commentary_only;
  lanes[Number(top)].push({row,i});
 });
 for(const lane of lanes){
  lane.sort((a,b)=>a.row.start-b.row.start||a.i-b.i);
  lane.forEach(({row,i},n)=>displayEnds.set(i,Math.min(row.end,lane[n+1]?.row.start??row.end)));
 }
 for(const cue of liveCues){if(cue)liveTrack.removeCue(cue)}
 liveCues=[];
 liveTrack.mode=track.mode==='off'?'disabled':'hidden';
 if(track.mode!=='off')track.rows.forEach((_,i)=>syncLiveCue(i));
 updateCueSize();showSpeaker();
}
track.icons=Object.assign(Object.create(null),track.icons||{});
let catalog=Object.create(null);
const checkedRows=new Set();
function defaultIcon(name){
 const canvas=document.createElement('canvas');canvas.width=canvas.height=96;
 const ctx=canvas.getContext('2d');
 ctx.fillStyle='hsl('+Array.from(name).reduce((n,c)=>(n*31+c.codePointAt(0))%360,0)+' 55% 35%)';
 ctx.beginPath();ctx.arc(48,48,46,0,2*Math.PI);ctx.fill();
 ctx.fillStyle='white';ctx.font='bold 36px Meiryo';ctx.textBaseline='middle';ctx.textAlign='center';
 ctx.fillText(Array.from(name).slice(0,2).join(''),48,48,84);
 return canvas.toDataURL('image/png').split(',')[1];
}
function visibleCues(){
 if(track.mode==='off'||sequenceSeeking)return [];
 const part=sequence?.[sequenceIndex];
 if(part?.title)return [];
 if(part?.rowId){
  const index=track.rows.findIndex(row=>row.id===part.rowId);
  const cue=index>=0?syncLiveCue(index,true):null;return cue?[cue]:[];
 }
 const lanes=new Map();
 for(const cue of liveCues){
  if(!cue||v.currentTime<cue.startTime||v.currentTime>=cue.endTime)continue;
  const old=lanes.get(cue._top);if(!old||cue.startTime>=old.startTime)lanes.set(cue._top,cue);
 }
 return [...lanes.values()];
}
function cueTextHeight(cue){return (cue?._parts||[]).reduce((sum,part)=>sum+part.text.split('\n').length*track.size*(part.lang==='ja'&&track.mode==='both'?.75:1)*1.2,0)}
// Coordinates are fractions of the space left after measuring the panel.
let panelDrag=null;
function anchorFor(row){
 if(!row)return null;
 if(panelDrag?.row===row && panelDrag.point)return panelDrag.point;
 return row.anchor || track.speakerAnchors[row.speaker||''];
}
function changeAnchor(row,scope,point){
 if(!row)return;
 const speaker=scope==='speaker';
 if(speaker&&!row.speaker){draft.textContent='話者が未設定です。「字幕ごと」を選んでください。';return}
 const target=speaker?track.speakerAnchors:row,key=speaker?row.speaker:'anchor';
 const previous=target[key],override=row.anchor;
 if(point){
  target[key]=point;
  if(speaker)delete row.anchor;
 }else delete target[key];
 if(!saveDraft()){
  if(previous)target[key]=previous;else delete target[key];
  if(override)row.anchor=override;
 }
 placeIcon();
}
el('resetAnchor').onclick=()=>changeAnchor(track.rows[cueIndex],el('dragScope').value,null);
function snapPanel(value,travel){
 if(travel<=0)return .5;
 for(const n of [0,.5,1])if(Math.abs(value-travel*n)<=Math.min(6,travel*.1))return n;
 return Math.min(1,Math.max(0,value/travel));
}
function finishPanelDrag(commit){
 const d=panelDrag;if(!d)return;
 panelDrag=null;
 d.panel.classList.remove('moving');
 if(d.panel.hasPointerCapture(d.id))d.panel.releasePointerCapture(d.id);
 if(commit&&d.point)changeAnchor(d.row,d.scope,d.point);
 else placeIcon();
}
for(const panel of document.querySelectorAll('.caption-panel')){
 panel.title='ドラッグで移動 · Escでキャンセル · ダブルクリックで戻す · 字幕設定で対象を変更';
 panel.ondblclick=e=>{
  e.preventDefault();e.stopPropagation();
  if(!sequence)changeAnchor(panel._row,el('dragScope').value,null);
 };
 panel.onpointerdown=e=>{
  if(panelDrag||e.button!==0||!e.isPrimary||sequence)return;
  const row=panel._row;if(!row)return;
  const scope=el('dragScope').value;
  if(scope==='speaker'&&!row.speaker){draft.textContent='話者が未設定です。「字幕ごと」を選んでください。';return}
  e.preventDefault();v.pause();
  const rect=panel.getBoundingClientRect(),video=v.getBoundingClientRect();
  const scale=Math.min(video.width/v.videoWidth,video.height/v.videoHeight);
  const w=v.videoWidth*scale,h=v.videoHeight*scale;
  panel.setPointerCapture(e.pointerId);
  panelDrag={panel,row,scope,id:e.pointerId,x:e.clientX,y:e.clientY,
   left:rect.left-video.left-(video.width-w)/2,top:rect.top-video.top-(video.height-h)/2,
   dx:w-rect.width,dy:h-rect.height};
  panel.classList.add('moving');
 };
 panel.onpointermove=e=>{
  const d=panelDrag;if(!d||d.id!==e.pointerId||d.panel!==panel)return;
  const x=e.clientX-d.x,y=e.clientY-d.y;
  if(!d.point&&Math.hypot(x,y)<3)return;
  d.point=[snapPanel(d.left+x,d.dx),snapPanel(d.top+y,d.dy)];
  placeIcon();
 };
 panel.onpointerup=e=>{if(panelDrag?.id===e.pointerId)finishPanelDrag(true)};
 panel.onpointercancel=panel.onlostpointercapture=e=>{if(panelDrag?.id===e.pointerId)finishPanelDrag(false)};
}
window.addEventListener('keydown',e=>{
 if(panelDrag&&e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();finishPanelDrag(false)}
},true);
window.addEventListener('blur',()=>finishPanelDrag(false));
function placeIcon(){
 if(!v.videoWidth)return;
 const scale=Math.min(v.clientWidth/v.videoWidth,v.clientHeight/v.videoHeight);
 const w=v.videoWidth*scale,h=v.videoHeight*scale;
 const size=Math.min(w*.065,h*.12);
 for(const panel of document.querySelectorAll('.caption-panel')){
  if(track.panelColor)panel.style.backgroundColor=track.panelColor+'99';
  const top=panel.dataset.edge==='top';
  const cues=visibleCues().filter(c=>c._top===top);
  panel.hidden=track.mode==='off'||!cues.length;
  const block=Math.max(0,...cues.map(c=>Math.max(c.id&&track.showIcons!==false&&track.icons?.[c.id]?size:0,cueTextHeight(c)*h/720)))+24*h/720;
  panel._row=cues[0]?._row;
  const anchor=anchorFor(panel._row);
  panel.style.left=(v.offsetLeft+(v.clientWidth-w)/2+w*.296*(anchor?.[0]??.5))+'px';
  panel.style.top=(v.offsetTop+(v.clientHeight-h)/2+(anchor?Math.max(0,h-block)*anchor[1]:top?(typeof sectionTopOffset==='function'?sectionTopOffset(h,w):h*.04):Math.max(h*.04,h*.96-block)))+'px';
  panel.style.width=w*.704+'px';panel.style.height=block+'px';panel.style.borderRadius=h*18.667/720+'px';
  panel.replaceChildren(...cues.map(c=>{
   const copy=document.createElement('div');
   copy.replaceChildren(...c._parts.map(part=>{
    const line=document.createElement('div');line.textContent=part.text;
    line.style.color='white';line.className='caption-body';line.dataset.text=part.text;line.style.setProperty('--body-stroke',.7*h/720+'px');
    const accent=track.characters?.[c.id]?.color||initial.speakerColors?.[c.id]||'#ffbd59';
    line.style.webkitTextStroke=(part.lang==='en'?3.7:2.7)*h/720+'px '+(part.lang==='en'?accent:'black');
    line.style.paintOrder='stroke fill';
    const fontSize=track.size*h/720*(part.lang==='ja'&&track.mode==='both'?.75:1);line.style.fontSize=fontSize+'px';line.style.lineHeight=fontSize*1.2+'px';
    return line;
   }));
   Object.assign(copy.style,{position:'absolute',top:'50%',transform:'translateY(-50%)',left:'0',
    width:'max-content',maxWidth:w*(c.id&&track.showIcons!==false&&track.icons?.[c.id]?0.624:0.684)+'px',whiteSpace:'pre',font:'bold '+track.size*h/720+'px Meiryo,sans-serif',
    lineHeight:'1.2',textAlign:'left',color:'white',
    textShadow:'-1px -1px 2px black,1px 1px 2px black'});
   return copy;
  }));
  Array.from(panel.children).forEach((copy,i)=>{
   const inset=cues[i].id&&track.showIcons!==false&&track.icons?.[cues[i].id]?w*.08:w*.01;
   copy.style.left=Math.max(inset,(w*.704-copy.offsetWidth)/2)+'px';
  });
 }
 for(const img of document.querySelectorAll('.speaker-icon')){
  const top=img.dataset.edge==='top';
  const cue=visibleCues().findLast(c=>c.id&&c._top===top);
  const panel=document.querySelector('.caption-panel[data-edge="'+img.dataset.edge+'"]');
  img.style.left=(parseFloat(panel.style.left)+Math.max(0,w*.06-size))+'px';
  img.style.top=(parseFloat(panel.style.top)+12*h/720)+'px';
  img.style.width=img.style.height=size+'px';
  let label=img.nextElementSibling;
  if(!label?.classList.contains('speaker-label')){
   label=document.createElement('span');label.className='speaker-label';img.after(label);
  }
  label.hidden=img.hidden;
  label.textContent=track.characters?.[cue?.id]?.en||cue?.id||'';
  Object.assign(label.style,{position:'absolute',pointerEvents:'none',textAlign:'center',
   left:img.style.left,top:parseFloat(img.style.top)+size+'px',width:size+'px',
   font:'bold '+12*h/720+'px Meiryo,sans-serif',color:track.characters?.[cue?.id]?.color||'#ffbd59',
   textShadow:'1px 1px 2px black'});
 }
}
new ResizeObserver(placeIcon).observe(v);onVideo('loadedmetadata',placeIcon);
function showSpeaker(){
 if(typeof updateSectionTitle==='function')updateSectionTitle();
 const cues=visibleCues();
 for(const img of document.querySelectorAll('.speaker-icon')){
  const top=img.dataset.edge==='top';
  const cue=cues.findLast(c=>c.id && c._top===top);
  const icon=track.showIcons!==false && track.mode!=='off' && cue && track.icons?.[cue.id];
  img.hidden=!icon;
  if(icon){img.alt=cue.id;const src='data:image/png;base64,'+icon;if(img.src!==src)img.src=src}
 }
 placeIcon();
}
liveTrack.oncuechange=showSpeaker;onVideo('seeked',showSpeaker);onVideo('timeupdate',showSpeaker);
function refreshSpeakers(){
 const used=currentSpeakerOrder();refreshSpeakerShortcutHint(used);
 for(const name of used){
  if(!track.icons[name])track.icons[name]=catalog[name]||defaultIcon(name);
 }
 for(const id of ['usedSpeaker','bulkUsed']){
  el(id).replaceChildren(new Option('使用中の話者から選択',''),...used.map((n,i)=>new Option((i<9?(i+1)+': ':'')+n,n)));
  el(id).disabled=!used.length;
 }
 renderSpeakers(used);
 el('speakerNames').replaceChildren(...Array.from(new Set([...Object.keys(catalog),...Object.keys(track.icons)])).sort().map(n=>new Option(n)));
 showSpeaker();
}
async function loadCatalog(url){
 const response=await fetch(url);
 if(!response.ok)throw Error('話者アイコンを読み込めません。');
 catalog=Object.assign(Object.create(null),await response.json());
 track.characters=initial.characters||{};
 for(const [name,entry] of Object.entries(track.characters)){
  catalog[name]=entry.icon;
  if(track.rows.some(row=>row.speaker===name))track.icons[name]=entry.icon;
 }
 for(const n of new Set(track.rows.map(row=>row.speaker))){
  if(n && catalog[n] && (!track.icons[n] || track.icons[n]===defaultIcon(n)))track.icons[n]=catalog[n];
 }
 refreshSpeakers();
 refreshTimelineIcons();
}
function cueLabel(row,i){
 return (i+1)+'. '+fmt(row.start)+'  '+(row.hidden?'【非表示】 ':'')+(row.commentary_only?'【解説】 ':'')+(row.speaker?'['+row.speaker+'] ':'')+(row.ja || row.en);
}
function updateFields(){
 window.refreshTimeline?.();
 markSpeaker();
 el('previousCue').disabled=cueNeighbor(-1)<0;el('nextCue').disabled=cueNeighbor(1)<0;
 const row=track.rows[cueIndex];
 el('cueLegend').textContent=(row?.commentary_only?'選択中の解説':'選択中の字幕')+'（'+(row?cueIndex+1:0)+' / '+track.rows.length+'）';
 el('cueFields').disabled=!row;
 el('speakerPosition').disabled=!row?.speaker;
 el('speakerPosition').value=track.speakerPositions[row?.speaker]||'';
 for(const [id,key] of [['speaker','speaker'],['cueStart','start'],['cueEnd','end'],['ja','ja'],['en','en']]){
  el(id).value=row?(['start','end'].includes(key)?row[key].toFixed(1):(row[key]??'')):'';
 }
}
function leaveInline(){
 el('inlineCue')?.remove();
}
function cueNeighbor(direction){
 for(let i=cueIndex+direction;i>=0&&i<track.rows.length;i+=direction){
  if(!track.rows[i].commentary_only&&visibleCue(track.rows[i]))return i;
 }
 return -1;
}
for(const [id,direction] of [['previousCue',-1],['nextCue',1]]){
 el(id).onclick=()=>{
  const index=cueNeighbor(direction);if(index<0)return;
  selectCue(index);el('row'+index)?.scrollIntoView({block:'nearest'});
 };
}
function selectCue(i){
 if(cueIndex!==i){
  leaveInline();
  el('row'+cueIndex)?.setAttribute('aria-pressed','false');
  cueIndex=i;updateFields();
 }
 el('row'+i).setAttribute('aria-pressed','true');
 stopAt=null;v.currentTime=track.rows[i].start;
}
function insertCueAt(index,commentary){
 if(track.rows.length>=10000){status.textContent='字幕は1万件までです。';return}
 const previous=track.rows[index-1],next=track.rows[index];
 const gapStart=previous?previous.end:0;
 const start=next&&gapStart>=next.start?next.start:gapStart;
 const end=Math.min(v.duration,next&&next.start>start?next.start:start+(commentary?3:1));
 if(!(end>start)){status.textContent='この位置には追加できる時間がありません。';return}
 track.rows.splice(index,0,{start,end,ja:'',en:'',...(commentary?{commentary_only:true}:{})});cueIndex=index;revealCue(track.rows[index]);
 enableCaptions();rebuildLiveCues();refreshCueList();saveDraft();
 el('row'+index).scrollIntoView({block:'nearest'});el('ja').focus();
}
function insertionButtons(index){
 const divider=document.createElement('div');divider.className='cue-insert';
 for(const [label,commentary] of [['TL',false],['解説',true]]){
  const button=document.createElement('button');button.type='button';button.textContent='+ '+label;
  button.setAttribute('aria-label',(index+1)+'行目に'+label+'を追加');
  button.onclick=()=>insertCueAt(index,commentary);divider.append(button);
 }
 return divider;
}
function visibleCue(row){
 return (!el('thumbnailOnly').checked||row.thumbnailAt!=null)&&
  (!el('highlightOnly').checked||row.highlight===true)&&
  !(el('hideHiddenTL').checked&&row.hidden)&&
  (!el('unassignedOnly').checked||!row.speaker?.trim())&&tlMatches(row);
}
function revealCue(row){
 if(row.thumbnailAt==null)el('thumbnailOnly').checked=false;
 if(!row.highlight)el('highlightOnly').checked=false;
 if(!tlMatches(row))el('tlSearch').value='';
 if(row.hidden){track.hideHiddenTL=false;el('hideHiddenTL').checked=false}
 if(row.speaker?.trim())el('unassignedOnly').checked=false;
}
__TL_NAVIGATION__
async function translateSelection(){
 const targets=Array.from(checkedRows).filter(row=>row.ja.trim()&&!row.en.trim()).map(row=>({
  ja:row.ja,speaker:row.speaker||'',commentary_only:!!row.commentary_only,kind:'caption',
  apply(english){if(!track.rows.includes(row)||row.ja!==this.ja||row.en.trim()||(row.speaker||'')!==this.speaker)return false;
   row.en=english;return true}
 }));
 const intro=track.intro;
 for(const key of ['title','description']){
  if(!(intro[key]||'').trim()||(intro[key+'_en']||'').trim())continue;
  targets.push({ja:intro[key],speaker:'',commentary_only:key==='description',kind:'intro_'+key,
   apply(english){if(track.intro!==intro||intro[key]!==this.ja||(intro[key+'_en']||'').trim())return false;
    intro[key+'_en']=english;el(key==='title'?'introTitleEn':'introDescriptionEn').value=english;
    el('introEnglish').open=true;updateIntroCounts();scheduleIntroFit();return true}
  });
 }
 targets.sort((a,b)=>Number(b.kind.startsWith('intro_'))-Number(a.kind.startsWith('intro_')));
 if(!targets.length){status.textContent='英語が空欄のイントロ、またはチェックしたTLが対象です。';return}
 const buttons=[el('translateEnglish'),el('translateIntro')];buttons.forEach(button=>button.disabled=true);
 let saved=0;
 try{
  for(let offset=0;offset<targets.length;offset+=30){
   const batch=targets.slice(offset,offset+30);
   status.textContent='イントロ・選択TLを英語化中… '+offset+'/'+targets.length;
   const response=await fetch('english',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({rows:batch.map(({ja,speaker,commentary_only,kind})=>({ja,speaker,commentary_only,kind}))})});
   const result=await response.json();if(!response.ok)throw Error(result.error);
   batch.forEach((item,i)=>{if(item.apply(result.english[i]))saved++});
   rebuildLiveCues();refreshCueList();saveDraft();
  }
  status.textContent=saved+'件の英語を下書きに反映しました。内容を確認してください。'+
   (saved<targets.length?'編集中の項目はスキップしました。':'');
 }catch(error){status.textContent=error.message+'（反映済み '+saved+'件）'}finally{buttons.forEach(button=>button.disabled=false)}
}
el('translateEnglish').onclick=translateSelection;el('translateIntro').onclick=translateSelection;
el('hideHiddenTL').onchange=()=>{track.hideHiddenTL=el('hideHiddenTL').checked;checkedRows.clear();refreshCueList();saveDraft()};
for(const id of ['unassignedOnly','thumbnailOnly','highlightOnly']){
 el(id).onchange=()=>{checkedRows.clear();refreshCueList()};
}
function refreshCueList(preserveEmpty=false){
 if(typeof refreshCodexChecks==='function')refreshCodexChecks();
 refreshIntro();
 leaveInline();
 refreshSpeakers();
 const list=el('cueList');list.replaceChildren();
 for(const row of checkedRows){if(!visibleCue(row))checkedRows.delete(row)}
 if((!track.rows[cueIndex]&&!preserveEmpty)||(track.rows[cueIndex]&&!visibleCue(track.rows[cueIndex])))cueIndex=track.rows.findIndex(visibleCue);
 track.rows.forEach((row,i)=>{
  if(!visibleCue(row))return;
  const button=document.createElement('button');button.type='button';button.className='cue-row';
  button.dataset.index=i;button.id='row'+i;button.classList.toggle('cue-hidden',!!row.hidden);labelTL(button,row,i);button.setAttribute('aria-pressed',String(i===cueIndex));
  button.onclick=()=>{selectCue(i);checkedRows.add(row);check.checked=true;updateBulk()};
  button.ondblclick=()=>{
   selectCue(i);v.pause();leaveInline();
   const box=document.createElement('div');box.id='inlineCue';
   for(const [lang,label] of [['ja','日本語'],['en','英語']]){
    const field=document.createElement('textarea');field.id='inline-'+lang;field.setAttribute('aria-label',label);
    field.maxLength=4000;field.value=row[lang];box.append(field);
    field.oninput=event=>{el(lang).value=field.value;el(lang).dispatchEvent(new InputEvent('input',{isComposing:event.isComposing}))};
   }
   box.onkeydown=event=>{if(event.key==='Escape'&&!event.isComposing){leaveInline();button.focus();event.preventDefault()}};
   button.after(box);el('inline-ja').focus();
  };
  const line=document.createElement('div');line.className='cue-line';
  const check=document.createElement('input');check.type='checkbox';check.checked=checkedRows.has(row);
  check.setAttribute('aria-label',fmt(row.start)+'の行を選択');
  check.onchange=()=>{if(check.checked)checkedRows.add(row);else checkedRows.delete(row);updateBulk()};
  const hiddenLabel=document.createElement('label');hiddenLabel.className='cue-hide';
  const hiddenCheck=document.createElement('input');hiddenCheck.type='checkbox';hiddenCheck.checked=!!row.hidden;
  hiddenCheck.setAttribute('aria-label',fmt(row.start)+'のTLを非表示');
  hiddenCheck.onchange=()=>{row.hidden=hiddenCheck.checked;rebuildLiveCues();refreshCueList();saveDraft()};
  hiddenLabel.append(hiddenCheck,document.createTextNode('非表示'));
  line.append(check,button,hiddenLabel);list.append(insertionButtons(i),line);
 });
 list.append(insertionButtons(track.rows.length));
 updateFields();updateBulk();markPlaybackCue();updateStudioCounts();
}
function updateBulk(){
 const count=checkedRows.size,all=el('checkAll'),visible=track.rows.filter(visibleCue);
 all.checked=count>0&&count===visible.length;all.indeterminate=count>0&&!all.checked;
 all.disabled=!visible.length;el('applySpeaker').disabled=!count;
 el('applySpeaker').textContent=count?count+'件に適用':'選択した字幕に適用';
}
el('checkAll').onchange=()=>{
 checkedRows.clear();if(el('checkAll').checked)track.rows.filter(visibleCue).forEach(row=>checkedRows.add(row));
 refreshCueList();
};
function assignSpeaker(rows,name){
 changeSpeakers(rows,name);
 refreshCueList();rebuildLiveCues();saveDraft();
}
el('speaker').onchange=()=>assignSpeaker([track.rows[cueIndex]],el('speaker').value);
el('usedSpeaker').onchange=()=>{if(el('usedSpeaker').value)assignSpeaker([track.rows[cueIndex]],el('usedSpeaker').value)};
el('bulkUsed').onchange=()=>{if(el('bulkUsed').value)el('bulkName').value=el('bulkUsed').value};
el('applySpeaker').onclick=()=>{
 assignSpeaker(checkedRows,el('bulkName').value);checkedRows.clear();refreshCueList();
};
el('speakerPosition').onchange=()=>{
 const name=track.rows[cueIndex]?.speaker;if(!name)return;
 const value=el('speakerPosition').value;
 if(value)track.speakerPositions[name]=value;else delete track.speakerPositions[name];
 rebuildLiveCues();saveDraft();
};
el('iconFile').onchange=async event=>{
 const name=track.rows[cueIndex]?.speaker,file=event.target.files[0];event.target.value='';
 if(!file)return;
 if(!name){status.textContent='先に話者名を指定してください。';return}
 try{
  const bitmap=await createImageBitmap(file),canvas=document.createElement('canvas');canvas.width=canvas.height=96;
  const side=Math.min(bitmap.width,bitmap.height);
  canvas.getContext('2d').drawImage(bitmap,(bitmap.width-side)/2,(bitmap.height-side)/2,side,side,0,0,96,96);
  bitmap.close();track.icons[name]=canvas.toDataURL('image/png').split(',')[1];refreshSpeakers();refreshTimelineIcons();saveDraft();
 }catch(err){status.textContent='画像を読み込めませんでした。'}
};
el('showIcons').checked=track.showIcons!==false;
el('showIcons').closest('.control-row').append(el('presetTools'));
el('panelColor').value=track.panelColor||'#060a11';
el('panelColor').onchange=()=>{track.panelColor=el('panelColor').value;placeIcon();saveDraft()};
{
 const list=el('presetList'),name=el('presetName'),note=el('presetStatus');
 let presets=initial.presets||[];
 function populate(selected){
  list.replaceChildren(...presets.map(item=>new Option(item.name,item.name)));
  if(!presets.length)list.add(new Option('未登録',''));
  if(selected)list.value=selected;
  list.disabled=el('applyPreset').disabled=el('deletePreset').disabled=!presets.length;
 }
 populate();
 async function changePreset(remove){
  const key=remove?list.value:name.value.trim();
  if(!key){note.textContent='プリセット名を入力してください。';return}
  if((remove||presets.some(p=>p.name===key))&&!confirm('「'+key+'」を'+(remove?'削除':'上書き')+'しますか？'))return;
  const style={size:track.size,position:track.position,showIcons:track.showIcons!==false,panelColor:el('panelColor').value};
  try{
   const response=await fetch('preset',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({name:key,style,delete:remove})});
   const result=await response.json();
   if(!response.ok)throw Error(result.error);
   presets=result;populate(remove?null:key);name.value='';
   note.textContent=remove?'削除しました。':'他の動画でも使えるように保存しました。';
  }catch(error){note.textContent=error.message}
 }
 el('savePreset').onclick=()=>changePreset(false);
 el('deletePreset').onclick=()=>changePreset(true);
 el('applyPreset').onclick=()=>{
  Object.assign(track,presets[list.selectedIndex].style);
  el('captionSize').value=track.size;el('placement').value=track.position;
  el('showIcons').checked=track.showIcons;el('panelColor').value=track.panelColor;
  rebuildLiveCues();note.textContent=saveDraft()?'適用しました。':draft.textContent;
 };
}
el('showIcons').onchange=()=>{track.showIcons=el('showIcons').checked;rebuildLiveCues();saveDraft()};
el('language').value=track.mode;el('placement').value=track.position;el('captionSize').value=track.size;
for(const [id,key] of [['language','mode'],['placement','position'],['captionSize','size']]){
 el(id).onchange=()=>{track[key]=key==='size'?Number(el(id).value):el(id).value;rebuildLiveCues();saveDraft()};
}
function updateEditedCueLabel(){
 const row=track.rows[cueIndex],button=el('row'+cueIndex);
 if(row&&button)labelTL(button,row,cueIndex);
}
for(const lang of ['ja','en']){
 el(lang).oninput=event=>{const row=track.rows[cueIndex];if(!row)return;row[lang]=el(lang).value;
 const inline=el('inline-'+lang);if(inline&&inline.value!==row[lang])inline.value=row[lang];
 if(!event.isComposing&&!captionComposing.size){const copy=el('row'+cueIndex)?.querySelector('.cue-copy');if(copy)copy.textContent=row.ja||row.en}
 queueCaptionEdit(event)};
}
for(const [id,key] of [['cueStart','start'],['cueEnd','end']]){
 el(id).onchange=()=>{
  const row=track.rows[cueIndex],input=el(id),raw=input.valueAsNumber;
  if(!row)return;
  let value=Math.round(raw*10)/10;
  if(key==='end'&&raw<=v.duration&&value>v.duration)value=Math.floor(v.duration*10)/10;
  const start=key==='start'?value:row.start,end=key==='end'?value:row.end;
  if(!(start>=0&&end>start&&value<=v.duration)){
   status.textContent='字幕の開始・終了時刻を確認してください。';updateFields();return;
  }
  row[key]=value;rebuildLiveCues();refreshCueList();saveDraft();
 };
}
for(const [button,field] of [['setCueStartNow','cueStart'],['setCueEndNow','cueEnd']]){
 el(button).onclick=()=>{
  if(!track.rows[cueIndex])return;
  if(!Number.isFinite(v.duration)||v.duration<=0||!Number.isFinite(v.currentTime)){
   status.textContent='動画の読み込みをお待ちください。';return;
  }
  el(field).value=String(v.currentTime);el(field).dispatchEvent(new Event('change'));
 };
}
let auditionSequence=0;
async function auditionCue(ending){
 const row=track.rows[cueIndex];
 if(!row||!(v.duration>0))return;
 const end=Math.min(row.end,v.duration);
 if(row.start>=end)return;
 const sequence=++auditionSequence;
 stopAt=end;v.currentTime=ending?Math.max(row.start,end-2):row.start;
 try{await v.play()}catch(err){if(sequence===auditionSequence){stopAt=null;status.textContent=err.message}return}
 function watchEnd(){
  if(sequence!==auditionSequence||stopAt!==end||v.paused)return;
  if(!v.seeking&&v.currentTime>=end){stopAt=null;v.pause();v.currentTime=end;return}
  requestAnimationFrame(watchEnd);
 }
 watchEnd();
}
el('playCueStart').onclick=()=>auditionCue(false);
el('playCueEnd').onclick=()=>auditionCue(true);
function enableCaptions(){if(track.mode==='off'){track.mode=initial.japaneseOnly?'ja':'both';el('language').value=track.mode}}
const cueMenu=el('cueMenu');
let menuCue=null;
const capturingScenes=new WeakSet();
function syncSceneChecks(){
 el('sceneChecks').hidden=!menuCue;
 el('markHighlight').checked=!!menuCue?.highlight;
 el('markThumbnail').checked=menuCue?.thumbnailAt!=null;
 el('markThumbnail').disabled=capturingScenes.has(menuCue);
}
function saveSceneMark(row,key,value){
 const index=track.rows.indexOf(row);
 if(index<0)return;
 const old=row[key];
 if(value==null)delete row[key];else row[key]=value;
 if(!saveDraft()){
  if(old===undefined)delete row[key];else row[key]=old;
  syncSceneChecks();return;
 }
 const node=el('row'+index);
 if(Boolean(node)!==visibleCue(row)){
  if(index===cueIndex&&!visibleCue(row)){
   let next=index+1;
   while(next<track.rows.length&&!visibleCue(track.rows[next]))next++;
   cueIndex=next<track.rows.length?next:track.rows.findLastIndex(visibleCue);
  }
  refreshCueList();
  el('row'+cueIndex)?.scrollIntoView({block:'nearest'});
 }else if(node)labelTL(node,row,index);
 if(el('referenceDialog').open)refreshReferences();
}
el('markHighlight').onchange=event=>{
 cueMenu.hidePopover();
 if(menuCue)saveSceneMark(menuCue,'highlight',event.target.checked||null);
};
el('markThumbnail').onchange=async event=>{
 const row=menuCue;cueMenu.hidePopover();
 if(!row||capturingScenes.has(row))return;
 if(!event.target.checked){saveSceneMark(row,'thumbnailAt',null);return}
 const start=row.start;
 capturingScenes.add(row);
 try{
  const time=Math.round(start*100)/100;
  const checkLimit=t=>{
   const times=referenceTimes();
   if(times.length>=100&&!times.includes(t))throw Error('参考ポイントは100件までです。');
  };
  checkLimit(time);
  status.textContent='サムネ参照シーンを保存中…';
  const result=await captureScene(time);
  if(!track.rows.includes(row)||row.start!==start)throw Error('対象TLが変更されました。もう一度指定してください。');
  checkLimit(result.time);
  saveSceneMark(row,'thumbnailAt',result.time);
  status.textContent=row.thumbnailAt===result.time?'サムネ参照シーンを保存しました。 '+fmt(result.time):'';
 }catch(error){status.textContent=error.message}
 finally{capturingScenes.delete(row);syncSceneChecks()}
};
function refreshCueSpeakerMenu(){
 const menu=el('cueSpeakerMenu'),choices=el('cueSpeakerChoices'),names=currentSpeakerOrder();
 menu.open=false;choices.replaceChildren();
 menu.querySelector('summary').setAttribute('aria-disabled',String(!menuCue||!names.length));
 if(!menuCue)return;
 names.forEach((name,i)=>{
  const button=document.createElement('button');button.type='button';
  button.textContent=(i<9?(i+1)+': ':'')+name;
  button.setAttribute('aria-pressed',String(menuCue.speaker===name));
  button.onclick=()=>{
   const row=menuCue,index=track.rows.indexOf(row);cueMenu.hidePopover();
   if(index<0)return;
   cueIndex=index;checkedRows.delete(row);assignSpeaker([row],name);
   el('row'+cueIndex)?.focus();status.textContent='右クリックしたTLに「'+name+'」を適用しました。';
  };
  choices.append(button);
 });
}
el('cueSpeakerMenu').querySelector('summary').onclick=event=>{
 if(event.currentTarget.getAttribute('aria-disabled')==='true')event.preventDefault();
};
el('cueSpeakerMenu').ontoggle=()=>{
 if(!cueMenu.matches(':popover-open'))return;
 const rect=cueMenu.getBoundingClientRect(),scale=rect.width/cueMenu.offsetWidth;
 if(rect.bottom>innerHeight)cueMenu.style.top=Math.max(0,innerHeight-rect.height)/scale+'px';
 if(rect.right>innerWidth)cueMenu.style.left=Math.max(0,innerWidth-rect.width)/scale+'px';
};
el('cueList').oncontextmenu=event=>{
 if(event.target.closest('fieldset,textarea,input'))return;
 event.preventDefault();
 const button=event.target.closest('.cue-row');
 menuCue=button?track.rows[Number(button.dataset.index)]:null;
 syncSceneChecks();
 refreshCueSpeakerMenu();
 el('removeCue').disabled=!menuCue;
 el('removeCue').textContent=menuCue?.commentary_only?'この解説を削除':'この字幕を削除';
 cueMenu.showPopover();
 const rect=cueMenu.getBoundingClientRect(),scale=rect.width/cueMenu.offsetWidth;
 cueMenu.style.left=Math.max(0,Math.min(event.clientX,innerWidth-rect.width))/scale+'px';
 cueMenu.style.top=Math.max(0,Math.min(event.clientY,innerHeight-rect.height))/scale+'px';
 el('newCue').focus();
};
el('newCue').onclick=()=>{cueMenu.hidePopover();try{const [start,end]=bounds();
 track.rows.push({start,end,ja:'',en:''});cueIndex=track.rows.length-1;revealCue(track.rows[cueIndex]);enableCaptions();rebuildLiveCues();
 refreshCueList();saveDraft();el('ja').focus()}catch(err){status.textContent=err.message}};
function addCommentary(anchor){
 const start=anchor?anchor.start:Math.floor(v.currentTime*10)/10;
 const end=anchor?anchor.end:Math.min(start+3,v.duration);
 if(!(end>start)){status.textContent='動画の終了より前を選んでください。';return}
 track.rows.push({start,end,ja:'',en:'',commentary_only:true});
 cueIndex=track.rows.length-1;revealCue(track.rows[cueIndex]);enableCaptions();rebuildLiveCues();refreshCueList();saveDraft();
 el('row'+cueIndex).scrollIntoView({block:'nearest'});el('ja').focus();
}
el('commentaryAtPlayhead').onclick=()=>addCommentary(null);
el('newCommentary').onclick=()=>{cueMenu.hidePopover();addCommentary(menuCue)};
el('removeCue').onclick=()=>{
 cueMenu.hidePopover();
 const index=track.rows.indexOf(menuCue);
 if(index<0)return;
 checkedRows.delete(menuCue);track.rows.splice(index,1);
 if(index<cueIndex)cueIndex--;
 cueIndex=Math.min(cueIndex,track.rows.length-1);
 rebuildLiveCues();refreshCueList();saveDraft();
};
refreshCueList();rebuildLiveCues();
loadCatalog('speakers').catch(err=>{status.textContent=err.message});
el('previewCut').onclick=()=>renderPreview();
async function renderPreview(sample=null){
 if(renderId){status.textContent='進行中の書き出しを完了またはキャンセルしてください。';return}
 const button=el('previewCut'),progress=el('previewProgress');button.disabled=true;
 try{const intervals=sample?[sample]:ranges.length?ranges:[bounds()];
 const captions=sample?{...track,intro:{title:'',ids:[]},outro:false}:track;
 const response=await fetch('preview',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify({ranges:intervals,captions,rangeTitles:!sample&&ranges.length?titles:['']})});const accepted=await response.json();
 if(!response.ok)throw Error(accepted.error);
 monitorRender(accepted.id);
 progress.textContent='完成プレビューを準備中…';
 while(true){
  await new Promise(resolve=>setTimeout(resolve,500));
  const check=await fetch('result/'+accepted.id);
  const result=await check.json();if(!check.ok||result.error)throw Error(result.error||'プレビューの状態を確認できません。');
  if(result.media){
   v.pause();const player=el('finishedVideo');player.src=result.media;el('previewDialog').showModal();
   progress.textContent='';await player.play();break;
  }
  progress.textContent=result.progress || '完成プレビューを準備中…';
 }
 }catch(err){progress.textContent=err.message}finally{button.disabled=false}
};
el('closePreview').onclick=()=>el('previewDialog').close();
el('previewDialog').onclose=()=>{const p=el('finishedVideo');p.pause();p.removeAttribute('src');p.load()};

track.outro ??= initial.outroAvailable === true;
if (!initial.outroAvailable) {
 const option=el('includeOutro');
 option.disabled=!track.outro;
 option.parentElement.append('（音源未設定）');
 option.parentElement.title='設定でアウトロ音源を登録して字幕編集を開き直してください。';
}
el('includeOutro').checked=track.outro;
el('includeOutro').onchange=()=>{track.outro=el('includeOutro').checked;el('includeOutro').disabled=!initial.outroAvailable;saveDraft()};
const outroImage=document.createElement('img');outroImage.hidden=true;outroImage.src='outro-card';outroImage.alt='Thank you for watching! Please like and subscribe.';
Object.assign(outroImage.style,{position:'absolute',inset:'0',width:'100%',height:'100%',objectFit:'fill',zIndex:'40'});el('monitor').append(outroImage);
const outroAudio=new Audio('outro-music');outroAudio.preload='metadata';outroAudio.volume=.34;
let outroActive=false,outroPaused=false,outroElapsed=0,outroTick=0,outroFrame=0;
function stopOutro(){cancelAnimationFrame(outroFrame);outroActive=false;outroAudio.pause();outroImage.hidden=true;el('monitor').classList.remove('outro-playing');syncToggle()}
function outroWatch(now){if(!outroActive)return;if(!outroPaused)outroElapsed+=(now-outroTick)/1000;outroTick=now;
 outroImage.style.opacity=Math.max(0,Math.min(1,outroElapsed/.5,(6-outroElapsed)/1.2));outroAudio.volume=.34*Math.max(0,Math.min(1,(6-outroElapsed)/1.2));
 if(outroElapsed>=6){stopOutro();return}outroFrame=requestAnimationFrame(outroWatch)}
async function playOutro(){const generation=sequenceGeneration;await outroImage.decode();if(generation!==sequenceGeneration)return;outroAudio.currentTime=0;outroAudio.volume=.34;await outroAudio.play();if(generation!==sequenceGeneration){outroAudio.pause();return}el('monitor').classList.add('outro-playing');outroActive=true;outroPaused=false;outroElapsed=0;outroTick=performance.now();outroImage.style.opacity=0;outroImage.hidden=false;el('toggle').textContent='停止';outroFrame=requestAnimationFrame(outroWatch)}
function toggleOutro(){outroPaused=!outroPaused;outroTick=performance.now();if(outroPaused)outroAudio.pause();else outroAudio.play().catch(error=>{stopOutro();status.textContent=error.message});el('toggle').textContent=outroPaused?'再生':'停止'}
window.addEventListener('pagehide',stopOutro);
'''

SCRIPT = SCRIPT.replace('__TL_NAVIGATION__', NAVIGATION_SCRIPT)
SCRIPT = SCRIPT.replace('let cueIndex=', INPUT_SCRIPT+'let cueIndex=', 1)

SCRIPT += SECTION_SCRIPT

SCRIPT += UNDO_SCRIPT
SCRIPT += SHORTCUT_SCRIPT
