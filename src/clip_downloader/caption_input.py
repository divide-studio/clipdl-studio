"""Debounced caption rendering and persistence; keep IME composition uninterrupted."""
SCRIPT = r"""
var pendingCaptionEdit=false,captionEditTimer=null,captionListDirty=false;
var captionComposing=new Set();
function queueCaptionEdit(event,refreshList=false){
 if(el('saveState'))el('saveState').textContent='編集中';
 pendingCaptionEdit=true;captionListDirty=captionListDirty||refreshList;
 clearTimeout(captionEditTimer);
 if(event?.isComposing||captionComposing.size)return;
 captionEditTimer=setTimeout(()=>flushCaptionEdit(),300);
}
function flushCaptionEdit(save=true){
 if(!pendingCaptionEdit)return true;
 if(captionComposing.size)return false;
 clearTimeout(captionEditTimer);captionEditTimer=null;pendingCaptionEdit=false;
 if(typeof updateEditedCueLabel==='function')updateEditedCueLabel();
 rebuildLiveCues();
 if(captionListDirty){captionListDirty=false;refreshCueList()}
 return save?saveDraft():true;
}
document.addEventListener('compositionstart',event=>{
 if(!event.target.matches('textarea'))return;
 captionComposing.add(event.target);clearTimeout(captionEditTimer);
},true);
document.addEventListener('compositionend',event=>{
 if(!captionComposing.delete(event.target))return;
 if(pendingCaptionEdit)queueCaptionEdit();
},true);
document.addEventListener('focusout',event=>{
 if(event.target.matches('textarea'))flushCaptionEdit();
},true);
window.addEventListener('pagehide',()=>flushCaptionEdit());
window.addEventListener('beforeunload',()=>flushCaptionEdit());
"""
