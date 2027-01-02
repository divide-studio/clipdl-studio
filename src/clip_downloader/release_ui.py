"""Embedded publication panel; no external Studio frontend required."""
HTML = r'''<style>
#releaseDialog{width:min(900px,92vw);max-height:88vh;box-sizing:border-box;background:#ffffff;color:#252525;border:1px solid #dddddf;border-radius:16px}
#releaseDialog form{display:grid;gap:12px}#releaseDialog label{display:block}#releaseDialog input:not([type=checkbox]),#releaseDialog textarea{width:100%;padding:6px;font:inherit;box-sizing:border-box}
#releaseDialog textarea{min-height:110px}#releaseDialog .release-row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
#releaseDialog input[type=checkbox]{width:auto}#releaseStatus{white-space:pre-wrap}#releaseImage{max-width:45%;height:auto}#releaseVideo{max-width:100%;max-height:50vh}
#editorialReview{padding:12px 16px;background:#eff7f6;border-left:4px solid #107569;line-height:1.6}
#editorialReview summary{font-weight:bold;cursor:pointer}
#editorialExamples{white-space:pre-wrap;max-height:145px;overflow:auto;background:white;padding:8px}
#editorialReview textarea{min-height:76px}
</style><dialog id="releaseDialog"><form method="dialog"><div class="release-row"><strong>公開準備</strong><button style="margin-left:auto">閉じる</button></div>
<p>Windows内で素材を準備します。最後に確認して非公開アップロードします。公開・予約はYouTube Studioで行ってください。</p>
<details open id="editorialReview"><summary>独自性を確認　元配信にどんな発見を加えましたか？</summary>
<p>再審査の指摘を踏まえ、字幕や翻訳に加えて、比較・解説・構成が生む面白さを完成映像で確認してください。</p>
<div id="editorialExamples"></div>
<label>制作メモ（下書きごとに保存・投稿には含めません）<textarea id="editorialMemo" maxlength="6000" placeholder="① 視聴者に伝える問い&#10;② 根拠となる発言と元配信の時刻&#10;③ 完成版のどこで何を比較・解説したか、過去作との違い"></textarea></label>
<button type="button" id="editorialSave">メモを保存</button> <span id="editorialState" role="status"></span>
<p>解説の量で収益化の可否は判定できません。引用の前後で意味が変わっていないか、チャンネル内の他作品と内容が重なっていないかも確認してください。</p></details>
<label>投稿先チャンネルID<input id="releaseChannel" placeholder="UCから始まるチャンネルID" required></label>
<div><button type="button" id="releaseConnect">投稿用YouTube接続</button><span>　YouTube連携タブのOAuth JSONを使います。</span></div>
<label>元配信URL<input id="releaseSource"></label>
<label>タイトル（英語・100文字以内、空欄で生成）<input id="releaseTitle" maxlength="100"></label>
<label>概要欄（英語・5000文字以内、空欄で生成）<textarea id="releaseDescription" maxlength="5000"></textarea></label>
<label>イントロBGMのクレジット（イントロを使う場合は必須）<input id="releaseBgm"></label>
<label>サムネイルの英語2文（100文字以内、空欄で生成）<input id="releaseHook" maxlength="100"></label>
<div class="release-row"><label>参考スクショの秒数<input id="releaseTime" type="number" min="0" step="0.1"></label>
<label>または完成サムネイル（2MB以内）<input id="releaseFile" type="file" accept="image/png,image/jpeg"></label></div>
<p>標準サムネイルは指定時刻のスクショに英語を配置します。AI画像生成は使いません。</p>
<label>視聴者設定<select id="releaseKids"><option value="">選択してください</option><option value="false">子ども向けではない</option><option value="true">子ども向け</option></select></label>
<div class="release-row"><label><input type="checkbox" id="releaseJa">現在の日本語を承認</label><label><input type="checkbox" id="releaseEn">現在の英語を承認</label></div>
<div class="release-row"><button type="button" id="releasePrepare">素材を準備</button><button type="button" id="releaseCancel">処理を停止</button><button type="button" id="releaseFolder">保存フォルダーを開く</button></div>
<p id="releaseStatus" role="status"></p><img id="releaseImage" alt="準備したサムネイル" hidden><video id="releaseVideo" controls preload="none" hidden></video>
<p id="releaseFiles"></p><label><input type="checkbox" id="releaseReviewed">MP4・サムネイル・公開文・6言語CCを確認した</label>
<button type="button" id="releaseUpload">非公開アップロード / 続きから再開</button></form></dialog>'''

