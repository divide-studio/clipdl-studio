"""Source-time audio and draggable subtitle lanes in the Windows editor."""

HTML = """
<style>
#timeline{flex:none;background:#fff;border:1px solid #dce3e7;border-radius:10px;padding:5px 10px 7px;
 font:13px "Yu Gothic UI",sans-serif;color:#344457;user-select:none}
body.preview-mode #timeline{display:none}
#timeline .timeline-tools{display:flex;align-items:center;gap:5px;white-space:nowrap;overflow:auto}
#timeline button{font:inherit;padding:2px 8px;min-height:24px;color:#364759}
#timeline #timelineToggle{font-weight:650;border:0;background:transparent;padding-left:0}
#timelineTime{font:600 13px Consolas,monospace;color:#08755f}
#timelineInfo{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;color:#566579;font-size:12px}
#timelineScale{width:46px;text-align:center;font-variant-numeric:tabular-nums}
#timeline .effect{background:#ffedce;color:#793f09;border-color:#efbd76;min-width:12px}
#production{width:min(540px,90vw);max-height:82vh;overflow:auto;padding:18px;border:0;border-radius:14px;color:#203447}
#production::backdrop{background:#0e233b70}
#production fieldset{border:1px solid #d7e1e8;border-radius:10px;margin:12px 0;padding:12px}
#production legend{font-weight:700}
#production .tools{display:flex;align-items:center;flex-wrap:wrap;gap:8px}
#production input[type=number]{width:6em}
#production input[type=checkbox]{width:auto}
#production input[type=range]{width:12em}
#production button.primary{background:#08755f;color:#fff}
#production small{display:block;color:#526477;margin-top:6px}
#production #effectList{max-width:100%;width:100%;margin:8px 0}
#production #cropView{width:90px;height:160px;background:black;border-radius:6px}
#production [hidden]{display:none!important}
#timelineTracks{position:relative;margin-top:3px;overflow:hidden;touch-action:none}
#timelineAudio{display:block;width:100%;height:clamp(38px,7vh,68px);cursor:crosshair;background:#f4f7fa;border-radius:5px}
#timelineLanes{position:relative;overflow-x:hidden;overflow-y:auto;max-height:64px;min-height:32px;background:#f7f9fb;touch-action:pan-y}
#timelineLanes::-webkit-scrollbar{width:0}
#timeline .timeline-block{position:absolute;box-sizing:border-box;height:29px;display:flex;align-items:center;
 background:#e0eaf9;border:1px solid #bad0ee;border-radius:6px;color:#264568;cursor:pointer;
 padding:0;overflow:hidden;white-space:nowrap;touch-action:none}
#timeline .timeline-block.comment{background:#f1e7ff;border-color:#d4c2ef;color:#633b88}
#timeline .timeline-block.muted{opacity:.6;border-style:dashed}
#timeline .timeline-block[aria-pressed=true]{background:#08755f;color:white;border-color:#00654e}
#timeline .timeline-label{overflow:hidden;text-overflow:ellipsis;flex:1;text-align:left;padding:0 3px}
#timeline .edge{flex:0 1 12px;height:100%;display:grid;place-items:center;cursor:ew-resize;background:#183c5320;touch-action:none}
#timeline .edge:after{content:'';height:13px;width:2px;border-radius:1px;background:currentColor;opacity:.8}
#timeline .edge:hover{background:#e99839}
#timelineCursor{position:absolute;top:0;bottom:0;width:2px;background:#ed654f;pointer-events:none;z-index:2}
#timelineCursor:before{content:'';position:absolute;left:-4px;border:5px solid transparent;border-top:8px solid #ed654f}
#timeline.folded #timelineTracks,#timeline.folded .timeline-tools>:not(#timelineToggle):not(#timelineTime){display:none}
@media(max-height:640px){#timelineAudio{height:36px}#timelineLanes{max-height:32px}}
</style>
<section id="timeline" aria-label="字幕タイムライン">
 <div class="timeline-tools">
  <button id="timelineToggle" aria-expanded="true" aria-controls="timelineTracks">▾ タイムライン</button>
  <button id="openProduction">演出・縦型</button>
  <span id="timelineTime"></span><span id="timelineInfo" role="status"></span>
  <button id="timelineBack" aria-label="前の区間">‹</button>
  <button id="timelineCenter">再生位置へ</button>
  <button id="timelineNext" aria-label="次の区間">›</button>
  <button id="timelineOut" title="縮小（Ctrl＋←）" aria-label="タイムラインを縮小">−</button>
  <span id="timelineScale"></span>
  <button id="timelineIn" title="拡大（Ctrl＋→）" aria-label="タイムラインを拡大">＋</button>
 </div>
 <div id="timelineTracks">
  <canvas id="timelineAudio" tabindex="0" title="2本指の横スクロール・ホイールで時間移動 · ピンチまたは Ctrl＋ホイールで拡大縮小 · Ctrl＋→で拡大、Ctrl＋←で縮小" aria-label="音声波形と時刻目盛り。クリックで再生位置を移動"></canvas>
  <div id="timelineLanes"></div>
  <div id="timelineCursor"></div>
 </div>
</section>
<dialog id="production" aria-label="演出と縦型動画">
 <div class="tools"><strong>演出・縦型動画</strong><button id="closeProduction" style="margin-left:auto">閉じる</button></div>
 <fieldset><legend>出力サイズ</legend>
  <label><input type="checkbox" id="portrait"> 縦型ショート 9:16（720 × 1280）</label>
  <div class="tools" id="cropTools" hidden><canvas id="cropView" width="180" height="320"></canvas>
   <div><label>切り抜き位置 <output id="cropValue"></output><br>左 <input type="range" id="cropX" min="0" max="100"> 右</label>
   <p><label>字幕位置 <select id="shortPosition"><option value="top">上</option><option value="bottom">下</option></select></label></p></div>
  </div>
 </fieldset>
 <fieldset><legend>元動画の時刻に演出を追加</legend>
  <div class="tools"><label>開始 <input id="effectAt" type="number" min="0" step="0.01"> 秒</label>
   <select id="effectKind" aria-label="演出"><option value="zoom">ズーム 1.25倍</option><option value="chime">効果音・チャイム</option></select>
   <label id="lengthLabel">長さ <input id="effectLength" type="number" min="0.1" max="60" step="0.1" value="2"> 秒</label>
   <button id="addEffect" class="primary">追加</button></div>
  <select id="effectList" aria-label="登録済みの演出"></select>
  <div class="tools"><button id="goEffect">この時刻へ移動</button><button id="removeEffect">削除</button></div>
 </fieldset>
 <div class="tools"><button id="sampleEffect" class="primary">開始時刻の前後を試す</button><span id="effectMessage" role="status"></span></div>
 <small>設定は自動保存されます。演出は追加後、本編の完成プレビューと書き出しに反映されます。通常再生では元動画を表示します。</small>
</dialog>
"""

