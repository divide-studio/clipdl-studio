"""Light editing workspace for ClipStudio only. Reuse existing controls and handlers."""
STYLE = """
<style>
#monitor .speaker-icon{width:0;height:0}
body:not(.preview-mode) .video-tools section.editing label:has(#topicName){display:flex;align-items:center;gap:6px;white-space:nowrap;max-width:100%}
body:not(.preview-mode) .video-tools section.editing #topicName{min-width:0}
body:not(.preview-mode) .video-tools .time-fields .rangeActions{display:flex;gap:6px}
body:not(.preview-mode) .video-tools .time-fields{margin-bottom:6px}
body:not(.preview-mode){background:#f7f8fa;color:#202123;max-width:1920px;gap:4px;accent-color:#088563}
body:not(.preview-mode) .panel{border-color:#e2e6ea;border-radius:12px;box-shadow:0 1px 3px #15253606}
body:not(.preview-mode) :is(button,select,input,textarea){border-color:#dce2e6;border-radius:8px}
body:not(.preview-mode) button:hover:not(:disabled){background:#edf6f3;color:#096c54}
body:not(.preview-mode) header h1{font-size:16px}
body:not(.preview-mode) .header-tools button{font-size:14px;padding:5px 10px}
.views button[aria-pressed=true],#studioTabs button[aria-pressed=true],#speakerStrip button[aria-pressed=true]{
 background:#e6f6f0;color:#00664c;border-color:#94d4bd;font-weight:600}
body:not(.preview-mode) .workspace{grid-template-rows:minmax(0,var(--top,42%)) minmax(0,1fr);gap:9px}
body:not(.preview-mode) .workspace>.panel:first-child{position:relative;gap:4px 14px}
body:not(.preview-mode) .video-stage{width:var(--video,min(60cqw,max(320px,calc((100cqh - 28px)*var(--media-ratio,1.777778)))))}
body:not(.preview-mode) .video-tools{padding:0 5px}
#studioTabs,.tlHead,.editHead,#speakerStrip,#symbolBar,.filterRow{display:flex;align-items:center;gap:6px}
#studioTabs{position:sticky;top:0;z-index:2;background:white;padding-bottom:5px;flex-wrap:wrap;border-bottom:1px solid #edf0f2;margin-bottom:6px}
body:not(.preview-mode) #studioTabs button{border-color:transparent;padding:4px 10px}
#studioTabs #releaseOpen{margin-left:auto;color:#08765a;border-color:#bae1d5}
body:not(.preview-mode) .video-tools :is(button,input){padding:4px 7px}
body:not(.preview-mode) .video-tools #topicName{width:min(18em,100%)}
body:not(.preview-mode) .video-tools section.editing #topicName{width:min(17em,100%)}
body:not(.preview-mode) #introSettings{margin:0;border:none;padding:0 4px}
#introSettings legend,.video-tools>h2.editing,#speakerShortcutHint{display:none}
body:not(.preview-mode) .video-tools> .toolbar{border-top:1px solid #edf0f2;padding-top:6px;margin-top:6px}
body:not(.preview-mode) :is(#addRange,#applySpeaker:not(:disabled),#export){background:#098362;color:white;border-color:transparent}
body:not(.preview-mode) :is(#addRange,#applySpeaker,#export):hover:not(:disabled){background:#056b50;color:white}
body:not(.preview-mode) #cancelRender:disabled{display:none}
body:not(.preview-mode) [data-tool][hidden],body.preview-mode #symbolBar,body.preview-mode #studioTabs,body.preview-mode #displayOptions{display:none!important}
#displayOptions{display:flex;flex-wrap:wrap;gap:12px;padding:8px 0;align-items:center}
#displayOptions input[type=checkbox]{width:auto}
#captions{display:block}
.cue-panes{height:100%;position:relative;grid-template-columns:minmax(0,var(--list,49%)) minmax(0,1fr);gap:20px}
.cue-pane{min-width:0;container-type:inline-size}
.tlHead,.editHead{font-size:14px;min-height:34px;margin-bottom:4px;flex-wrap:wrap}
.tlHead strong{font-size:16px;white-space:nowrap}
#tlSearch{min-width:70px;flex:1;width:auto;padding:5px 9px;background:#f7f8fa}
#captions :is(.tlHead,.editHead,.bulk-speakers,.cue-navigation,#speakerStrip) button{padding:4px 8px;font-size:13px}
#tlFilters{margin:auto;padding:14px;border:1px solid #e0e6ea;border-radius:12px;box-shadow:0 6px 32px #17263222}
#tlFilters label{display:block;padding:6px}
#tlFilters input{width:auto}
#codexChecks{font-size:13px;margin:0 0 4px;padding:3px 7px;overflow:auto;max-height:30%;flex:none}
#codexChecks:not([open]){border:none;color:#986009;background:#fff7e2}
#codexChecks[data-total="0"]{display:none}
#captions .bulk-speakers{font-size:13px;gap:5px;max-height:18%;padding:2px 0}
.bulk-speakers label{white-space:nowrap}
#bulkUsed,#bulkName{min-width:70px;width:94px;flex:1;font-size:13px}
#cueList{padding:0;scroll-padding:10px}
#cueList .cue-line{padding:2px 4px;border-radius:7px;border-left:3px solid transparent;gap:5px}
#cueList .cue-line:hover{background:#f3f6f8}
#cueList .cue-line:has(.playback-current){background:#eaf4ff;border-color:#4289d1}
#cueList .cue-line:has([aria-pressed=true]){background:#e6f6f0;border-color:#10a37f}
#cueList .cue-row{border:0;background:transparent;color:#202b35;outline:0;padding:4px 0;font-size:15px;line-height:1.45}
#cueList .cue-row:focus-visible{outline:1px solid #58ac98;outline-offset:0}
#cueList .playback-current::before{content:"▶ ";font-size:12px;color:#1972c6}
#cueList .sceneMark{display:inline-block;padding:1px 5px;margin-right:5px;border-radius:5px;font-size:12px;font-weight:600}
#cueList .sceneThumb svg{display:block;width:17px;height:17px}
#cueList .sceneThumb{vertical-align:middle;padding:2px 5px;background:#e7f0ff;color:#2059aa}
#cueList .sceneStar{background:#fff2cd;color:#875004}
#cueList .cue-row.pending::after{content:" 要確認";color:#986009;font-size:12px;font-weight:bold}
#cueList .cue-hide{opacity:0;color:#65717e}
#cueList .cue-line:is(:hover,:focus-within,:has(.cue-hidden)) .cue-hide{opacity:1}
#cueList .cue-insert{height:7px;margin-left:0;position:relative}
#cueList .cue-insert::before{position:absolute;inset:auto 0;background:#edf0f2}
#cueList .cue-insert::after{display:none}
#cueList .cue-insert button{position:relative;opacity:0;pointer-events:none;z-index:1}
#cueList .cue-insert button:first-child{margin-left:auto}
#cueList .cue-insert button:last-child{margin-right:auto}
#cueList .cue-insert:is(:hover,:focus-within,:only-child) button{opacity:1;pointer-events:auto}
#cueList .cue-insert:only-child{height:32px}
.tlIcon{display:inline-block;width:24px;height:24px;vertical-align:middle;border-radius:50%;object-fit:cover;margin-right:6px}
.tlIcon:not(img){width:8px;height:8px;background:#ed9e3c;margin:0 12px 0 4px}
#cueList .cue-meta{font:12px "Segoe UI",sans-serif;font-variant-numeric:tabular-nums;color:#627181;margin-right:7px}
#cueList .cue-name{font-size:13px;font-weight:bold;color:#445568;margin-right:6px}
#cueList .cue-hidden{opacity:.65}
#fieldHome{padding-right:3px;box-sizing:border-box}
.editHead{justify-content:space-between}
#cueLegend{font-weight:bold;color:#25343e;font-size:15px}
#cueFields{border:none;padding:0 1px 5px;font-size:14px;gap:6px 10px}
#cueFields>#speakerBar,#cueFields>details{grid-column:1/-1}
#speakerBar{display:flex;align-items:center;min-width:0;gap:5px}
#speakerStrip{overflow:auto;flex:1;min-width:0;padding:2px}
#speakerStrip button{display:flex;align-items:center;gap:3px}
#speakerStrip kbd{font:12px "Segoe UI";background:#f1f3f6;color:#45535c;padding:1px 5px;border-radius:4px}
#speakerMore{font-size:13px;padding:5px 9px;color:#08765a}
#speakerDetails>summary{display:none}
#speakerDetails:not([open]){display:none}
#speakerStrip:empty::before{content:"話者を登録するとここに表示されます";font-size:12px;color:#65717e}
#cueList .cue-line:has(#inlineCue) .cue-hide{grid-area:1/3}
#cueList .cue-insert:first-child{padding-top:5px}
#cueList .cue-insert:last-child{padding-bottom:5px}
#cueList .cue-line:has([aria-pressed=true])+.cue-insert{background:transparent}
@container(max-width:460px){#captions .tlHead button,#captions .bulk-speakers button{font-size:12px;padding:3px 5px}
#cueList .cue-hide{font-size:0}#cueList .cue-name{font-size:12px}#cueList .cue-row{font-size:14px}}
.detailGrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(190px,100%),1fr));gap:6px;padding:7px;background:#f7f8fa;border-radius:8px}
#cueFields :is(input,select){padding:4px 7px;width:100%;max-width:100%}
#cueFields textarea{width:100%;min-height:3.4em;line-height:1.45;font-size:16px;resize:vertical;padding:6px 9px}
#cueFields textarea:focus{outline:2px solid #79c9b2;outline-offset:0}
#cueFields .cue-time,#cueFields .cue-audition{order:2}
#symbolBar{flex:none;font-size:12px;color:#596574;gap:16px;flex-wrap:wrap;padding:1px 5px}
#symbolBar button{margin-left:auto;padding:1px 7px;border:0;background:none;color:#526575;font:inherit}
#saveState{color:#08765a}
.grip{position:absolute;z-index:4;touch-action:none;border-radius:6px;cursor:col-resize;width:10px;inset:0 auto 0 -12px;display:grid;place-items:center}
.grip::after{content:"";height:34px;width:3px;border-radius:5px;background:#cdd5db}
.grip:hover,.grip:focus-visible{background:#d1f2e8}
#heightGrip{cursor:row-resize;inset:auto 0 -10px;width:auto;height:10px}
#heightGrip::after{width:42px;height:3px}
#listGrip{left:calc(var(--list,49%) + 5px)}
#videoGrip{grid-area:1/2/3/3}
@media(max-width:920px){
 body:not(.preview-mode){padding:4px}
 body:not(.preview-mode) header label{font-size:0}
 body:not(.preview-mode) header select{font-size:12px!important}
 body:not(.preview-mode) .header-tools button{padding:3px 5px;font-size:12px}
 #symbolBar{gap:6px}
}
</style>
"""

