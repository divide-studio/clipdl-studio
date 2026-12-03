"""Dedicated native WebView2 window, isolated from Tk's UI event loop."""
import multiprocessing as mp
import queue
import tempfile
import threading
import time
from pathlib import Path


def player_worker(url, events, closing, smoke=False, studio=False):
    try:
        import webview
        title = "字幕編集" if studio else "範囲クリップ"
        window = webview.create_window(f"ClipDL Studio — {title}", url, width=1120, height=900,
                                       min_size=(760, 600))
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
                        window.evaluate_js("document.getElementById('video').play()")
                        time.sleep(0.5)
                        played = window.evaluate_js("document.getElementById('video').currentTime > 0.7")
                        if not played:
                            raise RuntimeError("動画の再生が進みませんでした。")
                        saved = window.evaluate_js("""
                            document.getElementById('addRange').click();
                            zoom.value='150%'; zoom.dispatchEvent(new Event('change'));
                            revision === 3 && ranges.length === 1 &&
                                parseFloat(getComputedStyle(document.documentElement).zoom) === 1.5
                        """)
                        if not saved:
                            raise RuntimeError("区間保存または表示倍率を確認できませんでした。")
                        if not studio:
                            if window.evaluate_js("Boolean(el('topicName') || el('captions'))"):
                                raise RuntimeError("範囲クリップに字幕編集が表示されています。")
                            events.put(("verified", "範囲クリップの再生・区間追加を確認"))
                            break
                        captions_saved = window.evaluate_js("""
                            v.pause();v.currentTime=1;
                            el('cueList').dispatchEvent(new MouseEvent('contextmenu',{bubbles:true}));
                            if(!el('removeCue').disabled)throw Error('空の一覧で削除が有効です');
                            el('newCue').click();
                            el('ja').value='字幕';el('ja').dispatchEvent(new Event('input'));
                            el('en').value='Captions';el('en').dispatchEvent(new Event('input'));
                            const restored=new XMLHttpRequest();
                            restored.open('GET',location.href,false);restored.send();
                            const page=new DOMParser().parseFromString(restored.responseText,'text/html');
                            const savedTrack=JSON.parse(page.querySelector('#draft').dataset.state).captions;
                            savedTrack.mode==='both' && savedTrack.rows[0].ja==='字幕' &&
                                savedTrack.rows[0].en==='Captions'
                        """)
                        if not captions_saved:
                            raise RuntimeError("日英字幕の編集と復元を確認できませんでした。")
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
                            const positionBeforeSwitch=v.currentTime;
                            el('previewView').click();
                            const previewOk=!el('cueList').getClientRects().length &&
                                el('previewCut').getClientRects().length>0;
                            el('editView').click();
                            previewOk && el('cueList').getClientRects().length>0 &&
                                el('ranges').textContent.includes('テスト区間') &&
                                v.currentTime===positionBeforeSwitch && track.rows[0].ja==='字幕'
                        """)
                        if not layout_ok:
                            raise RuntimeError("編集・プレビューの切り替えを確認できませんでした。")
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
                            el('en').value='Long commentary without spaces: '+ 'abcdefgh'.repeat(20);el('en').dispatchEvent(new Event('input'));
                            el('unassignedOnly').click();
                            const filtered=!el('row0') && Boolean(el('row1'));
                            el('checkAll').checked=true;el('checkAll').dispatchEvent(new Event('change'));
                            const targeted=checkedRows.size===1 && checkedRows.has(track.rows[1]);
                            el('unassignedOnly').click();
                            const wrapped=filtered && targeted && track.rows[1].commentary_only && liveCues[1].text.includes(String.fromCharCode(10));
                            el('checkAll').checked=true;el('checkAll').dispatchEvent(new Event('change'));el('bulkName').value='宝鐘マリン';el('applySpeaker').click();
                            const assigned=checkedRows.size===0 && !el('checkAll').checked && track.rows.every(r=>r.speaker==='宝鐘マリン') &&
                                el('usedSpeaker').options.length===2 && liveCues.every(c=>c.position===14);
                            selectCue(0);
                            el('row1').dispatchEvent(new MouseEvent('contextmenu',{bubbles:true}));
                            const visible=el('cueMenu').matches(':popover-open');
                            el('removeCue').click();
                            visible && wrapped && assigned && track.rows.length===1 && track.rows[0]===keep &&
                                cueIndex===0 && !el('cueMenu').matches(':popover-open')
                        """)
                        if not menu_ok:
                            raise RuntimeError("右クリックした字幕の削除を確認できませんでした。")
                        timing_ok = window.evaluate_js("""
                            v.pause();track.rows[0].end=2.875;updateFields();
                            el('cueStart').value='0.16';el('cueStart').dispatchEvent(new Event('change'));
                            const rounded=track.rows[0].start===0.2 && track.rows[0].end===2.875 &&
                                el('cueEnd').value==='2.9' && el('cueStart').step==='0.1';
                            el('playCueStart').click();
                            rounded && Math.abs(v.currentTime-0.2)<0.05
                        """)
                        if not timing_ok:
                            raise RuntimeError("字幕時刻の0.1秒調整と開始位置を確認できませんでした。")
                        def wait_state(condition):
                            until = time.monotonic() + 5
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
                        wait_state("sequenceIndex===0 && !v.paused && !introMusic.paused")
                        window.evaluate_js("el('instantPreview').click();el('instantPreview').click()")
                        wait_state("sequenceIndex===0 && !v.paused && !introMusic.paused")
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
                        if not centered_ok:
                            raise RuntimeError("字幕の中央配置・アイコン表示切替を確認できませんでした。")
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
                            const probe={...track,mode:'both',intro:{title:'語'.repeat(32),title_en:'W'.repeat(64),description:'説'.repeat(80),description_en:'W'.repeat(160),ids:[]}};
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
                        sidebar_ok = window.evaluate_js("""
                            zoom.value='100%';applyZoom();el('previewView').click();
                            track.mode='en';track.position='bottom';track.speakerPositions={};
                            track.rows=[{id:'side-tl',start:0,end:1.5,ja:'会話',en:'Speech'},
                              {id:'side-comment',start:0,end:1.5,ja:'日本語の解説',en:'',commentary_only:true}];
                            cueIndex=0;rebuildLiveCues();refreshCueList();v.currentTime=.5;refreshPreviewSidebar();
                            const video=v.getBoundingClientRect(),side=previewSidebar.getBoundingClientRect();
                            const layout=side.left>=video.right && el('previewTLJa').value==='会話' && el('previewCommentaryJa').value==='日本語の解説';
                            const commentary=visibleCues().some(c=>c._parts.some(p=>p.text==='日本語の解説'));
                            el('previewCommentaryJa').focus();el('previewCommentaryJa').value='修正した解説';el('previewCommentaryJa').dispatchEvent(new Event('input'));
                            const edited=track.rows[1].ja==='修正した解説' && v.paused;
                            v.currentTime=2;refreshPreviewSidebar();
                            const stable=previewEditors[1].row===track.rows[1];
                            el('previewCommentaryJa').blur();refreshPreviewSidebar();
                            const empty=el('previewTLJa').disabled && el('previewCommentaryJa').disabled;
                            el('previewTLAdd').click();el('previewTLJa').value='追加TL';el('previewTLJa').dispatchEvent(new Event('input'));
                            el('previewCommentaryAdd').click();el('previewCommentaryJa').value='追加解説';el('previewCommentaryJa').dispatchEvent(new Event('input'));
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
    def __init__(self, url, smoke=False, *, studio=False):
        context = mp.get_context("spawn")
        self.events = context.Queue()
        self.closing = context.Event()
        self.process = context.Process(target=player_worker, args=(url, self.events, self.closing, smoke, studio))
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


def smoke_player(path):
    return all(_smoke_player(path, studio) for studio in (False, True))


def _smoke_player(path, studio):
    from clip_downloader.preview import PreviewServer
    temp = tempfile.TemporaryDirectory()
    server = PreviewServer(Path(temp.name) / "drafts.db")
    player = EmbeddedPlayer(server.add(Path(path), str(Path(path).parent), {}, studio=studio), smoke=True, studio=studio)
    verified = False
    try:
        deadline = time.monotonic() + 35
        while time.monotonic() < deadline:
            for kind, message in player.poll():
                if kind == "error":
                    raise RuntimeError(message)
                if kind == "verified":
                    verified = True
            if player.finished:
                return verified
            time.sleep(0.1)
        return False
    finally:
        player.close()
        server.close()
        temp.cleanup()
