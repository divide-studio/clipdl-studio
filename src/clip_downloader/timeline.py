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
  <span id="timelineTime"></span><span id="timelineInfo" role="status"></span>
  <button id="timelineBack" aria-label="前の区間">‹</button>
  <button id="timelineCenter">再生位置へ</button>
  <button id="timelineNext" aria-label="次の区間">›</button>
  <button id="timelineOut" aria-label="タイムラインを縮小">−</button>
  <span id="timelineScale"></span>
  <button id="timelineIn" aria-label="タイムラインを拡大">＋</button>
 </div>
 <div id="timelineTracks">
  <canvas id="timelineAudio" aria-label="音声波形と時刻目盛り。クリックで再生位置を移動"></canvas>
  <div id="timelineLanes"></div>
  <div id="timelineCursor"></div>
 </div>
</section>
"""

SCRIPT = r"""
;(() => {
 const panel=el('timeline'), canvas=el('timelineAudio'), lanes=el('timelineLanes');
 el('symbolBar').before(panel);
 const {seconds,rate}=initial.waveform;
 const cache=new Map();
 let fetching=false;
 const levels=[5,10,20,40,80];
 let level=2, origin=0, drag=null, selectedRow=null, pendingFrame=0;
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
   hasData?'波形で移動 · 字幕の両端をドラッグして調整':'音声波形なし · 字幕の時刻は編集できます';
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
 function zoomBy(delta){
  const anchor=clamp(fraction(v.currentTime),0,1);
  const time=origin+anchor*span();
  level=clamp(level+delta,0,levels.length-1);
  show(time-anchor*span());
 }
 el('timelineIn').onclick=()=>zoomBy(-1);
 el('timelineOut').onclick=()=>zoomBy(1);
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
})();
"""
