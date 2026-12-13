HTML = """<details id="codexChecks"><summary id="codexCheckSummary">Codexの要確認</summary>
<label><input id="codexPendingOnly" type="checkbox" checked>未確認のみ</label>
<p>指摘をクリックして字幕へ移動し、右側で編集できます。音声を確認したら「確認済み」にしてください。</p>
<div id="codexCheckList"></div></details>
<style>#codexChecks{margin:4px 0;border:1px solid #dddddf;border-radius:10px;padding:6px}
#codexChecks summary{cursor:pointer;font-weight:bold}#codexChecks p{margin:4px 0;font-size:13px}
#codexCheckList{max-height:22vh;overflow:auto}#codexCheckList>div{padding:6px;border-top:1px solid #dddddf}
#codexCheckList button{white-space:normal;text-align:left;max-width:100%;padding:4px 6px}
#codexCheckList .reason{white-space:pre-wrap;font-size:13px;overflow-wrap:anywhere}</style>"""
SCRIPT = r"""
var codexReviews=initial.codexReview||{key:'',items:[]};
var codexReviewed=initial.codexReviewed||{};
function codexIndex(){
 const ids=new Map(),times=new Map();
 function add(map,key,row){if(!map.has(key))map.set(key,[]);if(!map.get(key).includes(row))map.get(key).push(row)}
 for(const row of track.rows){
  if(row.commentary_only)continue;
  if(row.source_id)add(ids,row.source_id,row);if(row.id)add(ids,row.id,row);
  add(times,JSON.stringify([row.start,row.end]),row);
 }
 return {ids,times};
}
function codexRow(item,index){
 let found=index.ids.get(item.id)||[];
 if(found.length===1)return found[0];
 found=index.times.get(JSON.stringify([item.start,item.end]))||[];
 return found.length===1?found[0]:null;
}
function codexKey(item){return codexReviews.key+':'+item.id}
function codexSnapshot(row){return JSON.stringify([row.ja,row.start,row.end])}
function invalidateCodexChecks(){
 if(!codexReviews||!codexReviewed)return;
 let changed=false;const index=codexIndex();
 for(const item of codexReviews.items){
  const key=codexKey(item),row=codexRow(item,index);
  if(codexReviewed[key]&&(!row||codexReviewed[key]!==codexSnapshot(row))){delete codexReviewed[key];changed=true}
 }
 if(changed)refreshCodexChecks();
}
function refreshCodexChecks(){
 if(!codexReviews)return;
 const list=el('codexCheckList');if(!list)return;const index=codexIndex();
 list.replaceChildren();let pending=0;window.pendingTL=new Set();
 for(const item of codexReviews.items){
  const key=codexKey(item),row=codexRow(item,index),done=!!row&&codexReviewed[key]===codexSnapshot(row);
  if(!done){pending++;if(row)window.pendingTL.add(row)}
  if(done&&el('codexPendingOnly').checked)continue;
  const line=document.createElement('div'),jump=document.createElement('button');
  jump.textContent=fmt(Number(item.start)||0)+' '+item.before;
  jump.disabled=!row;
  jump.onclick=()=>{
   setView(false);v.pause();el('unassignedOnly').checked=false;revealCue(row);refreshCueList();
   const index=track.rows.indexOf(row);selectCue(index);
   el('row'+index)?.scrollIntoView({block:'nearest'});el('ja').focus();
  };
  const reason=document.createElement('div');reason.className='reason';
  reason.textContent=item.reason+(!row?'（対応する字幕が見つかりません。削除・時刻変更の可能性があります）':'');
  const confirm=document.createElement('button');confirm.disabled=!row;
  confirm.textContent=done?'未確認に戻す':'確認済みにする';
  confirm.onclick=()=>{
   const previous=codexReviewed[key];
   if(done)delete codexReviewed[key];else codexReviewed[key]=codexSnapshot(row);
   if(!saveDraft()){if(previous===undefined)delete codexReviewed[key];else codexReviewed[key]=previous}
   refreshCodexChecks();
  };
  line.append(jump,reason,confirm);list.append(line);
 }
 window.pendingCount=pending;el('codexChecks').dataset.total=codexReviews.items.length;
 for(const node of el('cueList').querySelectorAll('.cue-row'))node.classList.toggle('pending',window.pendingTL.has(track.rows[node.dataset.index]));
 updateStudioCounts();
 el('codexCheckSummary').textContent='Codexの要確認：未確認 '+pending+' / '+codexReviews.items.length+'件';
 if(!codexReviews.items.length)list.textContent='この解析の保存済みCodex要確認はありません。';
}
el('codexPendingOnly').onchange=refreshCodexChecks;
refreshCodexChecks();
"""
