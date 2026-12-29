"""Lite's range picker. Reuse the preview player's ranges, drafts and export queue."""
from clip_downloader.timeline import WAVEFORM

HTML = r"""
<style>
body{max-width:1800px;padding:0 12px;margin:8px auto;background:#f2f6f6;font-size:14px;color:#203739}
body>p:last-of-type{display:none}
header h1{margin:5px 0}#draft:not(:empty){padding:5px;color:#a63126}
.workspace{display:grid;grid-template-columns:minmax(0,1fr) minmax(300px,31%);align-items:stretch;gap:10px}
.workspace>.panel,.cutCard{background:white;border:1px solid #d4e0df;border-radius:12px;padding:10px;min-width:0}
.workspace>.panel{display:flex;flex-direction:column;gap:7px;min-height:0}
.video-stage{min-height:0;flex:1;display:flex;background:#10191c;border-radius:9px;overflow:hidden}
#monitor{flex:1;min-width:0;min-height:0;position:relative}
#video{position:absolute;inset:0;object-fit:contain;height:100%;max-height:none}
.transport,.panel>.toolbar,.cutRow,.cutHead,.cutActions{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:0}
.transport{justify-content:center}#clock,#clipLength,#cutScale{font:600 14px Consolas,monospace;color:#006657}
.panel>.toolbar{justify-content:space-between;font-size:12px}
button,input,select{font-size:13px;padding:5px 8px;border-radius:7px}
button:not(:disabled):hover{background:#e5f3ef;border-color:#71a99d}
#export,#addRange{background:#086956;color:white;font-weight:600;border-color:#086956;padding:8px 14px}
#export:hover,#addRange:hover{background:#075343}
#rangeList{display:flex;flex-direction:column;min-height:0;gap:7px;overflow:auto}
.cutHead{justify-content:space-between}.cutHead strong{font-size:16px}
#candidateCount{background:#e2f1ed;color:#076652;padding:3px 9px;border-radius:12px}
#rangeList section{display:contents}
#rangeList label{font-size:12px;color:#476360}#topicTitle{width:100%!important;margin-top:4px}
#ranges{margin:0;padding:0;flex:1;min-height:82px;overflow:auto;scrollbar-gutter:stable}
#ranges li{display:grid;grid-template-columns:1fr auto auto auto;gap:4px;padding:7px;border:1px solid #dae4e2;border-radius:9px}
#ranges li.active{background:#e7f6ef;border-color:#268b76}
#ranges li{grid-template-columns:24px 78px minmax(0,1fr);gap:4px;padding:6px;align-items:center}
#ranges li .pick{grid-column:1;grid-row:1/3;width:17px;height:17px;accent-color:#067660;cursor:pointer}
#ranges li .frame{grid-column:2;grid-row:1/3;width:78px;height:47px;object-fit:contain;background:#142323;border-radius:5px;cursor:grab}
#ranges li .range-title{grid-column:3;grid-row:2;width:100%;min-width:0;padding:4px 6px}
#ranges li .stamp{grid-column:3;grid-row:1;min-width:0;padding:2px;text-align:left;border:none;background:none;font-variant-numeric:tabular-nums;color:#085949;font-weight:600}
#ranges li .rowTools{grid-column:1/-1;display:flex;align-items:center;gap:4px}
#ranges li .rowTools span{flex:1;font:12px Consolas,monospace}
#ranges li.dropBefore{box-shadow:inset 0 3px #09816b}#ranges li.dropAfter{box-shadow:inset 0 -3px #09816b}
#ranges li.excluded{background:#f6f7f8;color:#616a6e}
#ranges li.excluded.active{border-color:#268b76}
#rangeList .cutHead button{padding:4px 7px;font-size:12px}
#cutActions label{font-size:12px;color:#455b58}
#cutActions select{padding:6px 4px}
#cutParts .excluded{background:#a9b6ba}
#rangeKeys{font-size:12px;color:#476360}
#ranges li button{font-size:12px;padding:4px 7px}
#ranges:empty:before{content:"波形をドラッグして候補を追加。再生中は B で直前30秒を保存できます。";display:block;padding:14px;background:#f3f7f7;border-radius:8px;line-height:1.7;color:#526c6b}
#applySavedTitles{font-size:12px}#cutTimeline{margin-top:9px}
.cutRow{font-size:12px;color:#486662;gap:8px}#timelineInfo{flex:1}
#cutOverview,#cutWave{position:relative;touch-action:none;overflow:hidden;user-select:none;cursor:crosshair;border-radius:5px}
#cutOverview{height:23px;margin:6px 0;background:#e1eae9;cursor:pointer}
#cutOverview .part,#cutView,#cutBand,.playMark,.cutGrip{position:absolute;top:0;bottom:0}
#cutOverview .part{background:#83c4af;top:5px;bottom:5px;min-width:3px;border-radius:2px}
#cutOverview .active{background:#006956}
#cutView{box-sizing:border-box;border:2px solid #176783;background:#4392b023;min-width:3px}
#cutWave{height:clamp(66px,11vh,116px);background:#f2f7fa}
#cutAudio{width:100%;height:100%;display:block}
#cutBand{background:#0c977f25;border-block:1px solid #218a76;cursor:grab}
#cutBand:hover,#cutWave.moving #cutBand{background:#0c977f40}
#cutWave.moving,#cutWave.moving *{cursor:grabbing}
.cutGrip{width:13px;transform:translateX(-50%);cursor:ew-resize;background:#007962;border-radius:4px;display:grid;place-items:center;color:white}
.cutGrip[hidden]{display:none}
#cutWave.narrow #cutStart{bottom:65%}#cutWave.narrow #cutEnd{top:65%}.cutGrip::before{content:"Ⅱ";font-size:11px}
.playMark{width:2px;background:#ea673b;pointer-events:none}
#cutPlayback{display:flex;gap:5px;align-items:center;flex-wrap:wrap}
#cutPlayback button,#videoStart{display:inline-flex;align-items:center;justify-content:center;gap:6px;
 color:#154f89;background:#edf5ff;border:1px solid #9abfe5;font-weight:600}
#cutPlayback button{min-height:37px;padding:6px 10px}
#cutPlayback #range{color:white;background:#155ab0;border-color:#155ab0;font-size:14px}
#cutPlayback #range:hover:not(:disabled){background:#10468b}
#cutPlayback #rangeStart:hover:not(:disabled),#videoStart:hover:not(:disabled){background:#d6eaff}
#cutPlayback svg,#videoStart svg{width:15px;height:15px;fill:currentColor}
#cutTools{margin:9px 0 0;gap:6px;flex-wrap:wrap}
.time-field{gap:4px}.time-field input{font:14px Consolas,monospace;width:104px}
#clipLength{margin-right:auto}.cutActions{margin-top:8px;border-top:1px solid #dee9e7;padding-top:8px}
#summary{flex:1;margin:0;font-size:13px;color:#365550}#status{margin:5px;min-height:1em;font-size:13px}
@media(max-width:880px){.panel>.toolbar span{display:none}.workspace{grid-template-columns:minmax(0,1fr) 290px}}
@media(max-width:660px){.workspace{grid-template-columns:1fr;height:auto!important}.video-stage{min-height:235px}#rangeList{max-height:290px}}
</style>
<aside id="rangeList" class="cutCard">
 <div class="cutHead"><strong>クリップ候補</strong><span id="candidateCount"></span>
  <button id="selectAllCuts">全選択</button><button id="undoCut" disabled title="Ctrl＋Z">元に戻す</button></div>
</aside>
<section id="cutTimeline" class="cutCard" aria-label="範囲選択">
 <div class="cutRow"><strong>全体</strong><span id="totalTime"></span><span id="timelineInfo"></span>
 <button id="cutCenter">再生位置へ</button><button id="cutOut" aria-label="波形を縮小">−</button>
 <span id="cutScale"></span><button id="cutIn" aria-label="波形を拡大">＋</button></div>
 <div id="cutOverview" title="クリックまたはドラッグして移動"><div id="cutParts"></div><div id="cutView"></div><i class="playMark"></i></div>
 <div id="cutWave" tabindex="-1" title="クリックで移動 · ドラッグで区間選択 · 両端で調整 · Escで取り消し">
  <canvas id="cutAudio" aria-label="音声波形"></canvas><div id="cutBand" title="ドラッグで長さを保って移動 · Shift＋ドラッグで新規選択" hidden></div>
  <i class="playMark"></i><span id="cutStart" class="cutGrip" hidden title="開始を調整"></span>
  <span id="cutEnd" class="cutGrip" hidden title="終了を調整"></span>
 </div>
 <div id="cutPlayback" role="group" aria-label="選択区間の再生操作">
  <button id="rangeStart" title="再生を止めて、波形で選択した開始時刻に戻ります">
   <svg aria-hidden="true" viewBox="0 0 16 16"><path d="M1 2h2v12H1zM14 2v12L4 8z"/></svg>区間の先頭へ</button>
 </div>
 <button id="videoStart" title="再生を止めて、元動画の0秒に戻ります">
  <svg aria-hidden="true" viewBox="0 0 16 16"><path d="M0 2h2v12H0zM9 2v12L2 8zM16 2v12L9 8z"/></svg>動画の先頭へ</button>
 <div id="cutActions" class="cutActions">
  <label>出力形式 <select id="exportMode"><option value="join">結合MP4</option><option value="split">個別MP4</option></select></label>
  <label>書き出し後 <select id="afterExport"><option value="none">MP4のみ</option><option value="transcribe">日本語文字起こし</option>
   <option value="review">文字起こし＋AI補正</option></select></label>
 </div>
</section>
"""