SCRIPT = r'''
const releaseDialog=document.getElementById('releaseDialog');
const releaseStatus=document.getElementById('releaseStatus');
let releaseTimer=null,releaseApplied='',releaseSnapshot='',releaseBusy=false;
const releaseFields={title:'releaseTitle',description:'releaseDescription',hook:'releaseHook',channel_id:'releaseChannel',source_url:'releaseSource',bgm_credit:'releaseBgm'};
const editorialMemo=document.getElementById('editorialMemo');
const editorialState=document.getElementById('editorialState');
let editorialLoaded=false,editorialDirty=false;
function editorialExamples(rows,selected){
 const examples=[];
 for(const row of rows){
  if(row.hidden||!row.commentary_only)continue;
  const text=(row.ja||'').trim()||(row.en||'').trim();
  if(!text||!selected.some(([a,b])=>row.start<b&&row.end>a))continue;
  const sec=Math.floor(row.start);
  examples.push(Math.floor(sec/60)+':'+String(sec%60).padStart(2,'0')+'　'+text);
 }
 return examples.length?'本編の選択範囲に重なる解説行（素材内の開始時刻）\n'+examples.join('\n'):
 '本編の選択範囲に解説行はありません。ナレーションや映像の比較で伝えた発見を見直してください。';
}
editorialMemo.addEventListener('input',event=>{
 event.stopPropagation();editorialDirty=true;editorialState.textContent='未保存';
});
document.getElementById('editorialSave').onclick=async()=>{
 const memo=editorialMemo.value;
 try{
  await releasePost('editorial',{memo});
  if(memo===editorialMemo.value){editorialDirty=false;editorialLoaded=true;editorialState.textContent='保存しました。'}
 }catch(error){editorialState.textContent=error.message}
};
function releaseSignature(){return JSON.stringify([track,ranges.length?ranges:[bounds()]])}
async function releasePost(action,data={}){const response=await fetch('release-'+action,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});const result=await response.json();if(!response.ok)throw Error(result.error);return result}
function releaseApply(bundle){if(!bundle?.visual_hash)return;const key=JSON.stringify(bundle);if(key===releaseApplied)return;releaseApplied=key;for(const [field,id] of Object.entries(releaseFields))document.getElementById(id).value=bundle[field]||'';
 document.getElementById('releaseKids').value=String(bundle.made_for_kids);document.getElementById('releaseTime').value=bundle.thumbnail_time??0;
 const image=document.getElementById('releaseImage');image.src='release-asset/thumbnail?v='+bundle.hashes.thumbnail;image.hidden=false;
 const video=document.getElementById('releaseVideo');video.src='release-asset/video?v='+bundle.hashes.video;video.hidden=false;
 const files=document.getElementById('releaseFiles');files.replaceChildren(document.createTextNode('CC：'));
 for(const lang of Object.keys(bundle.cc)){const link=document.createElement('a');link.href='release-asset/'+lang;link.target='_blank';link.textContent=lang+' ';files.append(link)}
 document.getElementById('releaseReviewed').checked=false;
}
async function releasePoll(){clearTimeout(releaseTimer);try{const response=await fetch('release-status');const result=await response.json();if(!response.ok)throw Error(result.error||'状態取得失敗');if(!editorialLoaded&&!editorialDirty){editorialMemo.value=result.editorial||'';editorialLoaded=true}releaseBusy=result.busy;releaseStatus.textContent=result.message||'字幕を確認して素材を準備してください。';releaseApply(result.bundle);
 if(!document.getElementById('releaseSource').value)document.getElementById('releaseSource').value=result.source_url||'';
 for(const id of ['releaseConnect','releasePrepare','releaseUpload'])document.getElementById(id).disabled=result.busy;
 document.getElementById('releaseCancel').disabled=!result.busy;
 if(result.busy)releaseTimer=setTimeout(releasePoll,1000);
 }catch(error){releaseStatus.textContent=error.message}}
async function releaseData(){if(releaseSnapshot!==releaseSignature()){document.getElementById('releaseJa').checked=false;document.getElementById('releaseEn').checked=false;document.getElementById('releaseReviewed').checked=false;releaseSnapshot=releaseSignature();throw Error('字幕・区間が変更されました。再確認・承認してください。')}
 const kids=document.getElementById('releaseKids').value;if(!kids)throw Error('視聴者設定を選択してください。');
 const data={captions:track,ranges:ranges.length?ranges:[bounds()],approved_ja:document.getElementById('releaseJa').checked,approved_en:document.getElementById('releaseEn').checked,reviewed:document.getElementById('releaseReviewed').checked,made_for_kids:kids==='true',thumbnail_time:Number(document.getElementById('releaseTime').value)};
 for(const [field,id] of Object.entries(releaseFields))data[field]=document.getElementById(id).value;
 const file=document.getElementById('releaseFile').files[0];if(file){if(file.size>2*1024*1024)throw Error('画像は2MB以内にしてください。');data.thumbnail_data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=()=>reject(Error('画像を読み込めません。'));reader.readAsDataURL(file)})}return data}
document.getElementById('releaseOpen').onclick=async()=>{try{if(!saveDraft())return;releaseSnapshot=releaseSignature();document.getElementById('releaseJa').checked=false;document.getElementById('releaseEn').checked=false;document.getElementById('releaseReviewed').checked=false;document.getElementById('releaseTime').value=referenceTimes()[0]??bounds()[0];document.getElementById('editorialExamples').textContent=editorialExamples(track.rows,ranges.length?ranges:[bounds()]);
 document.getElementById('editorialReview').open=true;
 releaseDialog.showModal();await releasePoll()}catch(error){status.textContent=error.message}};
for(const [id,action] of [['releasePrepare','prepare'],['releaseUpload','upload']])document.getElementById(id).onclick=async()=>{try{if(typeof renderId!=='undefined'&&renderId)throw Error('進行中の書き出しを完了または停止してください。');await releasePost(action,await releaseData());await releasePoll()}catch(error){releaseStatus.textContent=error.message}};
document.getElementById('releaseConnect').onclick=async()=>{try{await releasePost('connect',{channel_id:document.getElementById('releaseChannel').value});await releasePoll()}catch(error){releaseStatus.textContent=error.message}};
document.getElementById('releaseCancel').onclick=async()=>{try{await releasePost('cancel');releaseStatus.textContent='停止要求を送りました。翻訳中の場合は現在の処理終了後に停止します。'}catch(error){releaseStatus.textContent=error.message}};
document.getElementById('releaseFolder').onclick=async()=>{try{await releasePost('folder')}catch(error){releaseStatus.textContent=error.message}};
releaseDialog.addEventListener('input',()=>{document.getElementById('releaseReviewed').checked=false});
document.getElementById('releaseReviewed').addEventListener('input',event=>event.stopPropagation());
releaseDialog.addEventListener('close',()=>document.getElementById('releaseVideo').pause());
'''
