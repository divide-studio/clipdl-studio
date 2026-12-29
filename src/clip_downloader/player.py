"""Dedicated native WebView2 window, isolated from Tk's UI event loop."""
import multiprocessing as mp
import queue
import tempfile
import threading
import time
from pathlib import Path


def check_lite_waveform(window):
    """Exercise WebView2 with the local range-player smoke fixture."""
    window.evaluate_js("zoom.value='100%';zoom.dispatchEvent(new Event('change'))")
    time.sleep(.3)
    result = window.evaluate_js("""
        (()=>{
         const wave=el('cutWave'), bar=el('cutOverview'), rect=wave.getBoundingClientRect();
         if(!rect.width||!el('cutAudio').width||el('cutParts').children.length!==2)return 'overview';
         if(innerWidth>660 && el('rangeList').getBoundingClientRect().left<v.getBoundingClientRect().right-1)return 'layout';
         if(el('cutTimeline').getBoundingClientRect().top<v.getBoundingClientRect().bottom)return 'timeline';
         const fire=(node,type,x)=>node.dispatchEvent(new PointerEvent(type,
          {pointerId:44,clientX:rect.left+rect.width*x,bubbles:true,cancelable:true}));
         wave.setPointerCapture=()=>{};
         bar.setPointerCapture=()=>{};
         fire(bar,'pointerdown',0);
         el('cutIn').click();
         if(el('cutScale').textContent!=='10秒')return 'zoom';
         fire(wave,'pointerdown',.7);fire(wave,'pointermove',.2);fire(wave,'pointerup',.2);
         if(selected!==-1||s.value!==fmt(2)||e.value!==fmt(7))return 'select';
         el('addRange').click();
         fire(el('cutStart'),'pointerdown',.2);fire(wave,'pointerup',.3);
         fire(el('cutEnd'),'pointerdown',.7);fire(wave,'pointerup',.8);
         if(s.value!==fmt(3)||e.value!==fmt(8)||ranges.at(-1)[0]!==2)return 'edges';
         el('updateRange').click();
         fire(wave,'pointerdown',.1);fire(wave,'pointermove',.4);
         document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}));
         if(s.value!==fmt(3)||e.value!==fmt(8)||el('cutParts').children.length!==3)return 'cancel';
         const band=el('cutBand'),index=selected;
         if(getComputedStyle(band).cursor!=='grab'||getComputedStyle(band).pointerEvents==='none')return 'band';
         fire(band,'pointerdown',.5);fire(wave,'pointermove',.9);
         const rightLimit=Math.min(12,v.duration);
         if(s.value!==fmt(rightLimit-5)||e.value!==fmt(rightLimit))return 'right limit';
         fire(wave,'pointermove',.1);
         if(s.value!==fmt(0)||e.value!==fmt(5))return 'left limit';
         document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}));
         if(s.value!==fmt(3)||e.value!==fmt(8))return 'move cancel';
         fire(band,'pointerdown',.5);fire(wave,'pointerup',.6);
         if(s.value!==fmt(4)||e.value!==fmt(9)||selected!==index||ranges[index][0]!==3)return 'move';
         el('updateRange').click();
         if(ranges[index][0]!==4||ranges[index][1]!==9)return 'move update';
         fire(band,'pointerdown',.6);fire(wave,'pointerup',.5);
         el('updateRange').click();
         band.dispatchEvent(new PointerEvent('pointerdown',{pointerId:44,clientX:rect.left+rect.width*.4,
           bubbles:true,cancelable:true,shiftKey:true}));
         fire(wave,'pointermove',.6);
         if(s.value!==fmt(4)||e.value!==fmt(6))return 'new inside selection';
         fire(wave,'pointercancel',.6);
         fire(band,'pointerdown',.4);fire(wave,'pointerup',.4);
         if(Math.abs(v.currentTime-4)>.1)return 'seek';
         wave.dispatchEvent(new WheelEvent('wheel',{deltaX:rect.width/10,cancelable:true}));
         if(Math.abs(v.currentTime-5)>.1)return 'scroll';
         el('range').click();
         if(stopAt!==8||Math.abs(v.currentTime-3)>.1||v.paused)return 'play range';
         el('videoStart').click();
         if(!v.paused||stopAt!==null||v.currentTime>.1)return 'video start';
         el('rangeStart').click();
         if(!v.paused||Math.abs(v.currentTime-3)>.1||s.value!==fmt(3)||e.value!==fmt(8))return 'range start';
         const req=new XMLHttpRequest();req.open('GET',location.href,false);req.send();
         const data=JSON.parse(new DOMParser().parseFromString(req.responseText,'text/html').querySelector('#draft').dataset.state);
         return JSON.stringify(data.ranges.at(-1))==='[3,8]'?'ok':'draft';
        })()
    """)
    if result != 'ok':
        raise RuntimeError(f'Lite版の範囲クリップ波形を確認できませんでした。{result}')


def check_lite_candidates(window):
    """Exercise the candidate list with short source intervals and no external services."""
    result = window.evaluate_js("""
        (()=>{
         ranges.splice(0);titles.splice(0);selected=-1;renderRanges();
         const key=(code,options={})=>document.dispatchEvent(new KeyboardEvent('keydown',
           {code,key:code,bubbles:true,cancelable:true,...options}));
         const add=(a,b)=>{v.currentTime=a;key('KeyI');v.currentTime=b;key('KeyO');key('Enter')};
         add(1,1.5);add(2,2.5);add(3,3.5);
         if(JSON.stringify(ranges)!=='[[1,1.5],[2,2.5],[3,3.5]]')return 'I/O/Enter';
         key('ArrowLeft');if(Math.abs(v.currentTime-2.5)>.02)return 'left';
         key('ArrowRight',{shiftKey:true});
         if(Math.abs(v.currentTime-Math.min(v.duration,12.5))>.02)return 'shift right';
         key('Delete');if(ranges.length!==2)return 'delete';
         key('KeyZ',{ctrlKey:true});if(ranges.length!==3)return 'undo';
         const rows=el('ranges').children;
         const input=rows[0].querySelector('.range-title');
         input.value='first';input.dispatchEvent(new Event('input'));
         rows[1].querySelector('.pick').click();
         const transfer=new DataTransfer();
         const send=(node,type)=>node.dispatchEvent(new DragEvent(type,
          {dataTransfer:transfer,bubbles:true,cancelable:true}));
         if(!send(rows[0].querySelector('img'),'dragstart'))return 'drag disabled';
         send(rows[2],'dragover');send(rows[2],'drop');
         if(titles[2]!=='first'||ranges[2][0]!==1||rows[0].querySelector('.pick').checked)return 'order';
         rows[1].querySelector('img').dispatchEvent(new MouseEvent('dblclick',{bubbles:true}));
         if(selected!==1||stopAt!==3.5||v.paused)return 'audition';
         v.pause();stopAt=null;
         const before=ranges.length;
         rows[0].querySelector('input.range-title').dispatchEvent(
          new KeyboardEvent('keydown',{code:'Delete',bubbles:true}));
         if(ranges.length!==before)return 'editing';
         const req=new XMLHttpRequest();req.open('GET',location.href,false);req.send();
         const draft=JSON.parse(new DOMParser().parseFromString(req.responseText,'text/html').querySelector('#draft').dataset.state);
         if(JSON.stringify(draft.included)!=='[false,true,true]')return 'saved flags';
         el('exportMode').value='split';el('export').click();
         return 'ok';
        })()
    """)
    if result != "ok":
        raise RuntimeError(f"候補一覧の確認に失敗しました。{result}")
    for count in (2, 1):
        if count == 1:
            window.evaluate_js("el('exportMode').value='join';el('export').click()")
        deadline = time.monotonic() + 15
        while window.evaluate_js("el('export').disabled"):
            if time.monotonic() > deadline:
                raise RuntimeError("Lite版の書き出し受付がタイムアウトしました。")
            time.sleep(.1)
        if not window.evaluate_js(f"status.textContent.startsWith('{count}件受付')"):
            raise RuntimeError("Lite版の書き出し件数が一致しません。")
    if not window.evaluate_js("Array.from(el('ranges').querySelectorAll('img')).some(img=>img.naturalWidth>0)"):
        raise RuntimeError("候補のサムネイルを確認できませんでした。")


