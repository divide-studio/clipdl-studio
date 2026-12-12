import subprocess
import unittest

from clip_downloader.download import deno_path
from clip_downloader.speaker_shortcuts import SCRIPT


class SpeakerShortcutTests(unittest.TestCase):
    def test_single_row_assignment_guards_and_stable_slots(self):
        harness = r'''
let handler, applied=0, cueIndex=0, filtered=false;
const track={rows:[{speaker:'A'},{speaker:'B'}]}, checkedRows=new Set(track.rows);
const captionComposing=new Set(), status={}, hint={};
const plain={closest:()=>null}, input={closest:()=>true};
const document={activeElement:plain,addEventListener:(n,fn)=>handler=fn,querySelector:()=>null};
const el=id=>id==='speakerShortcutHint'?hint:{focus:()=>{},scrollIntoView:()=>{}};
const changeSpeakers=(rows,name)=>{for(const row of rows)row.speaker=name.trim()};
const visibleCue=row=>!filtered||!row.speaker;
const refreshCueList=preserve=>{if(!track.rows[cueIndex]&&!preserve)cueIndex=0};
const rebuildLiveCues=()=>{},saveDraft=()=>{applied++};
const assert=(x,m)=>{if(!x)throw Error(m)};
const press=(extra={})=>handler({key:'2',target:plain,preventDefault:()=>{},stopImmediatePropagation:()=>{},...extra});
'''
        checks = r'''
refreshSpeakerShortcutHint(currentSpeakerOrder());
assert(hint.textContent.includes('1: A')&&hint.textContent.includes('2: B'),'mapping');
press();
assert(applied===1&&track.rows[0].speaker==='B'&&track.rows[1].speaker==='B'&&cueIndex===1,'single row and next');
assert(currentSpeakerOrder().join(',')==='A,B','stable slots');
assert(!checkedRows.has(track.rows[0])&&checkedRows.has(track.rows[1]),'single selection');
for(const flag of ['isComposing','repeat','ctrlKey','altKey','metaKey','shiftKey'])press({[flag]:true});
press({keyCode:229});press({target:input});press({key:'0'});press({key:'9'});
document.activeElement=input;press();document.activeElement=plain;
captionComposing.add(1);press();captionComposing.clear();
document.querySelector=()=>({});press();document.querySelector=()=>null;
assert(applied===1,'input guards');
cueIndex=0;press({key:'1'});assert(applied===2&&track.rows[0].speaker==='A','restore first slot');
cueIndex=-1;press();assert(applied===2,'no selection');
assert(JSON.parse(JSON.stringify(track)).speakerOrder.join(',')==='A,B','serialized slots');
track.rows.splice(0,track.rows.length,{speaker:''},{speaker:'',hidden:true},{speaker:''},
 {speaker:'',hidden:true},{speaker:'',commentary_only:true},{speaker:'A'},{speaker:''});
filtered=true;cueIndex=2;press({key:'1'});
assert(cueIndex===6&&track.rows[2].speaker==='A','skip hidden commentary and filtered rows');
press({key:'1'});assert(cueIndex===-1&&track.rows[0].speaker==='','no wrap to earlier unassigned');
filtered=false;cueIndex=6;press({key:'2'});assert(cueIndex===6,'last row retained without filter');
'''
        result = subprocess.run([deno_path(), 'eval', harness+SCRIPT+checks],
                                capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
