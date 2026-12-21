"""Editable Japanese user guide and local revisions for note."""
import json
import os
import re
import tempfile
import time
from difflib import unified_diff
from pathlib import Path

GUIDE = """ClipDL Studioの使い方｜動画の下見から日英字幕付きMP4まで

初めての一本は、短い会話を一つ選ぶところから始めましょう。ここでは、Windows版で動画を選び、日英字幕を付けて完成映像を確認するまでを紹介します。

■ 素材を探す
「YouTube検索」で動画を探します。「カレンダー」では配信予定を確認できます。利用できる素材の範囲は、配信者や権利者のガイドラインで確かめてください。

■ 動画を用意する
「ダウンロード・範囲書き出し」で動画URLと保存先を指定します。一部だけ取得する場合は「指定区間のみ」を選び、開始と終了を入力して「キューに追加・開始」を押します。保存した動画は「ダウンロード済み」から開けます。

■ 見どころを選ぶ
「下見・範囲クリップ」で気になる場面を再生し、Bキーで前後30秒を候補に保存します。最初と最後の発言が途中で切れていないか、選択範囲を再生して確認しましょう。

■ 文字起こしと区間設定
「文字起こし・解析」で対象の動画を解析し、「解析履歴」からStudioを開きます。「字幕編集・トピック作成」で開始位置を「ここから」、終了位置を「ここまで」で決め、「区間を追加」を押します。

■ 字幕編集
タイムライン（TL）で字幕を選ぶと、日本語・英語と表示時刻を編集できます。「終了2秒前から再生」で語尾と字幕の消えるタイミングを合わせます。「非表示」は元の文章を残したまま字幕を映像から外す操作です。

■ 話者設定
字幕を選び、話者を割り当てます。「話者未選択のみ」で割り当て漏れを探せます。同じ人の発言が続くときは、複数の字幕を選択してまとめて話者を設定します。

■ 見出し設定
区間一覧の「区間タイトル」に短い見出しを入力します。見出しは区間の冒頭に最長3秒間表示されます。最初の字幕と重ならないかプレビューで確認しましょう。

■ イントロと英訳
「イントロ」でタイトル、補足の解説、冒頭で再生するTL番号を指定します。英語化した後は、名前や口調が伝わるかを確認します。「字幕設定」で表示言語、位置、文字サイズを調整できます。

■ 完成映像と公開準備
「完成プレビュー」で区間のつなぎ目と日英字幕を確認します。「切り出し開始」でMP4を書き出します。「公開準備」ではサムネイルや概要欄、多言語CCを確認し、YouTubeへの非公開アップロードを進められます。"""


def article(text):
    title, _, body = text.strip().partition("\n")
    if not title.strip() or not body.strip():
        raise ValueError("1行目にタイトル、2行目以降に本文を入力してください。")
    return title.strip(), body.strip()


def changes(previous, current):
    return "\n".join(unified_diff(previous.splitlines(), current.splitlines(),
                                  "前回の原稿", "今回の原稿", lineterm=""))


def save(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)

EDITOR = re.compile(r"https://editor\.note\.com/notes/(n[a-zA-Z0-9]+)/edit/?")


def clean(value):
    return "\n".join(line.rstrip() for line in value.replace("\r", "").strip().splitlines())


def check_target(url, remote, previous):
    match = EDITOR.fullmatch(url)
    if not match or (previous and match[1] != previous["key"]):
        raise ValueError("連携するnote下書きの編集画面を開いてください。")
    expected = article(previous["text"]) if previous else ("", "")
    if tuple(map(clean, remote)) != tuple(map(clean, expected)):
        raise ValueError("note側に別の内容があります。上書きを中止しました。対象のタイトル・本文を確認してください。")
    return match[1]