WAVEFORM = r"""
 const {seconds,rate}=initial.waveform;
 const cache=new Map();
 let fetching=false;
 const levels=[5,10,20,40,80];
 let level=2, origin=0, drag=null;
 const span=()=>Math.min(levels[level],v.duration);
 const fraction=time=>(time-origin)/span();
 const clamp=(n,min,max)=>Math.max(min,Math.min(max,n));
 const available=()=>Number.isFinite(v.duration)&&v.duration>0&&canvas.clientWidth>0;

 // Keep only a few decoded windows, including the previous and next scroll positions.
 function load(index){
  if(fetching||cache.has(index))return;
  fetching=true;
  cache.set(index,null);
  fetch('waveform/'+index).then(response=>{
   if(!response.ok)throw Error();
   return response.json();
  }).catch(()=>[]).then(peaks=>{
   fetching=false;
   cache.set(index,peaks);
   for(const [key,value] of cache){
    if(cache.size<=12)break;
    if(value && (key*seconds>=origin+span() || (key+1)*seconds<=origin))cache.delete(key);
   }
   if(available())paintAudio();
  });
 }
 function paintAudio(){
  const width=canvas.clientWidth,height=canvas.clientHeight;
  const ratio=canvas.getBoundingClientRect().width/width*devicePixelRatio;
  canvas.width=Math.round(width*ratio);
  canvas.height=Math.round(height*ratio);
  const ctx=canvas.getContext('2d');
  ctx.scale(ratio,ratio);
  const middle=(height+16)/2;
  const tick=levels[level]/(width<760?5:10);
  ctx.font='11px Consolas, monospace';
  for(let time=Math.ceil(origin/tick)*tick;time<origin+span();time+=tick){
   const x=fraction(time)*width;
   ctx.fillStyle='#d9e2eb';
   ctx.fillRect(x,0,1,height);
   ctx.fillStyle='#53667c';
   ctx.fillText(fmt(time).slice(time>=3600?0:3),x+4,12);
  }
  let pending=false,hasData=false;
  for(let index=Math.floor(origin/seconds);index*seconds<origin+span();index++){
   load(index);
   const peaks=cache.get(index);
   if(!peaks)pending=true;
   else if(peaks.length)hasData=true;
  }
  if(!drag)el('timelineInfo').textContent=pending?'波形を読み込み中…':
   hasData?waveHint:'音声波形なし · 時刻は編集できます';
  ctx.fillStyle='#267799';
  const step=span()*rate/width;
  for(let x=0;x<width;x++){
   const first=origin*rate+x*step;
   let peak=0;
   for(let p=Math.floor(first);p<first+step;p++){
    const size=seconds*rate;
    peak=Math.max(peak,cache.get(Math.floor(p/size))?.[p%size]||0);
   }
   const amplitude=Math.max(.5,Math.sqrt(peak/32768)*(height-16)/2);
   ctx.fillRect(x,middle-amplitude,1,2*amplitude);
  }
 }
"""