def player_worker(url, events, closing, smoke=False, studio=False, lite=False, english=False):
    try:
        import webview
        title = "字幕編集" if studio else "下見・範囲クリップ"
        brand = "ClipDL Studio Lite" if lite else "ClipDL Studio"
        window = webview.create_window(f"{brand} — {title}", url, width=1120, height=900,
                                       min_size=(760, 600), maximized=lite and not studio)
        loaded = threading.Event()
        window.events.loaded += loaded.set
        window.events.closed += closing.set

        def monitor():
            try:
                deadline = time.monotonic() + 25
                while not closing.wait(0.1):
                    if not loaded.is_set():
                        if time.monotonic() > deadline:
                            raise RuntimeError("動画プレビューの起動がタイムアウトしました。")
                        continue
                    if smoke:
                        ready = window.evaluate_js("document.getElementById('video').readyState >= 2")
                        if not ready:
                            if time.monotonic() > deadline:
                                raise RuntimeError("動画を読み込めませんでした。")
                            continue
                        window.evaluate_js("document.getElementById('video').currentTime=0.5")
                        time.sleep(0.3)
                        value = window.evaluate_js("document.getElementById('markStart').click(); document.getElementById('start').value")
                        if value != "00:00:00.5":
                            raise RuntimeError(f"シーク位置が不一致です: {value}")
                        window.evaluate_js("v.play().catch(error=>{window.playError=error.message})")
                        playback_deadline = time.monotonic() + 4
                        while not window.evaluate_js("v.currentTime > 0.7"):
                            if time.monotonic() >= playback_deadline:
                                state = window.evaluate_js("[window.playError,v.currentTime,v.paused,v.readyState]")
                                raise RuntimeError(f"{title}で動画の再生が進みませんでした。{state}")
                            time.sleep(0.1)
                        saved = window.evaluate_js("""
                            document.getElementById('addRange').click();
                            zoom.value='150%'; zoom.dispatchEvent(new Event('change'));
                            revision >= 3 && ranges.length === 1 &&
                                parseFloat(getComputedStyle(document.documentElement).zoom) === 1.5
                        """)
                        if not saved:
                            raise RuntimeError("区間保存または表示倍率を確認できませんでした。")
                        if lite and studio:
                            result = window.evaluate_js("""
                                (()=>{
                                 el('editView').click();
                                 v.pause();
                                 el('newCue').click();
                                 const row=track.rows[cueIndex];
                                 if(!row)return null;
                                 el('ja').value='テスト字幕';
                                 el('ja').dispatchEvent(new Event('input'));
                                 const jaOnly=initial.japaneseOnly;
                                 const visible=getComputedStyle(el('translateEnglish')).display!=='none';
                                 const saved=saveDraft() && row.ja==='テスト字幕';
                                 el('previewView').click();
                                 return [saved && !el('releaseOpen') && !el('releaseDialog') &&
                                   !!el('export') && !!el('timelineAudio') &&
                                   document.body.classList.contains('preview-mode'), visible, jaOnly, track.mode];
                                })()
                            """)
                            if result != [True, english, not english, 'both' if english else 'ja']:
                                raise RuntimeError(f"Lite版の字幕・プレビュー切替を確認できませんでした。{result}")
                            events.put(("verified", "Lite版の字幕編集・プレビューを確認"))
                            break
                        if not studio:
                            if window.evaluate_js("Boolean(el('captions'))"):
                                raise RuntimeError("範囲クリップに字幕編集が表示されています。")
                            scout_ok = window.evaluate_js("""
                                el('reviewSpeed').value='1.5';el('reviewSpeed').dispatchEvent(new Event('change'));
                                const before=v.currentTime,count=ranges.length;
                                document.dispatchEvent(new KeyboardEvent('keydown',{code:'KeyB',bubbles:true}));
                                const continuing=!v.paused&&Math.abs(v.currentTime-before)<.3;
                                el('topicTitle').value='トピック全体';el('topicTitle').dispatchEvent(new Event('input'));
                                const names=document.querySelectorAll('#ranges .range-title');
                                names[0].value='区間1のタイトル';names[0].dispatchEvent(new Event('input'));
                                names[names.length-1].value='区間2のタイトル';names[names.length-1].dispatchEvent(new Event('input'));
                                v.pause();saveReviewPosition();
                                const check=new XMLHttpRequest();check.open('GET',location.href,false);check.send();
                                const stored=JSON.parse(new DOMParser().parseFromString(check.responseText,'text/html').querySelector('#draft').dataset.state);
                                continuing && ranges.length===count+1 && ranges.at(-1)[0]===0 &&
                                    stored.topicTitle==='トピック全体' && stored.topicTitles[0]==='区間1のタイトル' && stored.topicTitles.at(-1)==='区間2のタイトル' && stored.topicInput==='区間2のタイトル' &&
                                    stored.reviewRate===1.5 && Math.abs(stored.reviewPosition-v.currentTime)<.1
                            """)
                            if not scout_ok:
                                raise RuntimeError("下見の速度・候補保存・視聴位置保存を確認できませんでした。")
                            end_seek_ok = window.evaluate_js("""
                                v.pause();ranges.splice(0,ranges.length,[1,10],[8,10]);
                                titles.splice(0,titles.length,'長い区間','短い区間');renderRanges(false);
                                document.querySelectorAll('.range-end')[0].click();
                                const longOK=Math.abs(v.currentTime-5)<.1&&selected===0&&s.value===fmt(1)&&e.value===fmt(10);
                                document.querySelectorAll('.range-end')[1].click();
                                longOK&&Math.abs(v.currentTime-8)<.1&&selected===1&&v.paused&&
                                    JSON.stringify(ranges)==='[[1,10],[8,10]]'
                            """)
                            if not end_seek_ok:
                                raise RuntimeError("区間終了5秒前へのシークを確認できませんでした。")
                            if lite:
                                check_lite_waveform(window)
                                check_lite_candidates(window)
                            events.put(("verified", "下見の再生・候補追加・視聴位置保存を確認"))
                            break
                        captions_saved = window.evaluate_js("""
                            v.pause();v.currentTime=1;
                            el('cueList').dispatchEvent(new MouseEvent('contextmenu',{bubbles:true}));
                            if(!el('removeCue').disabled)throw Error('空の一覧で削除が有効です');
                            el('newCue').click();
                            el('ja').value='字幕';el('ja').dispatchEvent(new Event('input'));flushCaptionEdit();
                            el('en').value='Captions';el('en').dispatchEvent(new Event('input'));flushCaptionEdit();
                            const restored=new XMLHttpRequest();
                            restored.open('GET',location.href,false);restored.send();
                            const page=new DOMParser().parseFromString(restored.responseText,'text/html');
                            const savedTrack=JSON.parse(page.querySelector('#draft').dataset.state).captions;
                            savedTrack.mode==='both' && savedTrack.rows[0].ja==='字幕' &&
                                savedTrack.rows[0].en==='Captions'
                        """)
                        if not captions_saved:
                            raise RuntimeError("日英字幕の編集と復元を確認できませんでした。")
                        ime_ok = window.evaluate_js("""
                            const field=el('ja'),beforeRevision=revision,previousLive=liveCues[0].text;
                            field.dispatchEvent(new CompositionEvent('compositionstart',{bubbles:true}));
                            for(const text of ['に','日本','日本語の入力']){
                             field.value=text;field.dispatchEvent(new InputEvent('input',{isComposing:true,bubbles:true}));
                            }
                            const uninterrupted=revision===beforeRevision&&pendingCaptionEdit&&
                                track.rows[0].ja==='日本語の入力'&&liveCues[0].text===previousLive;
                            field.dispatchEvent(new CompositionEvent('compositionend',{bubbles:true}));
                            field.dispatchEvent(new FocusEvent('focusout',{bubbles:true}));
                            const saved=revision===beforeRevision+1&&!pendingCaptionEdit&&liveCues[0].text.includes('日本語');
                            field.value='字幕';field.dispatchEvent(new InputEvent('input'));flushCaptionEdit();
                            uninterrupted&&saved
                        """)
                        if not ime_ok:
                            raise RuntimeError("IME変換中の保存抑制と確定後の字幕反映・保存を確認できませんでした。")
                        navigation_ok = window.evaluate_js("""
                            v.pause();cueIndex=0;
                            track.rows.push({start:2,end:3,ja:'次の字幕',en:'Next',id:'navigate-next'},
                                            {start:3,end:4,ja:'解説',en:'',commentary_only:true,id:'navigate-note'});
                            refreshCueList();
                            const first=el('previousCue').disabled&&!el('nextCue').disabled&&el('cueLegend').textContent==='選択中の字幕（1 / 3）';
                            el('nextCue').click();
                            const next=cueIndex===1&&Math.abs(v.currentTime-2)<.05&&el('nextCue').disabled&&!el('previousCue').disabled&&el('cueLegend').textContent==='選択中の字幕（2 / 3）';
                            el('previousCue').click();
                            const previous=cueIndex===0&&Math.abs(v.currentTime-track.rows[0].start)<.05&&v.paused;
                            track.rows.splice(1);refreshCueList();
                            first&&next&&previous&&el('previousCue').disabled&&el('nextCue').disabled&&el('cueLegend').textContent==='選択中の字幕（1 / 1）'
                        """)
                        if not navigation_ok:
                            raise RuntimeError("前の字幕・次の字幕への移動と端でのボタン無効化を確認できませんでした。")
                        playback_selection_ok = window.evaluate_js("""
                            v.pause();const originalRows=[...track.rows];
                            track.rows.splice(0,track.rows.length,{start:0,end:1,ja:'先頭',en:''},
                                {start:1,end:2,ja:'次',en:''},{start:2,end:3,ja:'解説',en:'',commentary_only:true});
                            cueIndex=0;refreshCueList();rebuildLiveCues();el('row0').focus();
                            const defaultOption=track.playbackPreviewOnly&&el('playbackPreviewOnly').checked;
                            v.currentTime=1.2;followPlayback(true);
                            const separate=cueIndex===0&&el('row0').getAttribute('aria-pressed')==='true'&&
                                el('row1').getAttribute('aria-pressed')==='false'&&el('row1').getAttribute('aria-current')==='time';
                            el('row0').dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowDown',bubbles:true,cancelable:true}));
                            const down=cueIndex===1&&Math.abs(v.currentTime-1.2)<.05;
                            el('row1').dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowUp',bubbles:true,cancelable:true}));
                            const up=cueIndex===0;
                            el('ja').focus();el('ja').dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowDown',bubbles:true}));
                            v.currentTime=.2;followPlayback();
                            const typing=cueIndex===0&&el('row0').getAttribute('aria-current')==='time';
                            v.currentTime=3.5;followPlayback(true);
                            const gap=!el('cueList').querySelector('[aria-current]');
                            el('playbackPreviewOnly').checked=false;el('playbackPreviewOnly').dispatchEvent(new Event('change'));
                            v.currentTime=1.2;followPlayback(true);
                            const legacy=cueIndex===1;
                            const request=new XMLHttpRequest();request.open('GET',location.href,false);request.send();
                            const stored=JSON.parse(new DOMParser().parseFromString(request.responseText,'text/html').querySelector('#draft').dataset.state);
                            const saved=stored.captions.playbackPreviewOnly===false;
                            track.playbackPreviewOnly=true;el('playbackPreviewOnly').checked=true;
                            track.rows.splice(0,track.rows.length,...originalRows);cueIndex=0;followedCue=-1;
                            refreshCueList();rebuildLiveCues();saveDraft();
                            defaultOption&&separate&&down&&up&&typing&&gap&&legacy&&saved
                        """)
                        if not playback_selection_ok:
                            raise RuntimeError("再生中TLの仮選択・上下キー操作・追従設定の保存を確認できませんでした。")
                        hidden_ok = window.evaluate_js("""
                            const originalText=track.rows[0].ja;
                            const hide=el('cueList').querySelector('.cue-hide input');
                            hide.checked=true;hide.dispatchEvent(new Event('change'));
                            const snapshot=new XMLHttpRequest();snapshot.open('GET',location.href,false);snapshot.send();
                            const persisted=JSON.parse(new DOMParser().parseFromString(snapshot.responseText,'text/html').querySelector('#draft').dataset.state);
                            const retained=track.rows.length===1&&track.rows[0].ja===originalText&&persisted.captions.rows[0].hidden===true;
                            const suppressed=!liveCues[0]&&el('row0').textContent.includes('非表示');
                            track.rows.push({start:4,end:5,ja:'表示対象',en:'',speaker:'話者'});
                            el('hideHiddenTL').checked=true;el('hideHiddenTL').dispatchEvent(new Event('change'));
                            const filtered=!el('row0')&&!!el('row1')&&track.rows[0].hidden&&cueIndex===1;
                            el('checkAll').checked=true;el('checkAll').dispatchEvent(new Event('change'));
                            const bulk=checkedRows.size===1&&checkedRows.has(track.rows[1]);
                            el('unassignedOnly').checked=true;el('unassignedOnly').dispatchEvent(new Event('change'));
                            const combined=!el('cueList').querySelector('.cue-row')&&cueIndex===-1;
                            const savedRequest=new XMLHttpRequest();savedRequest.open('GET',location.href,false);savedRequest.send();
                            const savedFilter=JSON.parse(new DOMParser().parseFromString(savedRequest.responseText,'text/html').querySelector('#draft').dataset.state).captions.hideHiddenTL===true;
                            el('unassignedOnly').checked=false;track.rows.splice(1);checkedRows.clear();
                            el('hideHiddenTL').checked=false;el('hideHiddenTL').dispatchEvent(new Event('change'));
                            const restore=el('cueList').querySelector('.cue-hide input');
                            restore.checked=false;restore.dispatchEvent(new Event('change'));
                            retained&&suppressed&&filtered&&bulk&&combined&&savedFilter&&!!liveCues[0]&&!track.rows[0].hidden
                        """)
                        if not hidden_ok:
                            raise RuntimeError("TLを保持したままの非表示・保存・再表示を確認できませんでした。")
                        review_ok = window.evaluate_js("""
                            const reviewRow=track.rows[0];
                            codexReviews={key:'smoke-review',items:[{id:reviewRow.id,start:reviewRow.start,end:reviewRow.end,before:reviewRow.ja,reason:'音声確認'}]};
                            refreshCodexChecks();el('codexChecks').open=true;
                            el('codexCheckList').querySelector('button').click();
                            const jumped=cueIndex===0&&Math.abs(v.currentTime-reviewRow.start)<.1;
                            el('codexCheckList').querySelectorAll('button')[1].click();
                            const check=new XMLHttpRequest();check.open('GET',location.href,false);check.send();
                            const restored=JSON.parse(new DOMParser().parseFromString(check.responseText,'text/html').querySelector('#draft').dataset.state);
                            const saved=!!restored.codexReviewed['smoke-review:'+reviewRow.id];
                            codexReviewed=restored.codexReviewed;refreshCodexChecks();
                            const confirmed=el('codexCheckSummary').textContent.includes('未確認 0');
                            el('ja').value=reviewRow.ja+'変更';el('ja').dispatchEvent(new Event('input'));flushCaptionEdit();
                            const invalidated=!codexReviewed['smoke-review:'+reviewRow.id];
                            el('ja').value='字幕';el('ja').dispatchEvent(new Event('input'));flushCaptionEdit();
                            codexReviews={key:'',items:[]};refreshCodexChecks();el('codexChecks').open=false;
                            jumped&&saved&&confirmed&&invalidated
                        """)
                        if not review_ok:
                            raise RuntimeError("Codex要確認の移動・確認済み保存・再編集後の未確認復帰を確認できませんでした。")
                        def active_text():
                            return window.evaluate_js("Array.from(v.textTracks[0].activeCues || [], c=>c.text).join('')")

                        def wait_caption(expected):
                            deadline = time.monotonic() + 3
                            while time.monotonic() < deadline:
                                if active_text() == expected:
                                    return
                                time.sleep(.05)
                            raise RuntimeError("再生位置の字幕表示を確認できませんでした。")

                        wait_caption("Captions\n字幕")
                        window.evaluate_js("el('language').value='en';el('language').dispatchEvent(new Event('change'))")
                        wait_caption("Captions")
                        window.evaluate_js("v.currentTime=0")
                        wait_caption("")
                        layout_ok = window.evaluate_js("""
                            v.currentTime=track.rows[0].start;el('markStart').click();
                            v.currentTime=track.rows[0].end;el('markEnd').click();
                            el('topicName').value='テスト区間';el('updateRange').click();
                            const titleInput=el('ranges').querySelector('.range-title');
                            titleInput.value='編集した区間';titleInput.dispatchEvent(new Event('input'));
                            const restoredTitles=new XMLHttpRequest();restoredTitles.open('GET',location.href,false);restoredTitles.send();
                            const savedTitles=JSON.parse(new DOMParser().parseFromString(restoredTitles.responseText,'text/html').querySelector('#draft').dataset.state);
                            const titleSaved=savedTitles.topicTitles[selected]==='編集した区間'&&el('topicName').value==='編集した区間';
                            const positionBeforeSwitch=v.currentTime;
                            el('previewView').click();
                            const previewOk=!el('cueList').getClientRects().length &&
                                el('previewCut').getClientRects().length>0;
                            el('editView').click();
                            previewOk && el('cueList').getClientRects().length>0 &&
                                titleSaved && el('ranges').querySelector('.range-title').value==='編集した区間' &&
                                v.currentTime===positionBeforeSwitch && track.rows[0].ja==='字幕'
                        """)
                        if not layout_ok:
                            raise RuntimeError("編集・プレビューの切り替えを確認できませんでした。")
                        section_ok = window.evaluate_js("""
                            v.pause();track.position='top';el('placement').value='top';rebuildLiveCues();
                            v.currentTime=ranges[0][0]+Math.min(1,(ranges[0][1]-ranges[0][0])/2);showSpeaker();
                            const visible=!el('sectionHeading').hidden&&el('sectionHeading').textContent==='編集した区間';
                            const rect=el('sectionHeading').getBoundingClientRect();
                            const upper=document.querySelector('.caption-panel[data-edge="top"]').getBoundingClientRect();
                            const separated=upper.top>=rect.bottom;
                            v.currentTime=ranges[0][1];showSpeaker();
                            const outside=el('sectionHeading').hidden;
                            const keepRange=[...ranges[0]];ranges[0]=[0,6];
                            v.currentTime=2.9;showSpeaker();const beforeThree=!el('sectionHeading').hidden;
                            v.currentTime=3.1;showSpeaker();const afterThree=el('sectionHeading').hidden;
                            ranges[0]=keepRange;
                            track.position='bottom';el('placement').value='bottom';rebuildLiveCues();
                            window.sectionDiagnostic=[visible,outside,separated,beforeThree,afterThree,rect.bottom,upper.top,v.currentTime,selected,ranges];
                            visible&&outside&&separated&&beforeThree&&afterThree
                        """)
                        if not section_ok:
                            raise RuntimeError("区間タイトル確認: "+str(window.evaluate_js("window.sectionDiagnostic")))
                        editing_ok = window.evaluate_js("""
                            v.currentTime=0;el('row0').click();
                            const sought=v.currentTime===track.rows[0].start;
                            el('row0').dispatchEvent(new MouseEvent('dblclick',{bubbles:true}));
                            const inline=el('cueList').contains(el('inline-ja'))&&document.activeElement===el('inline-ja')&&
                                el('fieldHome').contains(el('ja')) && el('captionSize').value==='44';
                            const space=()=>new KeyboardEvent('keydown',{code:'Space',bubbles:true,cancelable:true});
                            const allowed=el('ja').dispatchEvent(space());
                            const handled=!el('row0').dispatchEvent(space());
                            el('speaker').value='テスト';el('speaker').dispatchEvent(new Event('change'));
                            sought&&inline&&allowed&&handled&&track.icons['テスト']?.length>0
                        """)
                        if not editing_ok:
                            raise RuntimeError("字幕行の再シーク・行内編集・再生操作を確認できませんでした。")
                        shortcuts_ok = window.evaluate_js("""
                            const keep=track.rows[0],originalSpeaker=keep.speaker;
                            track.rows.push({start:4,end:5,ja:'別のTL',en:'',speaker:'話者2'});
                            refreshCueList();selectCue(0);el('row0').focus();
                            el('styleTab').click();
                            const settings=el('displayOptions').clientHeight>0&&!el('introSettings').clientHeight;
                            el('topicTab').click();
                            el('tlSearch').value='別のtl';refreshCueList();
                            const filtered=!el('row0')&&cueIndex===1&&!!el('row1');
                            el('tlSearch').value='';refreshCueList();selectCue(0);
                            const target=track.speakerOrder.indexOf('話者2')+1;
                            el('speakerStrip').children[target-1].click();
                            const chip=keep.speaker==='話者2'&&cueIndex===1&&undoSpeakerAssignment()&&cueIndex===0;
                            window.studioLayout={list:46,top:40,video:41};
                            el('row0').dispatchEvent(new KeyboardEvent('keydown',{key:String(target),bubbles:true,cancelable:true}));
                            const assigned=keep.speaker==='話者2'&&track.rows[1].speaker==='話者2';
                            const stable=track.speakerOrder.includes(originalSpeaker);
                            el('ja').focus();
                            el('ja').dispatchEvent(new KeyboardEvent('keydown',{key:'1',bubbles:true,cancelable:true}));
                            const typingIgnored=keep.speaker==='話者2';
                            el('row0').focus();
                            el('row0').dispatchEvent(new KeyboardEvent('keydown',{key:'1',isComposing:true,bubbles:true,cancelable:true}));
                            const imeIgnored=keep.speaker==='話者2';
                            const request=new XMLHttpRequest();request.open('GET',location.href,false);request.send();
                            const stored=JSON.parse(new DOMParser().parseFromString(request.responseText,'text/html').querySelector('#draft').dataset.state);
                            const persisted=stored.captions.speakerOrder[target-1]==='話者2'&&stored.captions.rows[0].speaker==='話者2';
                            keep.speaker=originalSpeaker;track.rows.splice(1);refreshCueList();rebuildLiveCues();saveDraft();
                            el('resetPanels').click();
                            settings&&filtered&&chip&&stored.studioLayout.list===46&&
                                assigned&&stable&&typingIgnored&&imeIgnored&&persisted
                        """)
                        if not shortcuts_ok:
                            raise RuntimeError("数字キーの話者適用・入力中の無効化・対応番号の保存を確認できませんでした。")
                        next_speaker_ok = window.evaluate_js("""
                            const previous=[...track.rows];
                            track.rows.splice(0,track.rows.length,{start:0,end:1,ja:'先頭',en:''},
                                {start:1,end:2,ja:'非表示',en:'',hidden:true},
                                {start:2,end:3,ja:'現在',en:''},{start:3,end:4,ja:'非表示',en:'',hidden:true},
                                {start:4,end:5,ja:'次',en:''});
                            el('unassignedOnly').checked=true;cueIndex=2;refreshCueList();rebuildLiveCues();
                            v.pause();v.currentTime=2.2;el('row2').focus();
                            el('row2').dispatchEvent(new KeyboardEvent('keydown',{key:'1',bubbles:true,cancelable:true}));
                            const next=cueIndex===4&&document.activeElement===el('row4')&&
                                !el('row2')&&el('row4').getAttribute('aria-pressed')==='true'&&Math.abs(v.currentTime-2.2)<.05;
                            el('row4').dispatchEvent(new KeyboardEvent('keydown',{key:'1',bubbles:true,cancelable:true}));
                            const noWrap=cueIndex===-1&&!el('cueList').querySelector('[aria-pressed=true]')&&!!el('row0');
                            el('unassignedOnly').checked=false;track.rows.splice(0,track.rows.length,...previous);
                            cueIndex=0;refreshCueList();rebuildLiveCues();saveDraft();
                            next&&noWrap
                        """)
                        if not next_speaker_ok:
                            raise RuntimeError("話者適用後の次TL選択・非表示のスキップ・先頭への移動防止を確認できませんでした。")
                        speaker_undo_ok = window.evaluate_js("""
                            const originalRows=[...track.rows];speakerUndoHistory.length=0;
                            track.rows.splice(0,track.rows.length,{start:0,end:1,ja:'変更しない本文',en:''},
                                {start:1,end:2,ja:'次',en:''},{start:2,end:3,ja:'次々',en:'',speaker:'前の話者'});
                            cueIndex=0;el('unassignedOnly').checked=true;refreshCueList();rebuildLiveCues();
                            el('row0').focus();v.pause();v.currentTime=.2;
                            el('row0').dispatchEvent(new KeyboardEvent('keydown',{key:'1',bubbles:true,cancelable:true}));
                            const advanced=cueIndex===1&&!el('row0');
                            el('row1').dispatchEvent(new KeyboardEvent('keydown',{key:'z',ctrlKey:true,bubbles:true,cancelable:true}));
                            const restored=cueIndex===0&&!Object.hasOwn(track.rows[0],'speaker')&&!!el('row0')&&Math.abs(v.currentTime-.2)<.05;
                            el('unassignedOnly').checked=false;
                            assignSpeaker([track.rows[0],track.rows[2]],'一括テスト');
                            track.rows[0].ja='別途編集した本文';el('ja').focus();
                            const before=speakerUndoHistory.length;
                            el('ja').dispatchEvent(new KeyboardEvent('keydown',{key:'z',ctrlKey:true,bubbles:true,cancelable:true}));
                            const inputKept=speakerUndoHistory.length===before;
                            el('cueList').focus();
                            el('cueList').dispatchEvent(new KeyboardEvent('keydown',{key:'z',ctrlKey:true,bubbles:true,cancelable:true}));
                            const batch=!Object.hasOwn(track.rows[0],'speaker')&&track.rows[2].speaker==='前の話者'&&track.rows[0].ja==='別途編集した本文';
                            const request=new XMLHttpRequest();request.open('GET',location.href,false);request.send();
                            const stored=JSON.parse(new DOMParser().parseFromString(request.responseText,'text/html').querySelector('#draft').dataset.state);
                            const saved=!stored.captions.rows[0].speaker&&stored.captions.rows[2].speaker==='前の話者';
                            track.rows.splice(0,track.rows.length,...originalRows);cueIndex=0;speakerUndoHistory.length=0;
                            refreshCueList();rebuildLiveCues();saveDraft();
                            advanced&&restored&&inputKept&&batch&&saved
                        """)
                        if not speaker_undo_ok:
                            raise RuntimeError("Ctrl+Zによる話者変更の取り消し・入力保護・保存を確認できませんでした。")
                        dock_ok = window.evaluate_js("""
                            const panes=[el('cueList'),el('fieldHome')];
                            const positions=panes.map(p=>p.getBoundingClientRect());
                            scrollTo(0,document.body.scrollHeight);
                            positions.every((r,i)=>r.height>0 && r.top>=0 && r.bottom<=innerHeight+2 &&
                                Math.abs(r.top-panes[i].getBoundingClientRect().top)<2) &&
                                Object.keys(catalog).length>=34 && Boolean(catalog['宝鐘マリン'])
                        """)
                        if not dock_ok:
                            raise RuntimeError("字幕欄の下部固定またはメンバー登録を確認できませんでした。")
                        geometry_ok = window.evaluate_js("""
                            el('introTab').click();
                            document.querySelector('h1').textContent='長い動画タイトル'.repeat(40);
                            const rect=id=>el(id).getBoundingClientRect();
                            ['75%','100%','150%','200%'].every(value=>{
                              zoom.value=value;applyZoom();
                              const video=rect('video'),tools=document.querySelector('.video-tools').getBoundingClientRect();
                              const dock=rect('captions'),field=rect('cueStart');
                              const fits=Math.abs(video.width-video.height*v.videoWidth/v.videoHeight)<2;
                              const controls=document.querySelector('.video-tools');
                              const compact=value!=='100%' || (el('introSettings').clientWidth<=controls.clientWidth &&
                                el('introDescription').clientHeight>=40 &&
                                document.getElementById('toggle').offsetHeight<32);
                              const play=rect('followTL');
                              return play.top>=video.bottom-1 && Math.abs(play.right-video.right)<2 &&
                                play.bottom<=dock.top && fits && compact && video.height>0 && dock.height>video.height && video.bottom<=dock.top && tools.bottom<=dock.top &&
                                dock.bottom<=innerHeight+2 && field.width>0 &&
                                field.right<=rect('fieldHome').right+1;
                            })
                        """)
                        if not geometry_ok:
                            diagnostic = window.evaluate_js("[...Array.from(document.querySelectorAll('.video-stage,#monitor,.transport,.video-tools'),n=>[n.clientWidth,n.clientHeight,n.offsetLeft,n.offsetTop]),zoom.value, v.clientWidth, v.clientHeight, v.videoWidth, v.videoHeight, el('toggle').offsetHeight, document.querySelector('.video-tools').clientHeight,document.querySelector('.video-tools').scrollHeight]")
                            raise RuntimeError(f"{diagnostic} 表示倍率変更後の映像・操作欄・字幕欄の配置を確認できませんでした。")
                        menu_ok = window.evaluate_js("""
                            const keep=track.rows[0];
                            el('cueList').dispatchEvent(new MouseEvent('contextmenu',{bubbles:true}));
                            el('newCommentary').click();
                            el('en').value='Long commentary without spaces: '+ 'abcdefgh'.repeat(20);el('en').dispatchEvent(new Event('input'));flushCaptionEdit();
                            el('unassignedOnly').click();
                            const filtered=!el('row0') && Boolean(el('row1'));
                            el('checkAll').checked=true;el('checkAll').dispatchEvent(new Event('change'));
                            const targeted=checkedRows.size===1 && checkedRows.has(track.rows[1]);
                            el('unassignedOnly').click();
                            const wrapped=filtered && targeted && track.rows[1].commentary_only && liveCues[1].text.includes(String.fromCharCode(10));
                            el('checkAll').checked=true;el('checkAll').dispatchEvent(new Event('change'));el('bulkName').value='宝鐘マリン';el('applySpeaker').click();
                            const assigned=checkedRows.size===0 && !el('checkAll').checked && track.rows.every(r=>r.speaker==='宝鐘マリン') &&
                                Array.from(el('usedSpeaker').options).some(o=>o.value==='宝鐘マリン') && liveCues.every(c=>c.position===14);
                            selectCue(0);
                            el('row1').dispatchEvent(new MouseEvent('contextmenu',{bubbles:true}));
                            const visible=el('cueMenu').matches(':popover-open');
                            el('removeCue').click();
                            visible && wrapped && assigned && track.rows.length===1 && track.rows[0]===keep &&
                                cueIndex===0 && !el('cueMenu').matches(':popover-open')
                        """)
                        if not menu_ok:
                            raise RuntimeError("右クリックした字幕の削除を確認できませんでした。")
                        context_speaker_ok = window.evaluate_js("""
                            const row=track.rows[0],original=row.speaker;
                            track.rows.push({start:4,end:5,ja:'別のTL',en:'',speaker:'別の話者'});
                            refreshCueList();selectCue(1);checkedRows.add(row);checkedRows.add(track.rows[1]);
                            el('row0').dispatchEvent(new MouseEvent('contextmenu',{bubbles:true}));
                            el('cueSpeakerMenu').querySelector('summary').click();
                            const opened=el('cueSpeakerMenu').open;
                            const target=currentSpeakerOrder()[0];
                            el('cueSpeakerChoices').querySelector('button').click();
                            const single=cueIndex===0&&row.speaker===target&&track.rows[1].speaker==='別の話者';
                            const request=new XMLHttpRequest();request.open('GET',location.href,false);request.send();
                            const stored=JSON.parse(new DOMParser().parseFromString(request.responseText,'text/html').querySelector('#draft').dataset.state);
                            const saved=stored.captions.rows[0].speaker===target;
                            el('cueList').dispatchEvent(new MouseEvent('contextmenu',{bubbles:true}));
                            const emptyDisabled=el('cueSpeakerMenu').querySelector('summary').getAttribute('aria-disabled')==='true';
                            cueMenu.hidePopover();row.speaker=original;track.rows.splice(1);checkedRows.clear();
                            refreshCueList();rebuildLiveCues();saveDraft();
                            opened&&single&&saved&&emptyDisabled
                        """)
                        if not context_speaker_ok:
                            raise RuntimeError("右クリックしたTLだけへの話者適用と保存を確認できませんでした。")
                        timing_ok = window.evaluate_js("""
                            v.pause();track.rows[0].start=0.2;track.rows[0].end=2.875;updateFields();
                            v.currentTime=1.26;el('setCueEndNow').click();
                            const endNow=track.rows[0].end===1.3;
                            v.currentTime=0.26;el('setCueStartNow').click();
                            const startNow=track.rows[0].start===0.3;
                            v.currentTime=1.5;el('setCueStartNow').click();
                            const invalidKept=track.rows[0].start===0.3&&track.rows[0].end===1.3;
                            track.rows[0].end=2.875;updateFields();
                            el('cueStart').value='0.16';el('cueStart').dispatchEvent(new Event('change'));
                            const rounded=track.rows[0].start===0.2 && track.rows[0].end===2.875 &&
                                el('cueEnd').value==='2.9' && el('cueStart').step==='0.1';
                            el('playCueStart').click();
                            endNow && startNow && invalidKept && rounded && Math.abs(v.currentTime-0.2)<0.05
                        """)
                        if not timing_ok:
                            raise RuntimeError("字幕時刻の0.1秒調整と開始位置を確認できませんでした。")
                        def wait_state(condition):
                            until = time.monotonic() + 8
                            while not window.evaluate_js(condition):
                                if time.monotonic() >= until:
                                    raise RuntimeError(f"試聴状態を確認できませんでした: {condition}: " + str(window.evaluate_js("[status.textContent,sequenceIndex,Boolean(sequence),v.paused,v.currentTime,introMusic.paused,sequenceGeneration]")))
                                time.sleep(.05)

                        wait_state("v.currentTime>0.3 && !v.seeking")
                        if not window.evaluate_js("el('playCueEnd').click(); Math.abs(v.currentTime-0.875)<0.05"):
                            raise RuntimeError("終了2秒前の再生位置を確認できませんでした。")
                        wait_state("v.currentTime>1 && !v.seeking")
                        short_ok = window.evaluate_js("""
                            el('cueEnd').value='0.7';el('cueEnd').dispatchEvent(new Event('change'));
                            el('playCueEnd').click();Math.abs(v.currentTime-0.2)<0.05
                        """)
                        if not short_ok:
                            raise RuntimeError("短い字幕の再生位置を確認できませんでした。")
                        deadline = time.monotonic() + 4
                        while not window.evaluate_js("v.paused && Math.abs(v.currentTime-0.7)<0.05"):
                            if time.monotonic() >= deadline:
                                state = window.evaluate_js("[v.paused,v.currentTime,stopAt,v.readyState,status.textContent]")
                                raise RuntimeError(f"字幕終了で試聴が停止しませんでした: {state}")
                            time.sleep(.05)
                        window.evaluate_js("""
                            window.firstPreviewVideo=v;
                            track.rows.push({...track.rows[0],id:'intro-next',start:0.7,end:1.2,ja:'次のTL',en:'Next TL'});
                            track.rows.push({...track.rows[0],id:'unselected',ja:'重ねて表示しない'});
                            rebuildLiveCues();
                            track.intro={title:'タイトル確認',description:'タイトルの解説',ids:[track.rows[0].id,'intro-next']};
                            ranges.splice(0,ranges.length,[1,1.5]);
                            el('previewView').click();el('toggle').click();
                        """)
                        wait_state("sequenceIndex===0 && !v.paused && !introMusic.paused && el('sectionHeading').hidden")
                        window.evaluate_js("el('instantPreview').click();el('instantPreview').click()")
                        wait_state("sequenceIndex===0 && !v.paused && !introMusic.paused && el('sectionHeading').hidden")
                        wait_state("sequenceIndex===1 && !sequenceSeeking && visibleCues().length===1 && visibleCues()[0]._parts.some(p=>p.text==='Next TL')")
                        wait_state("sequenceIndex===2 && !titleOverlay.hidden && v.muted && visibleCues().length===0 && titleDescription.textContent==='タイトルの解説'")
                        if not window.evaluate_js("v!==window.firstPreviewVideo && !el('instantPreview').disabled"):
                            raise RuntimeError("先読みプレーヤーへの切り替えを確認できませんでした。")
                        window.evaluate_js("el('instantPreview').click()")
                        wait_state("sequenceIndex===0 && !v.paused && !v.muted")
                        wait_state("sequenceIndex===3 && titleOverlay.hidden && introMusic.paused && !v.muted")
                        wait_state("sequence===null && v.paused && !el('stopInstant') && !el('instantPreview').disabled")
                        window.evaluate_js("el('editView').click()")
                        window.evaluate_js("""
                            window.originalFetch=window.fetch;
                            window.fetch=async(url,options)=>{
                              if(url!=='english')return window.originalFetch(url,options);
                              window.translationRows=JSON.parse(options.body).rows;
                              return {ok:true,json:async()=>({english:window.translationRows.map((r,i)=>'English '+i)})};
                            };
                            track.rows[0].en='';checkedRows.clear();checkedRows.add(track.rows[0]);
                            el('translateIntro').click();
                        """)
                        wait_state("!el('translateIntro').disabled && track.intro.title_en==='English 0' && track.intro.description_en==='English 1' && track.rows[0].en==='English 2'")
                        if not window.evaluate_js("""
                            window.fetch=window.originalFetch;
                            const fields=['introTitle','introDescription','introTL'].map(id=>el(id).getBoundingClientRect());
                            track.intro.title==='タイトル確認' && track.intro.description==='タイトルの解説' &&
                            fields[0].bottom<fields[1].top && fields[1].bottom<fields[2].top &&
                            introText('title')==='English 0' && el('introEnglish').open
                        """):
                            raise RuntimeError("イントロ設定の配置・一括英語化を確認できませんでした。")
                        window.evaluate_js("el('editView').click()")
                        centered_ok = window.evaluate_js("""
                            track.rows=track.rows.slice(0,1);track.rows[0].en='A longer line'+String.fromCharCode(10)+'Short';
                            track.mode='both';v.currentTime=track.rows[0].start;
                            el('showIcons').checked=false;el('showIcons').dispatchEvent(new Event('change'));showSpeaker();
                            const panel=Array.from(document.querySelectorAll('.caption-panel')).find(p=>!p.hidden);
                            const copy=panel.firstElementChild,a=panel.getBoundingClientRect(),b=copy.getBoundingClientRect();
                            const centered=Math.abs((a.left+a.right-b.left-b.right)/2)<2 && Math.abs((a.top+a.bottom-b.top-b.bottom)/2)<2;
                            const hidden=Array.from(document.querySelectorAll('.speaker-icon,.speaker-label')).every(n=>n.hidden);
                            const left=copy.style.textAlign==='left';
                            const originalSize=Math.abs(parseFloat(getComputedStyle(copy).fontSize)-track.size*v.clientHeight/720)<.1 && getComputedStyle(panel).transform==='none';
                            el('showIcons').checked=true;el('showIcons').dispatchEvent(new Event('change'));showSpeaker();
                            centered && hidden && left && originalSize && Array.from(document.querySelectorAll('.speaker-icon')).some(n=>!n.hidden) && introMusic.volume<=0.2 && Math.abs(a.width/v.getBoundingClientRect().width-.704)<.01
                        """)
                        if centered_ok and not window.evaluate_js("""
                            (()=>{
                             const canvas=el('timelineAudio'),toggle=el('timelineToggle');
                             const folded=toggle.getAttribute('aria-expanded')==='false';
                             if(folded)toggle.click();
                             const scale=()=>el('timelineScale').textContent;
                             const key=(node,key)=>node.dispatchEvent(new KeyboardEvent('keydown',
                               {ctrlKey:true,key,bubbles:true,cancelable:true}));
                             const wheel=(deltaY,ctrlKey,deltaX=0,target=canvas)=>target.dispatchEvent(new WheelEvent('wheel',
                               {ctrlKey,deltaY,deltaX,bubbles:true,cancelable:true,clientX:canvas.getBoundingClientRect().left+10}));
                             if(v.duration<=10){if(folded)toggle.click();return true}
                             const originalSpan=Number(Math.min(20,v.duration).toFixed(1))+'秒';
                             const savedTime=v.currentTime;
                             v.currentTime=2;
                             const near=t=>Math.abs(v.currentTime-t)<.01;
                             const dx=canvas.getBoundingClientRect().width/10;
                             const ok=key(el('ja'),'ArrowRight') && !key(canvas,'ArrowRight') && scale()==='10秒'
                               && !wheel(-30,true) && scale()==='5秒' && near(2)
                               && !wheel(2,false,dx) && near(2.5) && !wheel(0,false,-dx) && near(2)
                               && !wheel(100,false) && near(2.25) && !wheel(-100,false) && near(2)
                               && wheel(100,false,0,el('timelineLanes')) && near(2)
                               && !wheel(-2000,false) && near(0) && scale()==='5秒'
                               && !wheel(30,true) && scale()==='10秒' && !key(canvas,'ArrowLeft') && scale()===originalSpan;
                             v.currentTime=savedTime;
                             if(folded)toggle.click();
                             return ok;
                            })()
                        """):
                            raise RuntimeError("波形の時間移動・ズーム操作を確認できませんでした。")
                        if centered_ok and not window.evaluate_js("""
                            (()=>{
                             const p=document.querySelector('.caption-panel:not([hidden])'),row=p._row;
                             const icon=document.querySelector('.speaker-icon:not([hidden])');
                             const offset=()=>icon.getBoundingClientRect().left-p.getBoundingClientRect().left;
                             const before=offset(),original=p.getBoundingClientRect();
                             // Synthetic pointer events have no OS pointer to capture.
                             p.setPointerCapture=()=>{};
                             const fire=(type,x,y)=>p.dispatchEvent(new PointerEvent(type,
                              {pointerId:42,isPrimary:true,clientX:x,clientY:y}));
                             fire('pointerdown',100,100);fire('pointermove',-2000,-2000);fire('pointerup',-2000,-2000);
                             delete p.setPointerCapture;
                             const moved=row.anchor?.join()==='0,0' && Math.abs(offset()-before)<1 &&
                               p.getBoundingClientRect().left<original.left;
                             p.dispatchEvent(new MouseEvent('dblclick'));
                             return moved && !row.anchor && Math.abs(p.getBoundingClientRect().left-original.left)<1;
                            })()
                        """):
                            raise RuntimeError("字幕のドラッグ配置・解除を確認できませんでした。")
                        if not centered_ok:
                            geometry = window.evaluate_js("[zoom.value, v.clientWidth, v.clientHeight, el('timeline').offsetHeight]")
                            raise RuntimeError(f"字幕の中央配置・アイコン表示切替を確認できませんでした。{geometry}")
                        if not window.evaluate_js("""
                            sequence=[{start:0,end:2,opening:true}];sequenceIndex=0;
                            v.currentTime=1;updateIntroVolume();const initialVolume=introMusic.volume;
                            v.currentTime=1.75;updateIntroVolume();const faded=introMusic.volume;
                            sequence=null;
                            Math.abs(initialVolume-.2)<.001 && Math.abs(faded-.05)<.001
                        """):
                            raise RuntimeError("イントロBGMのフェードアウトを確認できませんでした。")
                        window.evaluate_js("""
                            window.introFitDone=false;window.introFitError='';
                            const probe={...track,mode:'both',intro:{title:'語'.repeat(48),title_en:'W'.repeat(96),description:'説'.repeat(20),description_en:'W'.repeat(40),ids:[]}};
                            fetch('intro-layout',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({captions:probe,width:720*v.videoWidth/v.videoHeight})})
                             .then(async response=>{const layout=await response.json();if(!response.ok)throw Error(layout.error);
                              titleOverlay.hidden=false;titleDescription.hidden=false;titleHeading.textContent=layout.title;titleDescription.textContent=layout.description;fitTitle(layout);
                              const card=titleContent.getBoundingClientRect();
                              window.introFitDone=[titleHeading,titleDescription].every(node=>{const box=node.getBoundingClientRect();return box.left>=card.left&&box.right<=card.right+1&&box.top>=card.top&&box.bottom<=card.bottom+1&&node.scrollWidth<=node.clientWidth+1});
                              if(!window.introFitDone)window.introFitError=JSON.stringify({card:card.toJSON(),nodes:[titleHeading,titleDescription].map(n=>({rect:n.getBoundingClientRect().toJSON(),scroll:n.scrollWidth,client:n.clientWidth,font:getComputedStyle(n).fontSize})),layout});
                             }).catch(error=>window.introFitError=error.message);
                        """)
                        wait_state("window.introFitDone || window.introFitError")
                        if not window.evaluate_js("window.introFitDone"):
                            raise RuntimeError("日英イントロの枠内配置を確認できませんでした。" + str(window.evaluate_js("window.introFitError")))
                        window.evaluate_js("titleOverlay.hidden=true")
                        window.evaluate_js("""
                            el('previewView').click();v.currentTime=.5;el('thumbnailReference').click();
                            el('referenceTime').value='.5';el('captureReference').click();
                        """)
                        wait_state("!el('captureReference').disabled && track.thumbnail_reference_times.length===1")
                        wait_state("el('referenceList').querySelector('img')?.naturalWidth>0")
                        if not window.evaluate_js("v.paused && el('referenceDialog').open && track.thumbnail_reference_times[0]===.5 && Boolean(el('referencePath').textContent)"):
                            raise RuntimeError("サムネ参考の保存を確認できませんでした。")
                        window.evaluate_js("el('closeReferences').click();el('thumbnailReference').click()")
                        if not window.evaluate_js("el('referenceList').querySelectorAll('img').length===1"):
                            raise RuntimeError("サムネ参考一覧の復元を確認できませんでした。")
                        window.evaluate_js("el('closeReferences').click()")
                        window.evaluate_js("""
                            el('editView').click();
                            track.rows=[{id:'marker',start:0,end:1,ja:'マーク',en:''}];
                            cueIndex=0;refreshCueList();
                            window.openSceneMenu=()=>el('row0').dispatchEvent(new MouseEvent('contextmenu',{bubbles:true}));
                            openSceneMenu();el('markHighlight').click();
                            openSceneMenu();el('markThumbnail').click();
                        """)
                        wait_state("track.rows[0].thumbnailAt===0 && !!el('row0').querySelector('.sceneThumb')")
                        if not window.evaluate_js("""
                            const req=new XMLHttpRequest();req.open('GET',location.href,false);req.send();
                            const stored=JSON.parse(new DOMParser().parseFromString(req.responseText,'text/html').querySelector('#draft').dataset.state);
                            const saved=stored.captions.rows[0];
                            refreshCueList();openSceneMenu();
                            const both=el('markHighlight').checked&&el('markThumbnail').checked&&
                              el('row0').querySelectorAll('.sceneMark').length===2&&referenceTimes().length===2;
                            cueMenu.hidePopover();
                            const camera=!!el('row0').querySelector('.sceneThumb svg');
                            track.rows.push({start:1,end:2,ja:'カメラ',en:'',thumbnailAt:.5},
                                            {start:2,end:3,ja:'注目',en:'',highlight:true});
                            const shown=()=>Array.from(el('cueList').querySelectorAll('.cue-row'),n=>n.dataset.index).join(',');
                            el('thumbnailOnly').click();const photos=shown()==='0,1';
                            el('highlightOnly').click();const overlap=shown()==='0'&&el('filterToggle').textContent==='絞り込み中';
                            el('thumbnailOnly').click();const stars=shown()==='0,2';
                            el('thumbnailOnly').click();openSceneMenu();el('markThumbnail').click();
                            const cleared=shown()===''&&cueIndex===-1;
                            track.rows.splice(1);el('thumbnailOnly').click();el('highlightOnly').click();
                            const kept=el('row0').querySelector('.sceneStar')&&!el('row0').querySelector('.sceneThumb');
                            openSceneMenu();el('markHighlight').click();
                            camera&&photos&&overlap&&stars&&cleared&&both&&kept&&saved.thumbnailAt===0&&saved.highlight&&!el('row0').querySelector('.sceneMark')&&
                              referenceTimes().length===1&&referenceTimes()[0]===.5
                        """):
                            raise RuntimeError("TLのシーンマークと参考時刻の保存・解除を確認できませんでした。")
                        sidebar_ok = window.evaluate_js("""
                            zoom.value='100%';applyZoom();el('previewView').click();
                            track.mode='en';track.position='bottom';track.speakerPositions={};
                            track.rows=[{id:'side-tl',start:0,end:1.5,ja:'会話',en:'Speech'},
                              {id:'side-comment',start:0,end:1.5,ja:'日本語の解説',en:'',commentary_only:true}];
                            cueIndex=0;rebuildLiveCues();refreshCueList();v.currentTime=.5;refreshPreviewSidebar();
                            const video=v.getBoundingClientRect(),side=previewSidebar.getBoundingClientRect();
                            const layout=side.left>=video.right && el('previewTLJa').value==='会話' && el('previewCommentaryJa').value==='日本語の解説';
                            const commentary=visibleCues().some(c=>c._parts.some(p=>p.text==='日本語の解説'));
                            el('previewCommentaryJa').focus();el('previewCommentaryJa').value='修正した解説';el('previewCommentaryJa').dispatchEvent(new Event('input'));flushCaptionEdit();
                            const edited=track.rows[1].ja==='修正した解説' && v.paused;
                            v.currentTime=2;refreshPreviewSidebar();
                            const stable=previewEditors[1].row===track.rows[1];
                            el('previewCommentaryJa').blur();refreshPreviewSidebar();
                            const empty=el('previewTLJa').disabled && el('previewCommentaryJa').disabled;
                            el('previewTLAdd').click();el('previewTLJa').value='追加TL';el('previewTLJa').dispatchEvent(new Event('input'));flushCaptionEdit();
                            el('previewCommentaryAdd').click();el('previewCommentaryJa').value='追加解説';el('previewCommentaryJa').dispatchEvent(new Event('input'));flushCaptionEdit();
                            layout && commentary && edited && stable && empty && track.rows.length===4 &&
                              track.rows[2].start===2 && track.rows[2].ja==='追加TL' && track.rows[3].commentary_only && track.rows[3].ja==='追加解説'
                        """)
                        if not sidebar_ok:
                            raise RuntimeError("プレビューのTL・解説編集、追加、追従を確認できませんでした。")
                        window.evaluate_js("""
                            window.renderSmokeFetch=window.fetch;
                            window.renderSmokeDone=false;
                            window.fetch=async(url,options)=>String(url).startsWith('job-status/smoke-progress')?
                              {ok:true,json:async()=>window.renderSmokeDone?{state:'done',progress:'完了'}:{state:'running',progress:'ローカル切り出し 37%'}}:
                              window.renderSmokeFetch(url,options);
                            monitorRender('smoke-progress');
                        """)
                        time.sleep(.7)
                        if not window.evaluate_js("!el('renderIndicator').hidden && el('renderProgress').value===37 && el('renderStatus').textContent.includes('37%')"):
                            raise RuntimeError("ClipDL Studioの書き出し進捗を確認できませんでした。")
                        window.evaluate_js("window.renderSmokeDone=true")
                        time.sleep(.7)
                        if not window.evaluate_js("el('renderProgress').value===100 && el('renderStatus').textContent.includes('完了') && renderId===null"):
                            raise RuntimeError("ClipDL Studioの書き出し完了を確認できませんでした。")
                        window.evaluate_js("window.fetch=window.renderSmokeFetch")
                        window.evaluate_js("""
                            resetSequence();window.outroSmokePlay=outroAudio.play;
                            outroAudio.play=async()=>{};playOutro();
                        """)
                        time.sleep(.3)
                        if not window.evaluate_js("outroActive && !outroImage.hidden && outroElapsed>0"):
                            raise RuntimeError("アウトロのプレビューを確認できませんでした。")
                        window.evaluate_js("el('toggle').click()")
                        if not window.evaluate_js("outroPaused && el('toggle').textContent==='再生'"):
                            raise RuntimeError("アウトロの一時停止を確認できませんでした。")
                        window.evaluate_js("resetSequence();outroAudio.play=window.outroSmokePlay")
                        window.evaluate_js("el('releaseOpen').click()")
                        time.sleep(.3)
                        if not window.evaluate_js("el('releaseDialog').open && el('releasePrepare').textContent==='素材を準備' && el('releaseUpload').textContent.includes('非公開')"):
                            raise RuntimeError("公開準備の画面を開けませんでした。")
                        window.evaluate_js("el('releaseDialog').close()")
                        events.put(("verified", "再生・シーク・範囲指定を確認"))
                        break
                    events.put(("ready", ""))
                    closing.wait()
                    break
            except Exception as error:  # noqa: BLE001 - communicate GUI initialization failures
                events.put(("error", str(error)))
            finally:
                window.destroy()

        webview.start(monitor, gui="edgechromium", private_mode=True)
    except Exception as error:  # noqa: BLE001 - report native runtime failures to Tk
        events.put(("error", f"アプリ内プレーヤーを起動できません: {error}"))