# Only support plain-text drafts. Never send the local text to another origin.
EDITOR_JS = r"""
(url, before, after, selectOnly) => {
  if (location.href !== url || location.origin !== 'https://editor.note.com') return null;
  const titles = document.querySelectorAll('textarea[placeholder*="タイトル"],input[placeholder*="タイトル"]');
  const bodies = document.querySelectorAll('.ProseMirror[contenteditable="true"]');
  if (titles.length !== 1 || bodies.length !== 1) return null;
  const title=titles[0], body=bodies[0];
  if (title.disabled || title.readOnly || body.querySelector(':not(p,br)')) return null;
  if ([...body.childNodes].some(n=>n.nodeType!==1 || n.tagName!=='P')) return null;
  const read=()=>[title.value, [...body.children].map(p=>p.innerText.trimEnd()).join('\n\n')];
  if (!after) return read();
  if (JSON.stringify(read()) !== JSON.stringify(before)) return false;
  if (before[1] !== after[1]) {
    const selection=getSelection();
    if (selectOnly) {
      body.focus();
      selection.selectAllChildren(body);
      document.dispatchEvent(new Event('selectionchange'));
      return true;
    }
    if(document.activeElement!==body || !selection.rangeCount ||
       !body.contains(selection.anchorNode) || !body.contains(selection.focusNode) ||
       selection.toString().replace(/[\r\n]/g,'')!==before[1].replace(/[\r\n]/g,'')) return false;
    const data=new DataTransfer();
    data.setData('text/plain',after[1]);
    const unhandled=body.dispatchEvent(new ClipboardEvent('paste',{clipboardData:data,bubbles:true,cancelable:true}));
    if (unhandled && JSON.stringify(read()) === JSON.stringify(before)) {
      const temp=document.createElement('div');
      for (const line of after[1].split('\n\n')) {
        const p=document.createElement('p');
        for(const [i,part] of line.split('\n').entries()){
          if(i || !line) p.append(document.createElement('br'));
          p.append(document.createTextNode(part));
        }
        temp.append(p);
      }
      if (!document.execCommand('insertHTML',false,temp.innerHTML)) return false;
    }
  }
  if (selectOnly) return true;
  if (before[0] !== after[0]) {
    const setter=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(title),'value').set;
    setter.call(title,after[0]);
    title.dispatchEvent(new Event('input',{bubbles:true}));
    title.dispatchEvent(new Event('change',{bubbles:true}));
  }
  return true;
}
"""


SAVE_JS = r"""
(url, expected, click) => {
  const current = (READ_EDITOR)(url);
  if (!current || JSON.stringify(current)!==JSON.stringify(expected)) return 'changed';
  const buttons=[...document.querySelectorAll('button')].filter(b=>b.innerText.trim()==='下書き保存');
  if (click && buttons.length===1 && !buttons[0].disabled) {
    buttons[0].click();
    return 'clicked';
  }
  return document.body.innerText.split('\n').some(s=>s.trim()==='下書きを保存しました')?'saved':'waiting';
}
""".replace("READ_EDITOR", EDITOR_JS)


def sync_draft(window, previous, text, link=False):
    url = window.get_current_url()
    if not url or not EDITOR.fullmatch(url):
        raise ValueError("noteにログインし、対象の下書きの編集画面を開いてください。")

    def evaluate(script, *params):
        args = json.dumps([url, *params])
        return window.evaluate_js(f"({script})(...{args})")

    remote = evaluate(EDITOR_JS)
    if not remote:
        raise ValueError("標準のテキスト編集欄を確認できません。画像や装飾は上書きしません。")
    key = check_target(url, remote, previous)
    if link:
        if not previous or text != previous["text"]:
            raise ValueError("連携する原稿を確認してください。")
        return key, "タイトルと本文が一致しました。既存の下書きに連携しました。"
    # ProseMirror observes the DOM selection asynchronously. Do not paste in
    # the same event turn as the selection, or it can insert at the old caret.
    if not evaluate(EDITOR_JS, remote, article(text), True):
        raise ValueError("本文を選択できません。更新を中止しました。")
    time.sleep(0.35)
    if not evaluate(EDITOR_JS, remote, article(text), False):
        raise ValueError("入力中に変更がありました。noteの内容を確認してください。")
    time.sleep(0.8)
    updated = evaluate(EDITOR_JS)
    check_target(url, updated, {"key": key, "text": text})
    result = evaluate(SAVE_JS, updated, True)
    deadline = time.monotonic() + 12
    while result in ("waiting", "clicked") and time.monotonic() < deadline:
        time.sleep(0.25)
        result = evaluate(SAVE_JS, updated, False)
    if result != "saved":
        raise ValueError("保存完了を確認できません。noteの下書きを開き直して確認してください。")
    return key, "noteの下書き保存を確認しました。公開はしていません。"


