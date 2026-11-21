"""WebView controls for editing source-timed bilingual captions."""
CONTROLS = '''
<details id="captions"><summary>字幕を編集</summary>
<div class="control-row"><label>解析結果 <select id="analysisSource"></select></label>
<button id="importCaptions">字幕を取り込む</button></div>
<div class="control-row"><label>表示 <select id="language"><option value="off">字幕なし</option>
<option value="both">日本語＋英語</option><option value="ja">日本語</option><option value="en">英語</option></select></label>
<label>位置 <select id="placement"><option value="bottom">下</option><option value="top">上</option></select></label>
<label>文字サイズ <select id="captionSize"><option value="26">小</option><option value="34">標準</option><option value="44">大</option></select></label></div>
<p><label>編集する字幕 <select id="cueList" style="max-width:65%"></select></label>
<button id="newCue">開始・終了から字幕を追加</button><button id="removeCue">削除</button></p>
<fieldset id="cueFields"><legend>選択中の字幕</legend>
<label>開始（秒） <input type="number" step="0.001" min="0" id="cueStart"></label>
<label>終了（秒） <input type="number" step="0.001" min="0" id="cueEnd"></label>
<label>日本語<textarea id="ja" maxlength="4000"></textarea></label>
<label>英語<textarea id="en" maxlength="4000"></textarea></label></fieldset>
</details>
<button id="previewCut">完成プレビュー</button><span id="previewProgress" role="status"></span>
<dialog id="previewDialog"><button id="closePreview">閉じる</button>
<video id="finishedVideo" controls></video></dialog>
<style>#captions{margin:1em 0}#captions select,#captions textarea{font:inherit}
#captions summary{cursor:pointer}#captions textarea{display:block;width:98%;min-height:3em}
#previewDialog{width:min(90vw,1100px);background:#141923}#finishedVideo{max-height:78vh}</style>
'''

SCRIPT = r'''
const el=id=>document.getElementById(id);
const track=initial.captions || {mode:'off',position:'bottom',size:34,rows:[]};
let cueIndex=track.rows.length?0:-1;
function cueLabel(row,i){
 return (i+1)+'. '+fmt(row.start)+'  '+(row.ja || row.en).slice(0,45);
}
function refreshCueList(){
 const list=el('cueList');list.replaceChildren();
 track.rows.forEach((row,i)=>list.add(new Option(cueLabel(row,i),i)));
 list.selectedIndex=cueIndex;
 const row=track.rows[cueIndex];
 el('cueFields').disabled=el('removeCue').disabled=!row;
 for(const [id,key] of [['cueStart','start'],['cueEnd','end'],['ja','ja'],['en','en']]){
  el(id).value=row?row[key]:'';
 }
}
el('cueList').onchange=()=>{cueIndex=el('cueList').selectedIndex;refreshCueList();v.currentTime=track.rows[cueIndex].start};
el('language').value=track.mode;el('placement').value=track.position;el('captionSize').value=track.size;
for(const [id,key] of [['language','mode'],['placement','position'],['captionSize','size']]){
 el(id).onchange=()=>{track[key]=key==='size'?Number(el(id).value):el(id).value;saveDraft()};
}
for(const lang of ['ja','en']){
 el(lang).oninput=()=>{const row=track.rows[cueIndex];row[lang]=el(lang).value;
 el('cueList').selectedOptions[0].text=cueLabel(row,cueIndex);saveDraft()};
}
for(const id of ['cueStart','cueEnd']){
 el(id).onchange=()=>{const a=el('cueStart').valueAsNumber,b=el('cueEnd').valueAsNumber;
 if(!(a>=0&&b>a&&b<=v.duration+.05)){status.textContent='字幕の開始・終了時刻を確認してください。';refreshCueList();return}
 Object.assign(track.rows[cueIndex],{start:a,end:b});refreshCueList();saveDraft()};
}
function enableCaptions(){if(track.mode==='off'){track.mode='both';el('language').value='both'}}
el('newCue').onclick=()=>{try{const [start,end]=bounds();
 track.rows.push({start,end,ja:'',en:''});cueIndex=track.rows.length-1;enableCaptions();
 refreshCueList();saveDraft();el('ja').focus()}catch(err){status.textContent=err.message}};
el('removeCue').onclick=()=>{track.rows.splice(cueIndex,1);cueIndex=Math.min(cueIndex,track.rows.length-1);refreshCueList();saveDraft()};
el('captions').ontoggle=async()=>{
 if(!el('captions').open)return;
 try{const response=await fetch('analyses');if(!response.ok)throw Error('解析結果を読み込めません。');
 const sources=await response.json();const select=el('analysisSource');select.replaceChildren();
 sources.forEach(({name,id})=>select.add(new Option(name,id)));
 if(!sources.length)select.add(new Option('この動画の解析結果はありません',''));
 el('importCaptions').disabled=!sources.length;
 }catch(err){status.textContent=err.message}
};
el('importCaptions').onclick=async()=>{
 if(track.rows.length&&!confirm('編集中の字幕を選んだ解析結果で置き換えますか？'))return;
 try{const response=await fetch('analysis/'+el('analysisSource').value);const data=await response.json();
 if(!response.ok)throw Error(data.error);
 track.rows=data;cueIndex=data.length?0:-1;enableCaptions();refreshCueList();saveDraft();
 status.textContent=data.length+'件の字幕を取り込みました。';
 }catch(err){status.textContent=err.message}
};
refreshCueList();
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
