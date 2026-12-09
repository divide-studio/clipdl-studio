"""Lightweight scouting controls for the range player (not the subtitle editor)."""
HTML = '''<div class="toolbar" style="flex-wrap:wrap"><label>再生速度 <select id="reviewSpeed">
<option value="0.5">0.5倍</option><option value="0.75">0.75倍</option><option value="1" selected>1倍</option>
<option value="1.25">1.25倍</option><option value="1.5">1.5倍</option><option value="1.75">1.75倍</option><option value="2">2倍</option>
</select></label><button id="captureReview">直前30秒を候補保存（B）</button><span>Space：再生・停止 ／ 視聴位置を自動保存</span></div>
<dialog id="titleTargetDialog"><h2>タイトルの適用先</h2>
<p>区間構成が一致する結合済み動画です。MP4を書き出し直さず管理情報を更新します。</p>
<select id="titleTarget" style="max-width:100%"></select>
<p><button id="confirmTitles">この動画に適用</button><button id="closeTitleTarget">閉じる</button></p>
<p id="titleTargetStatus" role="status"></p></dialog>'''
SCRIPT = r'''
const reviewSpeed=document.getElementById('reviewSpeed');
let reviewReady=false,lastReviewSave=performance.now();
function reviewState(){return {reviewPosition:reviewReady?v.currentTime:(initial.reviewPosition||0),reviewRate:Number(reviewSpeed.value)}}
function restoreReview(){
 if(reviewReady)return false;
 reviewReady=true;
 reviewSpeed.value=String(initial.reviewRate||1);
 v.playbackRate=Number(reviewSpeed.value);
 v.preservesPitch=true;
 if(Number.isFinite(initial.reviewPosition)){
  v.currentTime=Math.max(0,Math.min(initial.reviewPosition,v.duration));
  status.textContent='前回の視聴位置から再開できます。';
  return true;
 }
 return false;
}
reviewSpeed.onchange=()=>{v.playbackRate=Number(reviewSpeed.value);saveDraft()};
function captureReview(){
 if(!reviewReady||!Number.isFinite(v.duration)){status.textContent='動画の読み込みをお待ちください。';return}
 const end=Math.min(v.duration,Math.round(v.currentTime*10)/10),start=Math.max(0,end-30);
 if(end<=start){status.textContent='少し再生してから候補を保存してください。';return}
 if(ranges.length>=100){status.textContent='候補は100件以内にしてください。';return}
 if(ranges.some(pair=>Math.abs(pair[0]-start)<0.05&&Math.abs(pair[1]-end)<0.05)){status.textContent='この候補は保存済みです。';return}
 const name=document.getElementById('topicName');
 const old={selected,start:s.value,end:e.value,title:name?.value};
 if(name)name.value='';
 ranges.push([start,end]);titles.push('');selected=ranges.length-1;s.value=fmt(start);e.value=fmt(end);
 if(saveDraft()){
  renderRanges(false);status.textContent=`候補 ${ranges.length} を保存しました：${fmt(start)} ～ ${fmt(end)}`;
 }else{
  ranges.pop();titles.pop();if(name)name.value=old.title;selected=old.selected;s.value=old.start;e.value=old.end;
  status.textContent='候補を保存できませんでした。画面上部の保存エラーを確認してください。';
 }
}
document.getElementById('captureReview').onclick=captureReview;
document.addEventListener('keydown',event=>{
 if(event.code!=='KeyB'||event.isComposing||event.repeat||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey||
    event.target.closest?.('input,textarea,select,[contenteditable="true"],[role="textbox"]'))return;
 event.preventDefault();captureReview();
},true);
function saveReviewPosition(){if(reviewReady){lastReviewSave=performance.now();saveDraft()}}
onVideo('timeupdate',()=>{if(reviewReady&&performance.now()-lastReviewSave>=5000)saveReviewPosition()});
onVideo('pause',saveReviewPosition);onVideo('seeked',saveReviewPosition);onVideo('ended',saveReviewPosition);
window.addEventListener('pagehide',saveReviewPosition);
document.addEventListener('visibilitychange',()=>{if(document.hidden)saveReviewPosition()});

const titleTargetDialog=document.getElementById('titleTargetDialog');
if(titleTargetDialog){
async function metadataPost(action,data){
 const response=await fetch(action,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 const result=await response.json();if(!response.ok)throw Error(result.error);return result;
}
function currentTitleData(){return {ranges:ranges.length?ranges.map(r=>[...r]):[bounds()],topicTitle:topicTitle.value,
 rangeTitles:ranges.length?[...titles]:['']}}
document.getElementById('applySavedTitles').onclick=async()=>{
 try{
  if(!saveDraft())return;
  const result=await metadataPost('metadata-targets',currentTitleData());
  const list=document.getElementById('titleTarget');list.replaceChildren();
  if(!result.targets.length)throw Error('同じ元動画・区間構成の結合済み動画が見つかりません。切り出した時と同じ区間構成を選んでください。');
  for(const item of result.targets){const option=document.createElement('option');option.value=item.id;option.textContent=item.title+' — '+item.output;list.append(option)}
  document.getElementById('titleTargetStatus').textContent='';titleTargetDialog.showModal();
 }catch(error){status.textContent=error.message}
};
document.getElementById('closeTitleTarget').onclick=()=>titleTargetDialog.close();
document.getElementById('confirmTitles').onclick=async()=>{
 const button=document.getElementById('confirmTitles');button.disabled=true;
 try{
  const result=await metadataPost('metadata-apply',{...currentTitleData(),id:document.getElementById('titleTarget').value});
  titleTargetDialog.close();status.textContent='タイトルを適用しました（再書き出しなし）。ダウンロード済みを再読み込みしてください。 '+result.output;
 }catch(error){document.getElementById('titleTargetStatus').textContent=error.message}
 finally{button.disabled=false}
};
}
'''