class EmbeddedPlayer:
    def __init__(self, url, smoke=False, *, studio=False, lite=False, english=False):
        context = mp.get_context("spawn")
        self.events = context.Queue()
        self.closing = context.Event()
        self.process = context.Process(target=player_worker, args=(url, self.events, self.closing, smoke, studio, lite, english))
        self.process.start()
        self.dead_polls = 0

    def poll(self):
        messages = []
        while True:
            try:
                messages.append(self.events.get_nowait())
            except queue.Empty:
                break
        if not self.process.is_alive():
            self.dead_polls += 1
        return messages

    @property
    def finished(self):
        return self.dead_polls >= 3

    def close(self):
        self.closing.set()
        self.process.join(timeout=3)
        if self.process.is_alive():
            self.process.terminate()
            self.process.join(timeout=2)
        self.events.close()
        if not self.process.is_alive():
            self.process.close()


def youtube_mini_worker(url, title, events, closing):
    try:
        import webview
        window = webview.create_window('YouTube — ' + title, url, width=860, height=640,
                                       min_size=(480, 320))
        window.events.closed += closing.set
        def bind_close_shortcut():
            try:
                from System import Action
                from System.Windows.Forms import Keys
                def on_key(_sender, event):
                    if event.Control and event.KeyCode == Keys.W:
                        event.Handled = True
                        event.SuppressKeyPress = True
                        closing.set()
                def attach():
                    window.native.KeyPreview = True
                    window.native.KeyDown += on_key
                    window.native.webview.KeyDown += on_key
                window.native.Invoke(Action(attach))
            except Exception as error:  # noqa: BLE001 - report native binding errors
                events.put(("error", f"Ctrl+Wの設定に失敗しました: {error}"))
        window.events.shown += bind_close_shortcut
        def monitor():
            closing.wait()
            window.destroy()
        webview.start(monitor, gui="edgechromium", private_mode=True)
    except Exception as error:  # noqa: BLE001 - report native runtime failures to Tk
        events.put(("error", f"YouTubeミニウィンドウを開けません: {error}"))


