"""Number shortcuts for the active TL, with stable per-video speaker slots."""
SCRIPT = r"""
function currentSpeakerOrder(){
 const order=Array.isArray(track.speakerOrder)?[...track.speakerOrder]:[];
 const names=[...new Set(track.rows.map(row=>row.speaker?.trim()).filter(Boolean))].sort();
 for(const name of names){if(!order.includes(name)&&order.length<256)order.push(name)}
 track.speakerOrder=order;return order;
}
function refreshSpeakerShortcutHint(order){
 const text=order.slice(0,9).map((name,i)=>(i+1)+': '+name).join(' ／ ');
 el('speakerShortcutHint').textContent=text?'数字キー '+text:'話者を設定すると、数字キー1〜9で選択中のTLに適用できます。';
}
document.addEventListener('keydown',event=>{
 if(event.isComposing||event.keyCode===229||event.repeat||event.ctrlKey||event.altKey||event.metaKey||event.shiftKey||
    captionComposing.size||! /^[1-9]$/.test(event.key))return;
 if(event.target.closest?.('input,textarea,select,[contenteditable="true"],[role="textbox"]')||
    document.activeElement?.closest?.('input,textarea,select,[contenteditable="true"],[role="textbox"]')||
    document.querySelector('dialog[open]'))return;
 const row=track.rows[cueIndex],name=currentSpeakerOrder()[Number(event.key)-1];
 if(!row||!name)return;
 event.preventDefault();event.stopImmediatePropagation();
 checkedRows.delete(row);assignSpeaker([row],name);
 el('row'+cueIndex)?.focus();
 status.textContent='数字 '+event.key+'：選択したTLに「'+name+'」を適用しました。';
},true);
"""