def editor_worker(connection, url, profile):
    import webview
    from webview.errors import JavascriptException, WebViewException
    window = webview.create_window("ClipDL Studio — note下書き（ログイン保持）", url, width=980, height=750)

    import threading
    closed = threading.Event()
    window.events.closed += closed.set

    def listen():
        try:
            while not closed.is_set():
                if not connection.poll(0.2):
                    continue
                command = connection.recv()
                if command == "close":
                    window.destroy()
                    return
                try:
                    if command == "reopen":
                        window.load_url(url)
                        continue
                    connection.send(sync_draft(window, *command))
                except ValueError as exc:
                    connection.send(("", str(exc)))
                except (JavascriptException, WebViewException, TypeError, RuntimeError):
                    connection.send(("", "入力を確認できません。note側の内容と保存状態を確認してください。"))
        except (EOFError, OSError):
            return

    # Only the dedicated note process uses this WebView2 profile.
    webview.start(listen, gui="edgechromium", private_mode=False, storage_path=str(profile))


class ManualEditor:
    def __init__(self, root, path):
        import tkinter as tk
        from tkinter import ttk
        from tkinter.scrolledtext import ScrolledText
        self.path = path
        self.state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        if not isinstance(self.state, dict) or not isinstance(self.state.get('draft', ''), str):
            raise TypeError('Invalid local draft')
        self.worker = None
        self.pending = None
        self.window = w = tk.Toplevel(root)
        w.title("ClipDL Studio ｜ note操作マニュアル")
        from clip_downloader.theme import size_dialog
        size_dialog(w, 1020, 680)
        w.protocol("WM_DELETE_WINDOW", self.close)
        wrap = ttk.Frame(w, padding=14)
        wrap.pack(fill="both", expand=True)
        ttk.Label(wrap, text="操作マニュアル　／　1行目は記事タイトル、空行を挟んで本文を入力").pack(anchor="w")
        destination = ttk.Frame(wrap)
        destination.pack(fill="x", pady=5)
        ttk.Label(destination, text="既存の下書きURL").pack(side="left")
        self.url = tk.StringVar(value=self.state.get("target", ""))
        self.entry = ttk.Entry(destination, textvariable=self.url)
        self.entry.pack(side="left", expand=True, fill="x", padx=6)
        self.link = ttk.Button(destination, text="一致を確認して連携", command=self.link_draft)
        self.link.pack(side="right")
        self.tabs = ttk.Notebook(wrap)
        self.edit, self.preview, self.diff = [
            ScrolledText(self.tabs, wrap="word", padx=18, pady=14, undo=True,
                         font=("Yu Gothic UI", 12), spacing3=5, width=40, height=12)
            for _ in range(3)]
        for box, label in zip((self.edit, self.preview, self.diff),
                              ("構成・本文を編集", "記事プレビュー", "前回入力との差分")):
            self.tabs.add(box.master, text=label)
        self.edit.insert("1.0", self.state.get("draft", GUIDE))
        self.edit.edit_reset()
        self.preview.tag_configure("title", font=("Yu Gothic UI", 17, "bold"))
        self.preview.tag_configure("heading", font=("Yu Gothic UI", 14, "bold"), foreground="#11675a")
        self.diff.tag_configure("+", background="#dcf8e5", foreground="#16552a")
        self.diff.tag_configure("-", background="#ffe5e4", foreground="#882e29")
        self.tabs.bind("<<NotebookTabChanged>>", self.refresh)
        self.status = tk.StringVar(value="既存記事は編集URLを入力して「noteを開く」。空欄なら新規作成します。")
        ttk.Label(wrap, textvariable=self.status, wraplength=730).pack(anchor="w")
        bar = ttk.Frame(wrap)
        bar.pack(side="bottom", fill="x", pady=(10, 0))
        for label, action in (("PCに保存", self.persist), ("履歴を復元", self.restore),
                              ("本文コピー", self.copy), ("noteを開く", self.open_note),
                              ("差分を確認", lambda: self.tabs.select(2))):
            ttk.Button(bar, text=label, command=action).pack(side="left", padx=2)
        self.apply = ttk.Button(bar, text="承認して下書きに反映", command=self.submit, state="disabled")
        self.apply.pack(side="right")
        self.tabs.pack(fill="both", expand=True, pady=8)
        self.refresh()

    def text(self):
        return self.edit.get("1.0", "end-1c")

    def refresh(self, event=None):
        current = self.text()
        prev = self.state.get("previous", {}).get("text", "")
        delta = changes(prev, current)
        for box, content in ((self.preview, current), (self.diff, delta or "変更はありません。")):
            box.configure(state="normal")
            box.delete("1.0", "end")
            for i, line in enumerate(content.splitlines()):
                tag = line[:1] if box is self.diff else (
                    "title" if not i else "heading" if line.startswith("■") else "")
                box.insert("end", line+"\n", tag)
            box.configure(state="disabled")
        if self.state.get("previous"):
            self.url.set("https://editor.note.com/notes/" + self.state["previous"]["key"] + "/edit/")
        locked = self.pending is not None or self.state.get("previous")
        self.entry.configure(state="readonly" if locked else "normal")
        self.link.configure(state="disabled" if locked else "normal")
        self.reviewed = current
        enabled = self.tabs.index("current") == 2 and delta and self.pending is None
        self.apply.configure(state="normal" if enabled else "disabled")

    def persist(self):
        from tkinter import messagebox
        self.state["draft"] = self.text()
        if EDITOR.fullmatch(self.url.get().strip()):
            self.state["target"] = self.url.get().strip()
        else:
            self.state.pop("target", None)
        try:
            save(self.path, self.state)
        except OSError:
            messagebox.showerror("保存失敗", "原稿を保存できません。保存先を確認してください。", parent=self.window)
            return False
        self.status.set("PCに保存しました。noteには送信していません。")
        return True

    def restore(self):
        from tkinter import simpledialog
        history = self.state.get("history", [])
        if not history:
            self.status.set("まだ入力履歴がありません。")
            return
        items = list(reversed(history))
        prompt = "復元する番号を入力（現在の編集内容を置換）\n" + "\n".join(
            f"{i}. {item['date']}　{item['text'].splitlines()[0][:20]}" for i, item in enumerate(items, 1))
        index = simpledialog.askinteger("入力履歴", prompt, minvalue=1, maxvalue=len(items), parent=self.window)
        if index:
            self.tabs.select(0)
            self.edit.delete("1.0", "end")
            self.edit.insert("1.0", items[index-1]["text"])
            self.status.set("編集欄に復元しました。noteは変更していません。")

    def copy(self):
        try:
            _, body = article(self.text())
        except ValueError as exc:
            self.status.set(str(exc))
            return
        self.window.clipboard_clear()
        self.window.clipboard_append(body)
        self.status.set("本文をコピーしました。タイトルは1行目からコピーしてください。")

    def link_draft(self):
        match = EDITOR.fullmatch(self.url.get().strip())
        if not match:
            self.status.set("https://editor.note.com/notes/…/edit/ の編集URLを入力してください。")
            return
        if self.state.get("previous") or self.pending is not None:
            return
        if not self.worker or not self.worker.is_alive():
            self.open_note()
            return
        text = self.text()
        try:
            article(text)
            self.channel.send(({"key": match[1], "text": text}, text, True))
        except (OSError, ValueError):
            self.status.set("原稿とnoteの編集画面を確認してください。")
            return
        self.pending = text
        self.refresh()
        self.status.set("下書きとの一致を確認中。noteへの書き込みは行いません。")
        self.window.after(200, self.poll)

    def open_note(self):
        import multiprocessing as mp
        if self.pending is not None:
            return
        if self.worker and self.worker.is_alive():
            if self.url.get().strip() and self.url.get().strip() == self.opened_url:
                from tkinter import messagebox
                if messagebox.askyesno("note", "編集画面を再読み込みしますか？ 未保存の内容は失われます。", parent=self.window):
                    self.channel.send("reopen")
            else:
                self.status.set("専用ウィンドウを閉じてから開き直してください。")
            return
        prev = self.state.get("previous")
        url = self.url.get().strip()
        if url and not EDITOR.fullmatch(url):
            self.status.set("noteの下書きの編集URLを確認してください。")
            return
        url = url or "https://editor.note.com/new"
        if prev and re.fullmatch(r"n[a-zA-Z0-9]+", prev["key"]):
            url = f"https://editor.note.com/notes/{prev['key']}/edit/"
        self.opened_url = url
        self.channel, child = mp.Pipe()
        profile = self.path.parent / "note-webview2"
        self.worker = mp.Process(target=editor_worker, args=(child, url, profile), daemon=True)
        self.worker.start()
        child.close()
        self.status.set("このPCの専用ブラウザにログイン状態を保持します。対象の下書きを開き、差分を確認してください。")

    def submit(self):
        from tkinter import messagebox
        text = self.text()
        if self.pending is not None or text != self.reviewed or self.tabs.index("current") != 2:
            return
        try:
            title, _ = article(text)
        except ValueError as exc:
            self.status.set(str(exc))
            return
        if not self.worker or not self.worker.is_alive():
            self.open_note()
            return
        prev = self.state.get("previous")
        if not prev and self.url.get().strip():
            self.status.set("初回は原稿を一致させて「一致を確認して連携」を押してください。")
            return
        target = prev["key"] if prev else "現在開いている空の新規記事"
        if not messagebox.askyesno("note下書きの更新", f"対象　{target}\n原稿　{title}\n\n"
                                   "ログイン中のアカウントを確認しましたか？\n確認した原稿を下書きに入力します。公開はしません。", parent=self.window):
            return
        if not self.persist():
            return
        try:
            self.channel.send((prev, text))
        except OSError:
            self.status.set("noteを開き直してください。")
            return
        self.pending = text
        self.apply.configure(state="disabled")
        self.status.set("noteの内容を照合中…")
        self.window.after(200, self.poll)

    def poll(self):
        from datetime import datetime
        try:
            if not self.channel.poll():
                if self.worker.is_alive():
                    self.window.after(200, self.poll)
                    return
                raise EOFError
            key, message = self.channel.recv()
        except (OSError, EOFError):
            key, message = "", "接続が切れました。noteの保存状態を確認してください。"
        if key:
            item = {"key": key, "text": self.pending, "date": datetime.now().astimezone().isoformat(timespec="minutes")}
            self.state["previous"] = item
            self.state["history"] = (self.state.get("history", []) + [item])[-10:]
            if not self.persist():
                message = "入力済みですがPCへの履歴保存に失敗しました。再保存してください。"
        self.pending = None
        self.status.set(message)
        self.refresh()

    def close(self):
        if self.pending is not None:
            self.status.set("入力結果の確認を待ってください。")
            return False
        if not self.persist():
            return False
        if self.worker and self.worker.is_alive():
            from tkinter import messagebox
            if not messagebox.askokcancel("note", "noteで下書きが保存されたことを確認してから閉じてください。", parent=self.window):
                return False
            try:
                self.channel.send("close")
                self.worker.join(timeout=2)
            except OSError:
                pass
        self.window.destroy()
        return True
