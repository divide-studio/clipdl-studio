"""Separate playback indication from the TL selected for editing."""
SCRIPT = r"""
let followedCue=-1;
function playbackCueIndex(){
 return track.rows.findIndex((row,i)=>row.start<=v.currentTime&&v.currentTime<(displayEnds.get(i)??row.end)&&!row.commentary_only);
}
function markPlaybackCue(){
 const index=playbackCueIndex();
 for(const button of el('cueList').querySelectorAll('.cue-row')){
  const active=Number(button.dataset.index)===index;
  button.classList.toggle('playback-current',active);
  if(active)button.setAttribute('aria-current','time');else button.removeAttribute('aria-current');
 }
 return index;
}
function followPlayback(force=false){
 const i=markPlaybackCue();
 if(i<0){followedCue=-1;if(force)status.textContent='現在の再生位置にTLがありません。';return}
 if(!force&&(captionComposing.size||document.activeElement?.closest('input,textarea,select,[contenteditable=true]')))return;
 if(!force&&i===followedCue)return;
 if(!visibleCue(track.rows[i])){
  if(track.rows[i].hidden&&track.hideHiddenTL){if(force)status.textContent='このTLは非表示TLの絞り込み対象です。';return}
  if(!force)return;
  revealCue(track.rows[i]);refreshCueList();
 }
 followedCue=i;
 if(!track.playbackPreviewOnly){
  leaveInline();el('row'+cueIndex)?.setAttribute('aria-pressed','false');
  cueIndex=i;updateFields();el('row'+i)?.setAttribute('aria-pressed','true');
 }
 el('row'+i)?.scrollIntoView({block:'nearest'});
}
el('playbackPreviewOnly').checked=track.playbackPreviewOnly;
el('playbackPreviewOnly').onchange=()=>{
 track.playbackPreviewOnly=el('playbackPreviewOnly').checked;followedCue=-1;saveDraft();followPlayback();
};
el('followTL').onclick=()=>followPlayback(true);
onVideo('timeupdate',()=>followPlayback());
onVideo('seeked',()=>{followedCue=-1;followPlayback()});
document.addEventListener('keydown',event=>{
 if(!['ArrowUp','ArrowDown'].includes(event.key)||event.isComposing||event.keyCode===229||captionComposing.size||
    event.ctrlKey||event.altKey||event.metaKey||event.shiftKey||
    event.target.closest?.('input,textarea,select,[contenteditable=true],[role=textbox],video')||
    document.activeElement?.closest?.('input,textarea,select,[contenteditable=true],[role=textbox],video')||
    document.querySelector('dialog[open]')||cueMenu.matches(':popover-open'))return;
 if(document.body.classList.contains('preview-mode'))return;
 const direction=event.key==='ArrowDown'?1:-1;
 let index=cueIndex<0?(direction>0?0:track.rows.length-1):cueIndex+direction;
 while(index>=0&&index<track.rows.length&&!visibleCue(track.rows[index]))index+=direction;
 event.preventDefault();event.stopImmediatePropagation();
 if(index<0||index>=track.rows.length)return;
 leaveInline();el('row'+cueIndex)?.setAttribute('aria-pressed','false');
 cueIndex=index;updateFields();const button=el('row'+index);
 button?.setAttribute('aria-pressed','true');button?.focus({preventScroll:true});button?.scrollIntoView({block:'nearest'});
},true);
"""