SCRIPT = r"""
;(()=>{
 const workspace=document.querySelector('.workspace'),tools=document.querySelector('.video-tools');
 const list=el('rangeList'),overview=el('cutOverview'),wave=el('cutWave'),canvas=el('cutAudio');
 const waveHint='内側で移動 · 両端で調整 · 外側で新規選択';
 const fields=tools.querySelector('.time-fields');
 workspace.append(list);
 list.append(topicTitle.parentElement,topicName,el('ranges'),el('applySavedTitles'));
 const keys=el('captureReview').nextElementSibling;
 keys.id='rangeKeys';keys.textContent='I 開始 · O 終了 · Enter 追加 · B 直前30秒';
 keys.title='Space 再生／停止 · ← → 1秒 · Shift＋← → 10秒 · Ctrl＋← → 拡大縮小 · Delete 削除 · Ctrl＋Z 元に戻す';
 el('markStart').textContent='ここから I';el('markEnd').textContent='ここまで O';
 fields.id='cutTools';
 fields.insertBefore(Object.assign(document.createElement('span'),{id:'clipLength'}),el('range'));
 fields.append(el('updateRange'));
 el('cutActions').before(fields);
 el('cutActions').append(el('summary'),el('previewProgress'),go);
 tools.remove();
 el('addRange').textContent='候補に追加';
 el('updateRange').textContent='選択候補を更新';
 const playRange=el('range');
 playRange.before(el('cutPlayback'));
 el('cutPlayback').append(playRange);
 playRange.innerHTML='<svg aria-hidden="true" viewBox="0 0 16 16"><path d="M3 1v14l12-7z"/></svg>選択区間を再生';
 playRange.title='開始時刻から再生し、終了時刻で自動停止します';
 el('back').before(el('videoStart'));
 el('videoStart').onclick=()=>{if(available()){seek(0);show(0)}};
 el('rangeStart').onclick=()=>{
  if(!available())return;
  const [start]=bounds();
  seek(start);show(start-span()*.1);
 };
 function fit(){
  const ratio=workspace.getBoundingClientRect().width/workspace.offsetWidth;
  workspace.style.height=Math.max(288,(innerHeight-workspace.getBoundingClientRect().top-
   el('cutTimeline').getBoundingClientRect().height-48)/ratio)+'px';
 }
 new ResizeObserver(fit).observe(el('cutTimeline'));
 window.addEventListener('resize',fit);
 zoom.addEventListener('change',()=>requestAnimationFrame(fit));
 fit();
""" + WAVEFORM + r"""
 // Show both handles of a new 30-second selection on long videos.
 let firstView=true;
 const pct=x=>100*x+'%';
 const relative=(event,node)=>{
  const r=node.getBoundingClientRect();
  return clamp((event.clientX-r.left)/r.width,0,1);
 };
 function drawRange(){
  if(!available())return;
  let a=0,b=0;
  try{[a,b]=bounds()}catch{}
  const left=fraction(a),right=fraction(b),valid=b>a;
  const band=el('cutBand');
  wave.classList.toggle('narrow',(right-left)*wave.clientWidth<25);
  band.hidden=!valid||right<=0||left>=1;
  band.style.left=pct(clamp(left,0,1));band.style.right=pct(clamp(1-right,0,1));
  for(const [id,x] of [['cutStart',left],['cutEnd',right]]){
   const grip=el(id);
   grip.hidden=!valid||x<0||x>1;
   grip.style.left='clamp(6px,'+pct(x)+',100% - 6px)';
  }
  el('clipLength').textContent=valid?fmt(b-a):'時刻を確認';
  el('clipLength').title='選択時間';
  playRange.disabled=el('rangeStart').disabled=!valid;
  el('updateRange').disabled=selected<0||!valid;
 }
 function cursor(){
  const x=fraction(v.currentTime);
  const line=wave.querySelector('.playMark');
  line.hidden=x<0||x>1;line.style.left=pct(x);
  overview.querySelector('.playMark').style.left=pct(v.currentTime/v.duration);
 }
 function show(start){
  if(!available())return;
  while(level>0&&levels[level-1]>=v.duration)level--;
  origin=clamp(start,0,v.duration-span());
  el('cutScale').textContent=Number(span().toFixed(1))+'秒';
  el('cutIn').disabled=level===0;
  el('cutOut').disabled=level===levels.length-1||span()>=v.duration;
  el('cutView').style.left=pct(origin/v.duration);
  el('cutView').style.width=pct(span()/v.duration);
  paintAudio();drawRange();cursor();
 }
 function follow(){
  if(!available()||drag)return;
  const x=fraction(v.currentTime);
  if(x<0||x>1)show(v.currentTime-span()*.25);
  else cursor();
 }
 const excluded=new WeakSet(),undoStack=[];
 let busy=false,sorting=-1;
 const flags=()=>ranges.map(pair=>!excluded.has(pair));
 const include=(pair,checked)=>checked?excluded.delete(pair):excluded.add(pair);
 ranges.forEach((pair,i)=>include(pair,initial.included?.[i]!==false));
 window.rangeOutputState=()=>({included:flags()});
 function snapshot(){
  return JSON.stringify({ranges,titles,selected,included:flags(),start:s.value,end:e.value,name:topicName.value});
 }
 function remember(state=snapshot()){
  if(undoStack.at(-1)!==state)undoStack.push(state);
  if(undoStack.length>60)undoStack.shift();
  el('undoCut').disabled=false;
 }
 function undo(){
  let prev=undoStack.pop();
  if(prev===snapshot())prev=undoStack.pop();
  el('undoCut').disabled=!undoStack.length;
  if(!prev)return;
  const data=JSON.parse(prev);
  v.pause();stopAt=null;
  ranges.splice(0,ranges.length,...data.ranges);titles.splice(0,titles.length,...data.titles);
  ranges.forEach((pair,i)=>include(pair,data.included[i]));
  selected=data.selected;topicName.value=data.name;s.value=data.start;e.value=data.end;
  renderRanges();status.textContent='前の状態に戻しました。';
 }
 el('undoCut').onclick=undo;
 for(const id of ['markStart','markEnd','addRange','captureReview']){
  el(id).addEventListener('click',()=>remember(),true);
 }
 el('updateRange').onclick=()=>{
  if(selected<0)return;
  try{
   const pair=bounds();remember();
   include(pair,!excluded.has(ranges[selected]));ranges[selected]=pair;
   renderRanges();status.textContent='候補を更新しました。';
  }catch(err){status.textContent=err.message}
 };
 function choose(i,play=false){
  const [a,b]=ranges[i];
  selected=i;s.value=fmt(a);e.value=fmt(b);topicName.value=titles[i]||'';
  seek(a);drawRange();cursor();saveDraft();
  Array.from(el('ranges').children).forEach((row,k)=>row.classList.toggle('active',k===i));
  Array.from(el('cutParts').children).forEach((part,k)=>part.classList.toggle('active',k===i));
  if(play)playRange.click();
 }
 function remove(i){
  if(i<0||i>=ranges.length)return;
  remember();ranges.splice(i,1);titles.splice(i,1);
  if(selected===i){selected=-1;topicName.value=''}
  else if(selected>i)selected--;
  renderRanges();status.textContent='一覧から削除しました。Ctrl＋Z で元に戻せます。';
 }
 function reorder(from,to){
  if(from<0||to<0||to>=ranges.length||from===to)return;
  remember();
  for(const items of [ranges,titles])items.splice(to,0,items.splice(from,1)[0]);
  selectRange(to);
 }
 function refreshOutput(){
  const enabled=flags(),count=enabled.filter(Boolean).length;
  const sum=ranges.reduce((n,[a,b],i)=>n+(enabled[i]?b-a:0),0);
  el('candidateCount').textContent=count+' / '+ranges.length+' 件';
  el('selectAllCuts').textContent=count===ranges.length&&count?'全解除':'全選択';
  el('selectAllCuts').disabled=!ranges.length;
  el('summary').textContent=ranges.length?'出力 '+count+'件 · 合計 '+fmt(sum):'開始・終了の1区間を出力';
  go.disabled=busy||!!ranges.length&&!count;
  const split=el('exportMode').value==='split';
  go.textContent=busy?'受付中…':count>1?(split?count+'本に分けて出力':'結合してMP4出力'):'MP4を書き出す';
  Array.from(el('ranges').children).forEach((row,i)=>{
   row.classList.toggle('excluded',!enabled[i]);row.querySelector('.pick').checked=enabled[i];
  });
  Array.from(el('cutParts').children).forEach((part,i)=>part.classList.toggle('excluded',!enabled[i]));
 }
 el('selectAllCuts').onclick=()=>{
  remember();const check=flags().includes(false);
  ranges.forEach(pair=>include(pair,check));refreshOutput();saveDraft();
 };
 el('exportMode').onchange=refreshOutput;
 function decorate(row,i){
  if(row.querySelector('.pick'))return;
  const [a,b]=ranges[i],pair=ranges[i];
  const [stamp,name,end,up,down,del]=row.children;
  const check=document.createElement('input');
  check.type='checkbox';check.className='pick';check.setAttribute('aria-label','候補 '+(i+1)+' を出力');
  check.onchange=()=>{remember();include(pair,check.checked);refreshOutput();saveDraft()};
  const img=document.createElement('img');
  img.className='frame';img.alt='候補 '+(i+1);img.loading='lazy';img.draggable=true;
  img.src='candidate/'+Math.floor((a+Math.min(1,(b-a)/2))*1000);
  img.title='ドラッグで並べ替え · ダブルクリックで区間再生';
  img.ondragstart=event=>{
   // Keep WebView2's default image-drag suppression away from this local reorder.
   event.stopPropagation();
   sorting=i;event.dataTransfer.effectAllowed='move';event.dataTransfer.setData('text/plain',String(i+1));
  };
  img.ondragend=()=>{sorting=-1;clearDrops()};
  row.ondragover=event=>{
   if(sorting<0)return;
   event.preventDefault();clearDrops();
   row.classList.add(sorting<i?'dropAfter':'dropBefore');
  };
  row.ondrop=event=>{
   if(sorting<0)return;
   event.preventDefault();const from=sorting;sorting=-1;clearDrops();reorder(from,i);
  };
  stamp.className='stamp';stamp.textContent=(i+1)+'. '+fmt(a)+' – '+fmt(b);
  stamp.title=img.title;stamp.draggable=true;stamp.ondragstart=img.ondragstart;stamp.ondragend=img.ondragend;
  stamp.onclick=img.onclick=()=>choose(i);
  row.ondblclick=event=>{if(!event.target.closest('input,.rowTools'))choose(i,true)};
  name.onfocus=()=>{const state=snapshot();name.onchange=()=>remember(state)};
  up.onclick=()=>reorder(i,i-1);down.onclick=()=>reorder(i,i+1);del.onclick=()=>remove(i);
  const actions=document.createElement('div');actions.className='rowTools';
  const duration=document.createElement('span');duration.textContent=fmt(b-a);
  actions.append(duration,end,up,down,del);
  row.replaceChildren(check,img,stamp,name,actions);
 }
 function clearDrops(){
  for(const row of el('ranges').children)row.classList.remove('dropBefore','dropAfter');
 }
 window.addEventListener('keydown',event=>{
  if(event.isComposing||event.altKey||event.metaKey||event.defaultPrevented||drag||
     event.target.closest?.('input,select,textarea,[contenteditable]')||document.querySelector('dialog[open]'))return;
  const key=event.code&&event.code!=='Unidentified'?event.code:
   (/^[a-z]$/i.test(event.key)?'Key'+event.key.toUpperCase():event.key);
  if(event.ctrlKey){
   if(key==='KeyZ'&&!event.shiftKey&&!event.repeat){event.preventDefault();undo()}
   return;
  }
  if(key==='ArrowLeft'||key==='ArrowRight'){
   if(available()){event.preventDefault();seek(v.currentTime+(key==='ArrowLeft'?-1:1)*(event.shiftKey?10:1));follow()}
   return;
  }
  if(event.repeat&&['Enter','NumpadEnter','Delete','KeyB'].includes(key)){event.preventDefault();return}
  if(event.shiftKey||event.repeat)return;
  if(key==='KeyB'){event.preventDefault();event.stopPropagation();el('captureReview').click();return}
  const target={KeyI:'markStart',KeyO:'markEnd',Enter:'addRange',NumpadEnter:'addRange'}[key];
  if(key==='Delete'){event.preventDefault();remove(selected)}
  if(target){event.preventDefault();el(target).click()}
 },true);
 go.onclick=async()=>{
  if(busy)return;
  const checked=ranges.map((pair,i)=>({pair,name:titles[i]})).filter(x=>!excluded.has(x.pair));
  try{
   if(!ranges.length)checked.push({pair:bounds(),name:''});
   if(!checked.length)throw Error('出力する候補にチェックを入れてください。');
   const split=el('exportMode').value==='split',afterExport=el('afterExport').value;
   if(afterExport==='review'&&!confirm('書き出したMP4を文字起こしし、字幕テキストをCodexに送って日本語を補正します。続けますか？'))return;
   if(!saveDraft())return;
   busy=true;refreshOutput();status.textContent='書き出しを受け付けています…';
   const response=await fetch('clip',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({ranges:checked.map(x=>x.pair),rangeTitles:checked.map(x=>x.name),
     topicTitle:topicTitle.value,split,afterExport})});
   const result=await response.json();
   if(!response.ok)throw Error(result.error);
   const ids=result.ids||[result.id];
   const pending=new Set(ids);let failures=0,reason='';
   for(let tries=0;pending.size&&tries<50;tries++){
    await new Promise(resolve=>setTimeout(resolve,300));
    for(const id of [...pending].slice(0,10)){
     const receipt=await (await fetch('result/'+id)).json();
     if(receipt.error){reason=receipt.error;failures++}
     if(receipt.done||receipt.error)pending.delete(id);
    }
   }
   const accepted=ids.length-pending.size-failures;
   status.textContent=accepted+'件受付 · 「全編DL・出力」で進捗を確認できます。'+
    (afterExport==='none'?'':'完了後は「日本語文字起こし」で進捗を確認できます。')+
    (failures?' 受付失敗 '+failures+'件 '+reason:'')+(pending.size?' 受付確認中 '+pending.size+'件':'');
  }catch(err){status.textContent=err.message}
  finally{busy=false;refreshOutput()}
 };
 window.refreshClipRanges=()=>{
  const rows=el('ranges').children;
  for(let i=0;i<rows.length;i++){
   rows[i].classList.toggle('active',i===selected);
   decorate(rows[i],i);
  }
  if(rows[selected]&&available()){
   const box=el('ranges'),r=rows[selected].getBoundingClientRect(),p=box.getBoundingClientRect();
   if(r.top<p.top||r.bottom>p.bottom)rows[selected].scrollIntoView({block:'nearest'});
  }
  if(!available()){refreshOutput();return}
  el('cutParts').replaceChildren(...ranges.map(([a,b],i)=>{
   const part=document.createElement('div');
   part.className='part'+(i===selected?' active':'');
   part.style.left=pct(a/v.duration);part.style.width=pct((b-a)/v.duration);
   return part;
  }));
  refreshOutput();drawRange();follow();
 };
 function init(){
  if(!available())return;
  if(firstView){
   firstView=false;
   if(!revision&&v.duration>20)level=3;
  }
  el('totalTime').textContent=fmt(v.duration);
  show(v.currentTime-span()*.25);window.refreshClipRanges();
 }
 onVideo('loadedmetadata',init);onVideo('timeupdate',follow);onVideo('seeked',follow);
 new ResizeObserver(()=>show(origin)).observe(canvas);
 for(const field of [s,e])field.addEventListener('input',drawRange);
 for(const id of ['markStart','markEnd'])el(id).addEventListener('click',drawRange);
 function zoomBy(delta,anchor=clamp(fraction(v.currentTime),0,1)){
  if(!available()||drag||delta>0&&span()>=v.duration)return;
  const t=origin+anchor*span();
  level=clamp(level+delta,0,levels.length-1);
  show(t-anchor*span());
 }
 el('cutCenter').onclick=()=>show(v.currentTime-span()/2);
 el('cutIn').onclick=()=>zoomBy(-1);
 el('cutOut').onclick=()=>zoomBy(1);
 document.addEventListener('keydown',event=>{
  if(event.key==='Escape'&&drag){finish(false);return}
  if(event.ctrlKey&&!event.shiftKey&&!event.metaKey&&!event.altKey&&!event.isComposing&&
     ['ArrowLeft','ArrowRight'].includes(event.key)&&!event.target.closest?.('input,textarea,select,[contenteditable]')&&
     !document.querySelector('dialog[open]')){
   event.preventDefault();zoomBy(event.key==='ArrowRight'?-1:1);
  }
 });
 function seek(t){
  stopAt=null;v.pause();v.currentTime=clamp(t,0,v.duration);
 }
 let sum=0,last=-Infinity;
 wave.addEventListener('wheel',event=>{
  if(!available()||event.altKey||event.metaKey)return;
  event.preventDefault();
  if(drag)return;
  const unit=event.deltaMode===1?16:event.deltaMode===2?100:1;
  if(event.ctrlKey){
   const delta=event.deltaY*unit;
   if(event.timeStamp-last>200||sum*delta<0)sum=0;
   sum+=delta;last=event.timeStamp;
   if(Math.abs(sum)>=24){zoomBy(Math.sign(sum),relative(event,wave));sum=0}
  }else{
   const dx=Math.abs(event.deltaX)>Math.abs(event.deltaY)?event.deltaX/wave.getBoundingClientRect().width:event.deltaY/2000;
   seek(v.currentTime+dx*span()*unit);follow();
  }
 },{passive:false});
 function scrub(event){
  const time=relative(event,overview)*v.duration;
  seek(time);show(time-span()/2);
 }
 overview.onpointerdown=event=>{
  if(!available()||drag||event.button!==0)return;
  overview.setPointerCapture(event.pointerId);scrub(event);
 };
 overview.onpointermove=event=>{if(overview.hasPointerCapture(event.pointerId))scrub(event)};
 wave.onpointerdown=event=>{
  if(event.button!==0||drag||!available())return;
  event.preventDefault();wave.focus({preventScroll:true});v.pause();stopAt=null;
  wave.setPointerCapture(event.pointerId);
  const mode=event.shiftKey?'new':({cutStart:'start',cutEnd:'end',cutBand:'move'}[event.target.id]||'new');
  wave.classList.toggle('moving',mode==='move');
  drag={before:snapshot(),id:event.pointerId,mode,x:event.clientX,at:origin+relative(event,wave)*span(),
        start:s.value,end:e.value,moved:false};
 };
 function update(event){
  if(!drag||event.pointerId!==drag.id)return;
  if(!drag.moved&&Math.abs(event.clientX-drag.x)<3)return;
  drag.moved=true;
  const t=origin+relative(event,wave)*span();
  let a=Math.min(drag.at,t),b=Math.max(drag.at,t);
  if(drag.mode==='move'){
   // Clamp a single displacement, always measured from pointer-down, in tenths.
   const start=Math.round(parse(drag.start)*10),end=Math.round(parse(drag.end)*10);
   const delta=clamp(Math.round((t-drag.at)*10),-start,Math.round(v.duration*10)-end);
   a=(start+delta)/10;b=(end+delta)/10;
  }else{
   if(drag.mode==='start'){b=parse(drag.end);a=Math.min(t,b-.1)}
   if(drag.mode==='end'){a=parse(drag.start);b=Math.max(t,a+.1)}
   a=clamp(Math.round(a*10)/10,0,Math.max(0,v.duration-.1));
   b=clamp(Math.round(b*10)/10,a+.1,v.duration);
  }
  s.value=fmt(a);e.value=fmt(b);
  drawRange();el('timelineInfo').textContent=fmt(a)+'  –  '+fmt(b);
 }
 function finish(commit){
  const d=drag;if(!d)return;
  drag=null;wave.classList.remove('moving');
  if(wave.hasPointerCapture(d.id))wave.releasePointerCapture(d.id);
  if(!commit){s.value=d.start;e.value=d.end}
  else if(!d.moved){if(d.mode==='new'||d.mode==='move')seek(d.at)}
  else{
   remember(d.before);
   if(d.mode==='new'){selected=-1;topicName.value=''}
   renderRanges();
   seek(parse(d.mode==='end'?e.value:s.value));
   status.textContent=selected>=0?'「選択候補を更新」で変更を反映します。':'「候補に追加」で一覧に登録します。';
  }
  show(origin);
 }
 wave.onpointermove=update;
 wave.onpointerup=event=>{if(event.pointerId===drag?.id){update(event);finish(true)}};
 wave.onpointercancel=wave.onlostpointercapture=event=>{if(event.pointerId===drag?.id)finish(false)};
 window.addEventListener('blur',()=>finish(false));
 window.addEventListener('pagehide',()=>finish(false),true);
 window.refreshClipRanges();init();
})();
"""