SCRIPT = r"""
;(() => {
 const panel=el('timeline'), canvas=el('timelineAudio'), lanes=el('timelineLanes');
 el('symbolBar').before(panel);
 const waveHint='波形で移動 · 字幕の両端をドラッグして調整';
 let selectedRow=null,pendingFrame=0;
""" + WAVEFORM + r"""
 function position(block,start,end){
  block.style.left=100*fraction(start)+'%';
  block.style.width=100*(end-start)/span()+'%';
 }
 function paintRows(){
  const ends=[],items=[];
  track.rows.forEach((row,index)=>{
   if(row.end>origin && row.start<origin+span() && visibleCue(row))items.push({row,index});
  });
  items.sort((a,b)=>a.row.start-b.row.start);
  const fragment=document.createDocumentFragment();
  for(const effect of track.effects||[]){
   const end=effect.at+(effect.seconds??.32);
   if(end<=origin||effect.at>=origin+span())continue;
   const marker=document.createElement('button');
   marker.className='timeline-block effect';
   marker.textContent=effect.kind==='zoom'?'ズーム':'♪';
   marker.title=fmt(effect.at)+' '+marker.textContent;
   marker.onclick=()=>openProduction(effect);
   position(marker,effect.at,end);
   let lane=ends.findIndex(end=>end<=effect.at);
   if(lane<0)lane=ends.length;
   marker.style.top=(lane*32+2)+'px';
   fragment.append(marker);
   ends[lane]=end;
  }
  for(const {row,index} of items){
   let lane=ends.findIndex(end=>end<=row.start);
   if(lane<0)lane=ends.length;
   ends[lane]=row.end;
   const block=document.createElement('button');
   block.className='timeline-block';
   block.classList.toggle('comment',!!row.commentary_only);
   block.classList.toggle('muted',!!row.hidden);
   block.dataset.index=index;
   block.setAttribute('aria-pressed',String(index===cueIndex));
   block.title=cueLabel(row,index)+'  → '+fmt(row.end);
   block.setAttribute('aria-label',block.title);
   block.style.top=(lane*32+2)+'px';
   position(block,row.start,row.end);
   block.innerHTML='<span class="edge" data-edge="start"></span><span class="timeline-label"></span><span class="edge" data-edge="end"></span>';
   block.children[1].textContent=[row.hidden?'非表示':'',row.commentary_only?'解説':'',row.speaker,row.ja||row.en].filter(Boolean).join(' · ');
   block.onclick=event=>{
    if(event.target.dataset.edge)return;
    resetSequence();selectCue(index);
    el('row'+index)?.scrollIntoView({block:'nearest'});
   };
   fragment.append(block);
  }
  lanes.replaceChildren(fragment);
  const current=lanes.querySelector('[aria-pressed=true]');
  if(current){
   if(current.offsetTop<lanes.scrollTop)lanes.scrollTop=current.offsetTop;
   else if(current.offsetTop+current.offsetHeight>lanes.scrollTop+lanes.clientHeight)
    lanes.scrollTop=current.offsetTop+current.offsetHeight-lanes.clientHeight;
  }
  lanes.scrollLeft=0;
 }
 function cursor(){
  const x=fraction(v.currentTime);
  el('timelineCursor').hidden=x<0||x>1;
  el('timelineCursor').style.left='clamp(0px, '+(x*100)+'%, 100% - 2px)';
  el('timelineTime').textContent=fmt(v.currentTime);
 }
 function show(start){
  if(!available()||drag)return;
  // Skip levels that would show the same full clip on short videos.
  while(level>0 && levels[level-1]>=v.duration)level--;
  origin=clamp(start,0,v.duration-span());
  el('timelineScale').textContent=Number(span().toFixed(1))+'秒';
  el('timelineBack').disabled=origin===0;
  el('timelineNext').disabled=origin+span()>=v.duration;
  el('timelineIn').disabled=level===0||levels[level-1]>=v.duration;
  el('timelineOut').disabled=level===levels.length-1||span()>=v.duration;
  paintAudio();paintRows();cursor();
 }
 window.refreshTimeline=()=>{
  if(pendingFrame)return;
  pendingFrame=requestAnimationFrame(()=>{
   pendingFrame=0;
   if(!available()||drag)return;
   const row=track.rows[cueIndex];
   const changed=selectedRow!==row;
   selectedRow=row;
   if(changed&&row&&(row.end<=origin||row.start>=origin+span()))show(row.start-span()*.2);
   else paintRows();
  });
 };
 for(const id of ['ja','en'])el(id).addEventListener('input',window.refreshTimeline);
 function follow(){
  if(!available()||drag)return;
  if(v.currentTime<origin || (v.currentTime>=origin+span() && v.currentTime<v.duration)){
   show(v.currentTime-span()*.15);
  }else cursor();
 }
 onVideo('loadedmetadata',()=>show(v.currentTime-span()*.15));
 let playbackFrame=0;
 function animate(){
  playbackFrame=0;
  if(v.paused||!available())return;
  follow();
  playbackFrame=requestAnimationFrame(animate);
 }
 onVideo('play',()=>{if(!playbackFrame)animate()});
 onVideo('pause',follow);
 onVideo('seeked',follow);
 new ResizeObserver(()=>{
  if(!available())return;
  show(origin);
  if(!playbackFrame)animate();
 }).observe(canvas);
 function fold(folded){
  panel.classList.toggle('folded',folded);
  el('timelineToggle').setAttribute('aria-expanded',String(!folded));
  el('timelineToggle').textContent=(folded?'▸':'▾')+' タイムライン';
 }
 el('timelineToggle').onclick=()=>fold(!panel.classList.contains('folded'));
 let compact;
 new ResizeObserver(()=>{
  if(document.body.classList.contains('preview-mode'))return;
  const small=document.body.clientHeight<540;
  if(small!==compact)fold(small);
  compact=small;
 }).observe(document.body);
 el('timelineBack').onclick=()=>show(origin-span()*.8);
 el('timelineNext').onclick=()=>show(origin+span()*.8);
 el('timelineCenter').onclick=()=>show(v.currentTime-span()/2);
 function zoomBy(delta,anchor=clamp(fraction(v.currentTime),0,1)){
  if(!available()||drag||panel.classList.contains('folded'))return;
  if(delta>0&&span()>=v.duration)return;
  const time=origin+anchor*span();
  level=clamp(level+delta,0,levels.length-1);
  show(time-anchor*span());
 }
 el('timelineIn').onclick=()=>zoomBy(-1);
 el('timelineOut').onclick=()=>zoomBy(1);
 // Precision touchpads report pinch as a stream of Ctrl+wheel deltas.
 let wheelSum=0,lastWheel=-Infinity;
 el('timelineTracks').addEventListener('wheel',event=>{
  if(!available()||event.altKey||event.metaKey)return;
  const unit=event.deltaMode===1?16:event.deltaMode===2?100:1;
  if(!event.ctrlKey){
   // Horizontal travel follows the waveform scale. Leave vertical lane scrolling alone.
   const horizontal=Math.abs(event.deltaX)>Math.abs(event.deltaY);
   if(!horizontal&&(event.target!==canvas||!event.deltaY))return;
   event.preventDefault();
   if(drag||event.buttons)return;
   wheelSum=0;
   const distance=horizontal?event.deltaX/canvas.getBoundingClientRect().width:event.deltaY/2000;
   if(sequence||outroActive)resetSequence();
   else v.pause();
   stopAt=null;
   v.currentTime=clamp(v.currentTime+distance*unit*span(),0,v.duration);
   follow();
   return;
  }
  if(!event.deltaY)return;
  event.preventDefault();
  if(drag)return;
  const delta=event.deltaY*unit;
  if(event.timeStamp-lastWheel>200||wheelSum*delta<0)wheelSum=0;
  lastWheel=event.timeStamp;
  wheelSum+=delta;
  if(Math.abs(wheelSum)<24)return;
  const rect=canvas.getBoundingClientRect();
  zoomBy(Math.sign(wheelSum),clamp((event.clientX-rect.left)/rect.width,0,1));
  wheelSum=0;
 },{passive:false});
 document.addEventListener('keydown',event=>{
  if(!event.ctrlKey||event.shiftKey||event.altKey||event.metaKey||event.isComposing||
     event.defaultPrevented||!['ArrowRight','ArrowLeft'].includes(event.key)||
     event.target.isContentEditable||event.target.closest?.('input,textarea,select,dialog')||
     document.querySelector('dialog[open]')||!available()||panel.classList.contains('folded'))return;
  event.preventDefault();
  zoomBy(event.key==='ArrowRight'?-1:1);
 });
 canvas.onpointerdown=event=>{
  if(event.button!==0||!available())return;
  resetSequence();stopAt=null;
  canvas.setPointerCapture(event.pointerId);
  seek(event);
 };
 function seek(event){
  const rect=canvas.getBoundingClientRect();
  v.currentTime=origin+span()*clamp((event.clientX-rect.left)/rect.width,0,1);
 }
 canvas.onpointermove=event=>{if(canvas.hasPointerCapture(event.pointerId))seek(event)};

 // Preview the boundary without mutating the draft. Commit through the numeric editor.
 lanes.onpointerdown=event=>{
  const edge=event.target.dataset.edge;
  if(!edge||event.button!==0||drag)return;
  event.preventDefault();
  const block=event.target.parentElement,index=Number(block.dataset.index);
  const row=track.rows[index];
  resetSequence();stopAt=null;
  drag={block,edge,row,index,x:event.clientX,id:event.pointerId,value:row[edge]};
  lanes.setPointerCapture(event.pointerId);
 };
 lanes.onpointermove=event=>{
  if(!drag||event.pointerId!==drag.id)return;
  const {row,edge,block,x}=drag;
  const delta=(event.clientX-x)*span()/lanes.getBoundingClientRect().width;
  const minimum=edge==='start'?0:Math.floor(row.start*10)+1;
  const maximum=edge==='end'?Math.floor(v.duration*10):Math.ceil(row.end*10)-1;
  if(maximum<minimum)return;
  drag.value=clamp(Math.round((row[edge]+delta)*10),minimum,maximum)/10;
  const start=edge==='start'?drag.value:row.start,end=edge==='end'?drag.value:row.end;
  position(block,start,end);
  el('timelineInfo').textContent=fmt(start)+'  →  '+fmt(end)+'  （'+(end-start).toFixed(1)+'秒）';
 };
 function finish(commit){
  const {id,index,row,edge,value}=drag;
  drag=null;
  if(lanes.hasPointerCapture(id))lanes.releasePointerCapture(id);
  if(commit&&track.rows[index]===row&&el('row'+index)){
   selectCue(index);
   if(value!==row[edge]){
    const field=el(edge==='start'?'cueStart':'cueEnd');
    field.value=value;
    field.dispatchEvent(new Event('change'));
    v.currentTime=value;
   }
   el('row'+index)?.scrollIntoView({block:'nearest'});
  }
  show(origin);
 }
 lanes.onpointerup=event=>{if(drag?.id===event.pointerId)finish(true)};
 lanes.onlostpointercapture=event=>{if(drag?.id===event.pointerId)finish(false)};
 document.addEventListener('keydown',event=>{if(drag&&event.key==='Escape')finish(false)});
 const dialog=el('production'),list=el('effectList'),at=el('effectAt'),kind=el('effectKind');
 const message=el('effectMessage'),portrait=el('portrait'),crop=el('cropX');
 function paintCrop(){
  el('cropTools').hidden=!portrait.checked;
  el('cropValue').textContent=crop.value+'%';
  if(!portrait.checked||v.readyState<2)return;
  const width=Math.min(v.videoWidth,v.videoHeight*9/16),height=width*16/9;
  el('cropView').getContext('2d').drawImage(v,(v.videoWidth-width)*crop.value/100,(v.videoHeight-height)/2,width,height,0,0,180,320);
 }
 onVideo('seeked',()=>{if(dialog.open)paintCrop()});
 function refreshEffects(selected){
  const effects=track.effects||[];
  list.replaceChildren(...effects.map((effect,i)=>new Option(fmt(effect.at)+'  ·  '+
   (effect.kind==='zoom'?'ズーム '+effect.seconds+'秒':'チャイム'),i)));
  if(selected)list.selectedIndex=effects.indexOf(selected);
  if(!effects.length)list.add(new Option('演出はまだありません'));
  list.disabled=el('goEffect').disabled=el('removeEffect').disabled=!effects.length;
  el('openProduction').textContent=(portrait.checked?'9:16':'縦型')+'・演出'+(effects.length?' ('+effects.length+')':'');
  window.refreshTimeline();
 }
 function persist(selected){
  message.textContent=saveDraft()?'保存済み':draft.textContent;
  refreshEffects(selected);
 }
 function openProduction(effect){
  resetSequence();
  message.textContent='';
  at.value=(effect?.at??v.currentTime).toFixed(2);
  el('shortPosition').value=track.position;
  refreshEffects(effect);
  if(effect)list.onchange();
  dialog.showModal();paintCrop();
 }
 portrait.checked=track.cropX!==undefined;
 crop.value=track.cropX??50;
 refreshEffects();
 el('openProduction').onclick=()=>openProduction();
 el('closeProduction').onclick=()=>dialog.close();
 portrait.onchange=crop.onchange=()=>{
  if(portrait.checked)track.cropX=Number(crop.value);else delete track.cropX;
  paintCrop();persist();scheduleIntroFit();
 };
 crop.oninput=paintCrop;
 el('shortPosition').onchange=()=>{
  track.position=el('placement').value=el('shortPosition').value;rebuildLiveCues();persist();
 };
 kind.onchange=()=>{el('lengthLabel').hidden=kind.value!=='zoom'};
 list.onchange=()=>{
  const effect=track.effects[list.selectedIndex];
  at.value=effect.at;kind.value=effect.kind;kind.onchange();
  if(effect.seconds)el('effectLength').value=effect.seconds;
  v.currentTime=effect.at;
 };
 el('goEffect').onclick=list.onchange;
 el('removeEffect').onclick=()=>{
  track.effects.splice(list.selectedIndex,1);persist();
 };
 function validTime(){
  if(at.value!==''&&at.checkValidity()&&Number(at.value)<v.duration)return true;
  message.textContent='動画内の開始時刻を指定してください。';return false;
 }
 el('addEffect').onclick=()=>{
  if(!validTime())return;
  const effect={kind:kind.value,at:Number(at.value)};
  if(effect.kind==='zoom'){
   const length=el('effectLength');
   if(!length.value||!length.checkValidity()){message.textContent='長さは0.1〜60秒で指定してください。';return}
   effect.seconds=Number(length.value);
  }
  const effects=track.effects??=[];
  if(effects.length>=100){message.textContent='演出は100件までです。';return}
  if(effects.some(item=>item.at===effect.at&&item.kind===effect.kind)){message.textContent='同じ演出が登録済みです。';return}
  effects.push(effect);effects.sort((a,b)=>a.at-b.at);persist(effect);
 };
 el('sampleEffect').onclick=()=>{
  if(!validTime())return;
  const time=Number(at.value);
  dialog.close();renderPreview([Math.max(0,time-1),Math.min(v.duration,time+4)]);
 };
})();
"""