class YouTubeMiniPlayer(EmbeddedPlayer):
    def __init__(self, video_id, title):
        import re
        if not re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id):
            raise ValueError('YouTubeの動画IDが不正です。')
        context = mp.get_context("spawn")
        self.events = context.Queue()
        self.closing = context.Event()
        url = 'https://www.youtube.com/watch?v=' + video_id + '&autoplay=1'
        self.process = context.Process(target=youtube_mini_worker,
                                       args=(url, title, self.events, self.closing))
        self.process.start()
        self.dead_polls = 0


def smoke_player(path, *, lite=False, english=False):
    return all(_smoke_player(path, studio, lite, english) for studio in (False, True))


def _smoke_player(path, studio, lite=False, english=False):
    from clip_downloader.preview import PreviewServer
    temp = tempfile.TemporaryDirectory()
    server = PreviewServer(Path(temp.name) / "drafts.db", lite=lite, english=english)
    player = EmbeddedPlayer(server.add(Path(path), temp.name, {}, studio=studio),
                            smoke=True, studio=studio, lite=lite, english=english)
    verified = False
    rendered = []

    def render(request):
        from clip_downloader.local_clip import run_local_clip
        if request.directory != temp.name or request.after_export != "none":
            raise ValueError("テスト用の一時フォルダ以外には出力できません。")
        result = run_local_clip(request, lambda _: None)
        if Path(result["output"]).stat().st_size:
            rendered.append(request.intervals)

    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if lite and not studio:
                server.poll(render)
            for kind, message in player.poll():
                if kind == "error":
                    raise RuntimeError(message)
                if kind == "verified":
                    verified = True
            if player.finished:
                if lite and not studio and rendered != [((3, 3.5),), ((1, 1.5),), ((3, 3.5), (1, 1.5))]:
                    raise RuntimeError(f"出力した区間が一致しません。{rendered}")
                return verified
            time.sleep(0.1)
        return False
    finally:
        player.close()
        server.close()
        temp.cleanup()
