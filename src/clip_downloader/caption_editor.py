"""WebView controls for editing source-timed bilingual captions."""
CONTROLS = '''
<div id="captions">
<div class="control-row"><label>表示 <select id="language"><option value="off">字幕なし</option>
<option value="both">日本語＋英語</option><option value="ja">日本語</option><option value="en">英語</option></select></label>
<label>位置 <select id="placement"><option value="bottom">下</option><option value="top">上</option></select></label>
<label>文字サイズ <select id="captionSize"><option value="26">小</option><option value="34">標準</option><option value="44">大</option></select></label><button type="button" id="commentaryAtPlayhead">解説を追加</button></div>
<div class="cue-panes"><section class="cue-pane"><div id="cueList" role="group" aria-label="字幕一覧" tabindex="0"></div>
<div id="cueMenu" popover aria-label="字幕の操作">
<button id="newCue">字幕を追加</button><button id="newCommentary">解説を追加</button><button id="removeCue">この字幕を削除</button></div>
</section><div id="fieldHome"><fieldset id="cueFields"><legend id="cueLegend">選択中の字幕</legend>
<label>話者 <input id="speaker" maxlength="80" list="speakerNames" placeholder="未割当"></label><datalist id="speakerNames"></datalist>
<label>アイコン画像 <input id="iconFile" type="file" accept="image/png,image/jpeg,image/webp"></label>
<label>開始（秒） <input type="number" step="0.1" min="0" id="cueStart"></label>
<label>終了（秒） <input type="number" step="0.1" min="0" id="cueEnd"></label>
<div class="cue-audition"><button id="playCueStart">字幕の開始から再生</button>
<button id="playCueEnd">終了2秒前から再生</button></div>
<label>日本語<textarea id="ja" maxlength="4000"></textarea></label>
<label>英語<textarea id="en" maxlength="4000"></textarea></label></fieldset></div>
</div></div>
<style>#cueMenu{position:fixed;inset:auto;margin:0;padding:4px;border:1px solid #596477;border-radius:6px;background:#1c2430}
#cueMenu button{display:block;width:100%;text-align:left}
#cueList:empty::before{content:"右クリックで字幕を追加";display:block;padding:12px;color:#b9c3d1}
#cueList{max-height:36vh;overflow:auto;box-sizing:border-box}
#cueList .cue-row{display:block;width:100%;text-align:left;white-space:normal;overflow-wrap:anywhere;box-sizing:border-box}
.cue-row[aria-pressed=true]{background:#274768;color:white}
#monitor{position:relative;background:black}#monitor:fullscreen{display:grid;align-items:center}
#monitor:fullscreen video{max-height:100vh;height:100%}#speakerIcon{position:absolute;pointer-events:none;object-fit:contain}
#iconFile{width:auto;max-width:100%}#captions{margin:1em 0}#captions select,#captions textarea{font:inherit}
#captions summary{cursor:pointer}#captions textarea{display:block;width:98%;min-height:3em}
#video::cue{font: bold var(--cue-size, 22px) Meiryo,sans-serif;color:white;background:transparent;
text-shadow:-1px -1px 2px black,1px -1px 2px black,-1px 1px 2px black,1px 1px 2px black}
#previewDialog{width:min(90vw,1100px);background:#141923}#finishedVideo{max-height:78vh}/* Keep both editing panes in view; each scrolls independently of the video. */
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
 grid-template-rows:minmax(0,2fr) minmax(0,3fr);align-items:stretch;gap:8px}
body:not(.preview-mode) .workspace>.panel:first-child{display:grid;min-height:0;padding:8px;
 container-type:size;grid-template-columns:auto minmax(0,1fr);grid-template-rows:minmax(0,1fr) auto;gap:4px 10px}
body:not(.preview-mode) .video-stage{container-type:size;display:grid;grid-area:1/1;
 width:min(55cqw,max(320px,calc((100cqh - 28px) * var(--media-ratio,1.777778))))}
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
#commentaryAtPlayhead{margin-inline-start:auto;white-space:nowrap}
#cueList{max-height:none;flex:1;min-height:0;overflow:auto}
#fieldHome{min-width:0;height:100%;overflow:auto}#cueFields{margin:0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px 12px}
.cue-audition{grid-column:1/-1;display:flex;flex-wrap:wrap;gap:6px}
.cue-audition button{padding:3px 8px}
#cueFields label{display:grid;gap:2px;min-width:0;align-content:start}
#cueFields label:has(textarea){grid-column:1/-1}
#cueFields input,#cueFields textarea{box-sizing:border-box;width:100%;min-width:0}
#fieldHome{container-type:inline-size}
@container(max-width:270px){#cueFields{grid-template-columns:minmax(0,1fr)}}
#captions #inlineCue textarea{width:100%}
</style>
'''

