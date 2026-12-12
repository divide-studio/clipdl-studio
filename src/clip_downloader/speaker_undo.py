"""Session-local undo for speaker assignment without replacing caption edits."""
SCRIPT = r"""
const speakerUndoHistory=[];
function changeSpeakers(rows,name){
 const after=name.trim(),changes=[];
 for(const row of new Set(rows)){
  if(!row||!track.rows.includes(row)||(row.speaker??'')===after)continue;
  changes.push({row,before:row.speaker,had:Object.hasOwn(row,'speaker'),after});
  row.speaker=after;
 }
 if(changes.length){
  speakerUndoHistory.push({changes,selected:track.rows[cueIndex]});
  if(speakerUndoHistory.length>100)speakerUndoHistory.shift();
 }
}
function undoSpeakerAssignment(){
 let entry,changes;
 while(speakerUndoHistory.length){
  entry=speakerUndoHistory.pop();
  changes=entry.changes.filter(item=>track.rows.includes(item.row)&&item.row.speaker===item.after);
  if(changes.length)break;
 }
 if(!changes?.length)return false;
 for(const item of changes){
  if(item.had)item.row.speaker=item.before;else delete item.row.speaker;
 }
 const row=changes.some(item=>item.row===entry.selected)?entry.selected:changes[0].row;
 if(!visibleCue(row))el('unassignedOnly').checked=false;
 cueIndex=track.rows.indexOf(row);leaveInline();
 refreshCueList(true);rebuildLiveCues();saveDraft();
 el('row'+cueIndex)?.focus({preventScroll:true});el('row'+cueIndex)?.scrollIntoView({block:'nearest'});
 status.textContent='話者の変更を取り消しました（'+changes.length+'件）。';
 return true;
}
document.addEventListener('keydown',event=>{
 if(!event.ctrlKey||event.key.toLowerCase()!=='z'||event.altKey||event.metaKey||event.shiftKey||
    event.repeat||event.isComposing||event.keyCode===229||captionComposing.size||
    event.target.closest?.('input,textarea,select,[contenteditable=true],[role=textbox]')||
    document.activeElement?.closest?.('input,textarea,select,[contenteditable=true],[role=textbox]')||
    document.querySelector('dialog[open]')||cueMenu.matches(':popover-open'))return;
 if(undoSpeakerAssignment()){event.preventDefault();event.stopImmediatePropagation()}
},true);
"""
