import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from clip_downloader.download import deno_path
from clip_downloader.preview import PreviewServer, editor_page
from clip_downloader.scouting import SCRIPT


class ScoutingTests(unittest.TestCase):
    def test_controls_preserve_playback_and_handle_save_failure(self):
        harness = r"""
const assert=(x,m)=>{if(!x)throw Error(m)};
const elements={reviewSpeed:{value:'1'},captureReview:{}};
const keys={},events={};
const document={getElementById:id=>elements[id],addEventListener:(type,fn)=>keys[type]=fn};
const window={addEventListener:()=>{}};
const onVideo=(type,fn)=>events[type]=fn;
const v={currentTime:0,duration:300,paused:false,playbackRate:1};
const initial={reviewPosition:100,reviewRate:1.5};
let ranges=[],titles=[],selected=-1,ok=true,saves=0;
const s={value:'0'},e={value:'30'},status={textContent:''};
const fmt=x=>String(x),renderRanges=()=>{},saveDraft=()=>{saves++;return ok};
"""
        checks = r"""
assert(restoreReview(),'restore');assert(v.currentTime===100&&v.playbackRate===1.5,'position/rate');
captureReview();assert(JSON.stringify(ranges)==='[[70,100]]','30 source seconds');
assert(v.currentTime===100&&!v.paused,'uninterrupted playback');
captureReview();assert(ranges.length===1,'duplicate');
v.currentTime=12;captureReview();assert(JSON.stringify(ranges[1])==='[0,12]','near start');
ok=false;v.currentTime=150;captureReview();assert(ranges.length===2&&selected===1,'rollback');ok=true;
const key={code:'KeyB',target:{closest:()=>true},preventDefault:()=>{}};
keys.keydown(key);assert(ranges.length===2,'typing');
keys.keydown({...key,repeat:true,target:{closest:()=>false}});assert(ranges.length===2,'repeat');
keys.keydown({...key,target:{closest:()=>false}});assert(ranges.length===3,'shortcut');
reviewSpeed.value='2';reviewSpeed.onchange();assert(v.playbackRate===2,'speed');
assert(reviewState().reviewPosition===150&&reviewState().reviewRate===2,'snapshot');
const before=saves;events.pause();assert(saves===before+1,'pause persistence');
console.log('scouting behavior passed');
"""
        result = subprocess.run([deno_path(), 'eval', harness + SCRIPT + checks], capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_validation_and_editor_separation(self):
        self.assertIn('id="captureReview"', editor_page(False))
        self.assertNotIn('id="captureReview"', editor_page(True))
        with tempfile.TemporaryDirectory() as directory:
            server = PreviewServer(Path(directory) / 'drafts.db')
            try:
                state = {'ranges': [], 'selected': -1, 'revision': 0, 'start': '0', 'end': '30', 'zoom': '100%'}
                for position, rate in [(-1, 1), (float('nan'), 1), (0, 99), (True, 1)]:
                    with self.assertRaises(ValueError):
                        server.save_draft('invalid', dict(state, reviewPosition=position, reviewRate=rate))
                self.assertEqual(server.save_draft('valid', dict(state, reviewPosition=45, reviewRate=2)), 1)
                self.assertEqual(json.loads(json.dumps(server.load_draft('valid')))['reviewPosition'], 45)
            finally:
                server.close()
