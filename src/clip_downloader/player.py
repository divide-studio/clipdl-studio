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
        title = "ClipStudio" if studio else "範囲クリップ"
        window = webview.create_window(f"Clip Downloader — {title}", url, width=1120, height=900,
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

                        wait_caption("字幕\nCaptions")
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
                                Object.keys(catalog).length===34 && Boolean(catalog['宝鐘マリン'])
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
                              const compact=value!=='100%' || (controls.scrollHeight<=controls.clientHeight+1 &&
                                document.getElementById('toggle').offsetHeight<32);
                              const play=rect('toggle');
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
                            const wrapped=track.rows[1].commentary_only && liveCues[1].text.includes(String.fromCharCode(10));
                            selectCue(0);
                            el('row1').dispatchEvent(new MouseEvent('contextmenu',{bubbles:true}));
                            const visible=el('cueMenu').matches(':popover-open');
                            el('removeCue').click();
                            visible && wrapped && track.rows.length===1 && track.rows[0]===keep &&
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
                                    raise RuntimeError(f"試聴状態を確認できませんでした: {condition}")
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
