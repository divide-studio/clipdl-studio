import subprocess
import unittest

from clip_downloader.caption_input import SCRIPT
from clip_downloader.download import deno_path


class CaptionInputTests(unittest.TestCase):
    def test_composition_debounce_and_focus_flush(self):
        harness = r"""
const saveState={},el=id=>id==='saveState'?saveState:null;
const events={},windowEvents={},timers=new Map();let counter=0,rebuilds=0,saves=0,labels=0;
const document={addEventListener:(name,handler)=>events[name]=handler};
const window={addEventListener:(name,handler)=>windowEvents[name]=handler};
const setTimeout=(fn)=>{timers.set(++counter,fn);return counter};
const clearTimeout=id=>timers.delete(id);
const rebuildLiveCues=()=>rebuilds++,refreshCueList=()=>{},updateEditedCueLabel=()=>labels++;
const saveDraft=()=>{saves++;return true};
const target={matches:()=>true};
const assert=(value,message)=>{if(!value)throw Error(message)};
"""
        checks = r"""
queueCaptionEdit({});queueCaptionEdit({});
assert(saveState.textContent==='編集中','dirty state');
assert(timers.size===1&&rebuilds===0&&saves===0,'debounce');
events.compositionstart({target});
queueCaptionEdit({isComposing:true});queueCaptionEdit({isComposing:true});
assert(timers.size===0&&!flushCaptionEdit()&&saves===0,'composition');
events.compositionend({target});
assert(timers.size===1,'commit scheduled');
events.focusout({target});
assert(rebuilds===1&&saves===1&&labels===1&&timers.size===0,'blur flush');
queueCaptionEdit({});
windowEvents.pagehide();
assert(rebuilds===2&&saves===2&&!pendingCaptionEdit,'close flush');
queueCaptionEdit({});
assert(flushCaptionEdit(false)&&rebuilds===3&&saves===2,'explicit save avoids recursion');
"""
        result = subprocess.run([deno_path(), 'eval', harness+SCRIPT+checks], capture_output=True,
                                text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