SCRIPT = r"""

function refreshTimelineIcons(){
 for(const node of el('cueList').querySelectorAll('.cue-row')){
  const row=track.rows[node.dataset.index];
  node.querySelector('.tlIcon')?.replaceWith(tlIcon(row.speaker));
 }
}
function tlMatches(row){
 const term=el('tlSearch')?.value.trim().toLowerCase();
 return !term||[row.ja,row.en,row.speaker].some(value=>value?.toLowerCase().includes(term));
}
function tlIcon(name){
 const data=name&&track.icons[name],icon=document.createElement(data?'img':'span');
 icon.className='tlIcon';
 if(data){icon.alt='';icon.src='data:image/png;base64,'+data;icon.loading='lazy'}
 return icon;
}
function labelTL(button,row,i){
 const span=(cls,text)=>{const node=document.createElement('span');node.className=cls;node.textContent=text;return node};
 const marks=[];
 if(row.thumbnailAt!=null){
  const badge=span('sceneMark sceneThumb','');
  badge.title='サムネ参照シーン '+fmt(row.thumbnailAt);
  badge.setAttribute('role','img');badge.setAttribute('aria-label',badge.title);
  badge.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round">'+
   '<path d="M3 7h4l2-3h6l2 3h4a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V8a1 1 0 0 1 1-1Z"/><circle cx="12" cy="13" r="4"/></svg>';
  marks.push(badge);
 }
 if(row.highlight)marks.push(span('sceneMark sceneStar','★ 注目'));
 button.replaceChildren(span('cue-meta',(i+1)+'  '+fmt(row.start)),...marks,tlIcon(row.speaker),
  span('cue-name',(row.hidden?'非表示 ':'')+(row.commentary_only?'解説 ': '')+(row.speaker||'')),
  span('cue-copy',row.ja||row.en));
 button.title=cueLabel(row,i);
 button.classList.toggle('pending',!!window.pendingTL?.has(row));
}
function updateStudioCounts(){
 if(!el('tlCount'))return;
 const rows=track.rows;
 el('tlCount').textContent='TL '+rows.filter(visibleCue).length+' / '+rows.length;
 el('filterToggle').textContent=el('tlFilters').querySelector('input:checked')?'絞り込み中':'絞り込み';
 el('tlStats').textContent='話者未設定 '+rows.filter(r=>!r.speaker&&!r.commentary_only).length+
  ' 件　　要確認 '+(window.pendingCount||0)+' 件　　非表示 '+rows.filter(r=>r.hidden).length+' 件';
}
function markSpeaker(){
 for(const chip of el('speakerStrip')?.children||[]){
  chip.setAttribute('aria-pressed',String(chip.dataset.name===track.rows[cueIndex]?.speaker));
 }
}
function renderSpeakers(names){
 const strip=el('speakerStrip');if(!strip)return;
 const left=strip.scrollLeft;strip.replaceChildren();
 names.forEach((name,i)=>{
  const chip=document.createElement('button');chip.type='button';chip.dataset.name=name;
  chip.append(tlIcon(name),name);
  if(i<9){const key=document.createElement('kbd');key.textContent=i+1;chip.append(key)}
  chip.onclick=()=>applySingleSpeaker(name,'話者');
  strip.append(chip);
 });
 strip.scrollLeft=left;markSpeaker();
}
function setupStudio(){
 const tools=document.querySelector('.video-tools'),panel=tools.parentElement;
 const display=document.querySelector('#captions>.control-row'),fields=el('cueFields');
 const bulk=document.querySelector('.bulk-speakers'),pane=bulk.parentElement;
 tools.insertAdjacentHTML('afterbegin','<nav id="studioTabs" class="editing" aria-label="編集設定">'+
  '<button id="topicTab">トピック</button><button id="introTab">イントロ</button><button id="styleTab">字幕設定</button></nav>');
 const tabs=el('studioTabs');
 const rangeActions=document.createElement('div');rangeActions.className='rangeActions';
 el('range').before(rangeActions);rangeActions.append(el('range'),el('addRange'));
 const groups={topic:[tools.querySelector('.control-row'),tools.querySelector('section.editing'),el('summary')],
  intro:[el('introSettings')],style:[display]};
 display.id='displayOptions';el('introSettings').after(display);
 function show(key){
  for(const [id,nodes] of Object.entries(groups)){
   el(id+'Tab').setAttribute('aria-pressed',String(key===id));
   for(const node of nodes){node.dataset.tool=id;node.hidden=key!==id}
  }
  tools.scrollTop=0;
 }
 for(const key in groups)el(key+'Tab').onclick=()=>show(key);
 show('topic');
 const release=el('releaseOpen'),original=release.parentElement;
 function placeRelease(){
  if(document.body.classList.contains('preview-mode'))original.insertBefore(release,el('export'));
  else tabs.append(release);
 }
 placeRelease();new MutationObserver(placeRelease).observe(document.body,{attributes:true,attributeFilter:['class']});
 pane.insertAdjacentHTML('afterbegin','<div class="tlHead"><strong id="tlCount"></strong>'+
  '<input type="search" id="tlSearch" placeholder="字幕・話者を検索" aria-label="字幕・話者を検索">'+
  '<button id="filterToggle" popovertarget="tlFilters">絞り込み</button><div id="tlFilters" popover></div></div>');
 const filters=el('tlFilters');
 for(const id of ['hideHiddenTL','unassignedOnly','thumbnailOnly','highlightOnly'])filters.append(el(id).parentElement);
 el('translateEnglish').title='チェックしたTLとイントロの空欄を英語化';
 document.querySelector('.tlHead').append(el('translateEnglish'));
 let searchTimer;
 function search(){
  clearTimeout(searchTimer);
  searchTimer=setTimeout(()=>{refreshCueList();el('cueList').scrollTop=0},150);
 }
 el('tlSearch').oninput=e=>{if(!e.isComposing)search()};
 el('tlSearch').oncompositionend=search;
 fields.insertAdjacentHTML('beforebegin','<div class="editHead"></div>');
 const head=document.querySelector('.editHead');
 head.append(el('cueLegend'),document.querySelector('.cue-navigation'));
 fields.setAttribute('aria-labelledby','cueLegend');
 fields.insertAdjacentHTML('afterbegin','<div id="speakerBar"><div id="speakerStrip"></div>'+
  '<button id="speakerMore" aria-expanded="false">＋ 話者設定</button></div>'+
  '<details id="speakerDetails"><summary>話者設定</summary><div class="detailGrid"></div></details>');
 for(const id of ['speaker','usedSpeaker','speakerPosition','iconFile'])document.querySelector('.detailGrid').append(el(id).parentElement);
 el('speakerMore').onclick=()=>{
  const details=el('speakerDetails');details.open=!details.open;
  el('speakerMore').setAttribute('aria-expanded',String(details.open));
  if(details.open)el('speaker').focus();
 };
 el('speakerDetails').open=!currentSpeakerOrder().length;
 el('speakerMore').setAttribute('aria-expanded',String(el('speakerDetails').open));
 const workspace=document.querySelector('.workspace');
 workspace.insertAdjacentHTML('afterend','<footer class="editing" id="symbolBar"><span id="saveState"></span>'+
  '<span id="tlStats"></span><button id="resetPanels">配置をリセット</button></footer>');
 el('saveState').textContent=revision?'✓ 保存済み':'自動保存';
 const panes=document.querySelector('.cue-panes');
 window.studioLayout={...initial.studioLayout};
 function draw(){
  for(const key of ['top','video','list']){
   const value=window.studioLayout[key];
   if(value)workspace.style.setProperty('--'+key,value+(key==='video'?'cqw':'%'));
   else workspace.style.removeProperty('--'+key);
  }
 }
 function grip(parent,id,key,base,min,max){
  const handle=document.createElement('div');handle.className='grip editing';handle.id=id;
  handle.title='ドラッグでサイズ変更・ダブルクリックで戻す';parent.append(handle);
  handle.onpointerdown=e=>{if(e.button===0){e.preventDefault();handle.setPointerCapture(e.pointerId)}};
  handle.onpointermove=e=>{
   if(!handle.hasPointerCapture(e.pointerId))return;
   const r=base.getBoundingClientRect();
   const fraction=key==='top'?(e.clientY-r.top)/r.height:(e.clientX-r.left)/r.width;
   window.studioLayout[key]=Math.round(Math.min(max,Math.max(min,fraction*100)));draw();
  };
  handle.onlostpointercapture=()=>saveDraft();
  handle.ondblclick=()=>{delete window.studioLayout[key];draw();saveDraft()};
 }
 grip(panel,'heightGrip','top',workspace,25,68);grip(panel,'videoGrip','video',panel,28,68);
 grip(panes,'listGrip','list',panes,30,68);
 el('resetPanels').onclick=()=>{window.studioLayout={};draw();saveDraft()};
 draw();refreshCueList();
}
setupStudio();
"""