SCRIPT = r'''
function setView(preview){
 document.body.classList.toggle('preview-mode',preview);
 document.getElementById('editView').setAttribute('aria-pressed',String(!preview));
 document.getElementById('previewView').setAttribute('aria-pressed',String(preview));
}
document.getElementById('editView').onclick=()=>setView(false);
document.getElementById('previewView').onclick=()=>setView(true);

const track=initial.captions || {mode:'off',position:'bottom',size:44,rows:[]};
let cueIndex=track.rows.length?0:-1;
// Let WebView2 keep captions on the media clock during playback, seeking and fullscreen.
const liveTrack=v.addTextTrack('captions','ClipStudio');
let liveCues=[];
function updateCueSize(){
 const height=v.videoWidth?Math.min(v.clientHeight,v.clientWidth*v.videoHeight/v.videoWidth):v.clientHeight;
 v.style.setProperty('--cue-size',Math.max(1,height*track.size/720)+'px');
}
function fitMonitor(){
 if(v.videoWidth&&v.videoHeight)el('monitor').closest('.panel').style.setProperty('--media-ratio',v.videoWidth/v.videoHeight);
}
v.addEventListener('resize',fitMonitor);v.addEventListener('loadedmetadata',fitMonitor);fitMonitor();
new ResizeObserver(updateCueSize).observe(v);
v.addEventListener('loadedmetadata',rebuildLiveCues);
const measure=document.createElement('canvas').getContext('2d');
const clusters=new Intl.Segmenter(undefined,{granularity:'grapheme'});
function wrapCue(text){
 const width=720*(v.videoHeight?v.videoWidth/v.videoHeight:16/9)*0.88;
 measure.font='bold '+track.size+'px Meiryo,sans-serif';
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
function syncLiveCue(i){
 const row=track.rows[i];
 const languages=track.mode==='both'?(row.commentary_only?[row.en.trim()?'en':'ja']:['ja','en']):[track.mode];
 const text=languages.map(lang=>wrapCue((row[lang]||'').trim())).filter(Boolean).join('\n')
  .replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
 let cue=liveCues[i];
 if(!text){
  if(cue){liveTrack.removeCue(cue);liveCues[i]=null}
  return;
 }
 if(!cue){
  cue=new VTTCue(row.start,row.end,text);liveTrack.addCue(cue);liveCues[i]=cue;
 }else{
  cue.startTime=row.start;cue.endTime=row.end;cue.text=text;
 }
 const top=row.commentary_only?track.position!=='top':track.position==='top';
 cue.snapToLines=false;cue.line=top?4:96;cue.lineAlign=top?'start':'end';
 cue.size=90;cue.align='center';
}
function rebuildLiveCues(){
 for(const cue of liveCues){if(cue)liveTrack.removeCue(cue)}
 liveCues=[];
 liveTrack.mode=track.mode==='off'?'disabled':'showing';
 if(track.mode!=='off')track.rows.forEach((_,i)=>syncLiveCue(i));
 updateCueSize();
}
track.icons=Object.assign(Object.create(null),track.icons||{});
let catalog=Object.create(null);
const speakerTrack=v.addTextTrack('metadata','話者');
speakerTrack.mode='hidden';
function defaultIcon(name){
 const canvas=document.createElement('canvas');canvas.width=canvas.height=96;
 const ctx=canvas.getContext('2d');
 ctx.fillStyle='hsl('+Array.from(name).reduce((n,c)=>(n*31+c.codePointAt(0))%360,0)+' 55% 35%)';
 ctx.beginPath();ctx.arc(48,48,46,0,2*Math.PI);ctx.fill();
 ctx.fillStyle='white';ctx.font='bold 36px Meiryo';ctx.textBaseline='middle';ctx.textAlign='center';
 ctx.fillText(Array.from(name).slice(0,2).join(''),48,48,84);
 return canvas.toDataURL('image/png').split(',')[1];
}
function placeIcon(){
 if(!v.videoWidth)return;
 const scale=Math.min(v.clientWidth/v.videoWidth,v.clientHeight/v.videoHeight);
 const w=v.videoWidth*scale,h=v.videoHeight*scale,img=el('speakerIcon');
 img.style.left=((v.clientWidth-w)/2+w*.025)+'px';
 img.style.top=(v.offsetTop+(v.clientHeight-h)/2+h*.04)+'px';
 img.style.width=img.style.height=(h*.12)+'px';
}
new ResizeObserver(placeIcon).observe(v);v.addEventListener('loadedmetadata',placeIcon);
function showSpeaker(){
 const active=new Set(Array.from(speakerTrack.activeCues||[],cue=>cue.text));
 const name=Object.keys(track.icons).reverse().find(n=>active.has(n));
 const img=el('speakerIcon');img.hidden=!name;
 if(name){img.alt=name;const src='data:image/png;base64,'+track.icons[name];if(img.src!==src)img.src=src}
}
speakerTrack.oncuechange=showSpeaker;
function refreshSpeakers(){
 for(const cue of Array.from(speakerTrack.cues||[]))speakerTrack.removeCue(cue);
 for(const row of track.rows){
  if(!row.speaker)continue;
  if(!track.icons[row.speaker])track.icons[row.speaker]=catalog[row.speaker]||defaultIcon(row.speaker);
  speakerTrack.addCue(new VTTCue(row.start,row.end,row.speaker));
 }
 el('speakerNames').replaceChildren(...Array.from(new Set([...Object.keys(catalog),...Object.keys(track.icons)])).sort().map(n=>new Option(n)));
 showSpeaker();
}
async function loadCatalog(url){
 const response=await fetch(url);
 if(!response.ok)throw Error('話者アイコンを読み込めません。');
 catalog=Object.assign(Object.create(null),await response.json());
 for(const n of new Set(track.rows.map(row=>row.speaker))){
  if(n && catalog[n] && (!track.icons[n] || track.icons[n]===defaultIcon(n)))track.icons[n]=catalog[n];
 }
 refreshSpeakers();
}
function cueLabel(row,i){
 return (i+1)+'. '+fmt(row.start)+'  '+(row.commentary_only?'【解説】 ':'')+(row.speaker?'['+row.speaker+'] ':'')+(row.ja || row.en);
}
function updateFields(){
 const row=track.rows[cueIndex];
 el('cueLegend').textContent=row?.commentary_only?'選択中の解説':'選択中の字幕';
 el('cueFields').disabled=!row;
 for(const [id,key] of [['speaker','speaker'],['cueStart','start'],['cueEnd','end'],['ja','ja'],['en','en']]){
  el(id).value=row?(['start','end'].includes(key)?row[key].toFixed(1):(row[key]??'')):'';
 }
}
function leaveInline(){
 el('inlineCue')?.remove();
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
function refreshCueList(){
 leaveInline();
 const list=el('cueList');list.replaceChildren();
 track.rows.forEach((row,i)=>{
  const button=document.createElement('button');button.type='button';button.className='cue-row';
  button.dataset.index=i;button.id='row'+i;button.textContent=cueLabel(row,i);button.setAttribute('aria-pressed',String(i===cueIndex));
  button.onclick=()=>selectCue(i);
  button.ondblclick=()=>{
   selectCue(i);v.pause();leaveInline();
   const box=document.createElement('div');box.id='inlineCue';
   for(const [lang,label] of [['ja','日本語'],['en','英語']]){
    const field=document.createElement('textarea');field.id='inline-'+lang;field.setAttribute('aria-label',label);
    field.maxLength=4000;field.value=row[lang];box.append(field);
    field.oninput=()=>{el(lang).value=field.value;el(lang).dispatchEvent(new Event('input'))};
   }
   box.onkeydown=event=>{if(event.key==='Escape'&&!event.isComposing){leaveInline();button.focus();event.preventDefault()}};
   button.after(box);el('inline-ja').focus();
  };
  list.append(button);
 });
 updateFields();refreshSpeakers();
}
el('speaker').onchange=()=>{
 const row=track.rows[cueIndex];row.speaker=el('speaker').value.trim();el('speaker').value=row.speaker;
 refreshSpeakers();el('row'+cueIndex).textContent=cueLabel(row,cueIndex);saveDraft();
};
el('iconFile').onchange=async event=>{
 const name=track.rows[cueIndex]?.speaker,file=event.target.files[0];event.target.value='';
 if(!file)return;
 if(!name){status.textContent='先に話者名を指定してください。';return}
 try{
  const bitmap=await createImageBitmap(file),canvas=document.createElement('canvas');canvas.width=canvas.height=96;
  const side=Math.min(bitmap.width,bitmap.height);
  canvas.getContext('2d').drawImage(bitmap,(bitmap.width-side)/2,(bitmap.height-side)/2,side,side,0,0,96,96);
  bitmap.close();track.icons[name]=canvas.toDataURL('image/png').split(',')[1];showSpeaker();saveDraft();
 }catch(err){status.textContent='画像を読み込めませんでした。'}
};
el('language').value=track.mode;el('placement').value=track.position;el('captionSize').value=track.size;
for(const [id,key] of [['language','mode'],['placement','position'],['captionSize','size']]){
 el(id).onchange=()=>{track[key]=key==='size'?Number(el(id).value):el(id).value;rebuildLiveCues();saveDraft()};
}
for(const lang of ['ja','en']){
 el(lang).oninput=()=>{const row=track.rows[cueIndex];row[lang]=el(lang).value;
 const inline=el('inline-'+lang);if(inline&&inline.value!==row[lang])inline.value=row[lang];
 el('row'+cueIndex).textContent=cueLabel(row,cueIndex);syncLiveCue(cueIndex);saveDraft()};
}
for(const [id,key] of [['cueStart','start'],['cueEnd','end']]){
 el(id).onchange=()=>{
  const row=track.rows[cueIndex],input=el(id),raw=input.valueAsNumber;
  let value=Math.round(raw*10)/10;
  if(key==='end'&&raw<=v.duration&&value>v.duration)value=Math.floor(v.duration*10)/10;
  const start=key==='start'?value:row.start,end=key==='end'?value:row.end;
  if(!(start>=0&&end>start&&value<=v.duration)){
   status.textContent='字幕の開始・終了時刻を確認してください。';updateFields();return;
  }
  row[key]=value;syncLiveCue(cueIndex);refreshCueList();saveDraft();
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
function enableCaptions(){if(track.mode==='off'){track.mode='both';el('language').value='both'}}
const cueMenu=el('cueMenu');
let menuCue=null;
el('cueList').oncontextmenu=event=>{
 if(event.target.closest('fieldset,textarea,input'))return;
 event.preventDefault();
 const button=event.target.closest('.cue-row');
 menuCue=button?track.rows[Number(button.dataset.index)]:null;
 el('removeCue').disabled=!menuCue;
 el('removeCue').textContent=menuCue?.commentary_only?'この解説を削除':'この字幕を削除';
 cueMenu.showPopover();
 const rect=cueMenu.getBoundingClientRect(),scale=rect.width/cueMenu.offsetWidth;
 cueMenu.style.left=Math.max(0,Math.min(event.clientX,innerWidth-rect.width))/scale+'px';
 cueMenu.style.top=Math.max(0,Math.min(event.clientY,innerHeight-rect.height))/scale+'px';
 el('newCue').focus();
};
el('newCue').onclick=()=>{cueMenu.hidePopover();try{const [start,end]=bounds();
 track.rows.push({start,end,ja:'',en:''});cueIndex=track.rows.length-1;enableCaptions();rebuildLiveCues();
 refreshCueList();saveDraft();el('ja').focus()}catch(err){status.textContent=err.message}};
function addCommentary(anchor){
 const start=anchor?anchor.start:Math.floor(v.currentTime*10)/10;
 const end=anchor?anchor.end:Math.min(start+3,v.duration);
 if(!(end>start)){status.textContent='動画の終了より前を選んでください。';return}
 track.rows.push({start,end,ja:'',en:'',commentary_only:true});
 cueIndex=track.rows.length-1;enableCaptions();rebuildLiveCues();refreshCueList();saveDraft();
 el('row'+cueIndex).scrollIntoView({block:'nearest'});el('ja').focus();
}
el('commentaryAtPlayhead').onclick=()=>addCommentary(null);
el('newCommentary').onclick=()=>{cueMenu.hidePopover();addCommentary(menuCue)};
el('removeCue').onclick=()=>{
 cueMenu.hidePopover();
 const index=track.rows.indexOf(menuCue);
 if(index<0)return;
 track.rows.splice(index,1);
 if(index<cueIndex)cueIndex--;
 cueIndex=Math.min(cueIndex,track.rows.length-1);
 rebuildLiveCues();refreshCueList();saveDraft();
};
refreshCueList();rebuildLiveCues();
loadCatalog('speakers').catch(err=>{status.textContent=err.message});
el('previewCut').onclick=async()=>{
 const button=el('previewCut'),progress=el('previewProgress');button.disabled=true;
 try{const intervals=ranges.length?ranges:[bounds()];
 const response=await fetch('preview',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify({ranges:intervals,captions:track})});const accepted=await response.json();
 if(!response.ok)throw Error(accepted.error);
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
'''
