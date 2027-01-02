"""Windows desktop application. Downloads run in a separate process."""

import argparse
import json
import multiprocessing as mp
import os
import platform
import sqlite3
import subprocess
import sys
import uuid
from contextlib import closing
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path

import imageio_ffmpeg

from clip_downloader.analysis_history import STUDIO, AnalysisHistory
from clip_downloader.analysis_ui import AnalysisPanel
from clip_downloader.app_version import window_title
from clip_downloader.download import DownloadRequest, deno_path, parse_time
from clip_downloader.jobs import DownloadQueue
from clip_downloader.library import DownloadLibrary, confirm_recycle_video
from clip_downloader.theme import apply_theme
from clip_downloader.workspace import Home, Workspace

DEFAULT_FONT_SIZE = 11
FONT_SIZES = tuple(range(9, 15))


def settings_file(lite=False):
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / ("ClipDLStudioLite" if lite else "ClipDownloader") / "settings.json"


def load_settings(lite=False):
    try:
        data = json.loads(settings_file(lite).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def queue_database(lite=False):
    path = settings_file(lite).with_name("download-queue.db")
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE IF NOT EXISTS downloads (id TEXT PRIMARY KEY, request TEXT NOT NULL)")
    return db


def check_environment():
    import tkinter
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    result = {}
    for name, binary in (("ffmpeg", imageio_ffmpeg.get_ffmpeg_exe()), ("deno", deno_path())):
        args = [binary, "-version" if name == "ffmpeg" else "--version"]
        output = subprocess.run(args, capture_output=True, text=True, check=True, creationflags=flags)
        result[name] = output.stdout.splitlines()[0]
    return {"python": platform.python_version(), "tk": tkinter.TkVersion,
            "yt_dlp": version("yt-dlp"), **result}


def configure_windows_dpi():
    """Let Tk render text at the display's native DPI on Windows."""
    if sys.platform != "win32":
        return
    import ctypes
    try:
        # Tk uses the system DPI for its initial font and widget sizes.
        if ctypes.windll.shcore.SetProcessDpiAwareness(1) == 0:
            return
    except (AttributeError, OSError):
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except (AttributeError, OSError):
        pass



def configure_ui_fonts(root, size):
    from tkinter import font, ttk

    for name in ("TkDefaultFont", "TkTextFont", "TkFixedFont", "TkMenuFont", "TkHeadingFont"):
        named_font = font.nametofont(name, root=root)
        named_font.configure(size=size)

    style = ttk.Style(root)
    row_height = font.nametofont("TkDefaultFont", root=root).metrics("linespace")
    style.configure("Treeview", font="TkDefaultFont", rowheight=row_height + root.winfo_pixels("6p"))
    style.configure("Treeview.Heading", font="TkHeadingFont")


class Application:
    def __init__(self, root, *, lite=False, english=False):
        import tkinter as tk
        from tkinter import ttk
        self.root = root
        self.closing = False
        self.lite = lite
        saved = load_settings(lite)
        brand = 'ClipDL Studio Lite' if lite else 'ClipDL Studio'
        from clip_downloader.codex_settings import review_options
        try:
            self.codex_review = review_options(**saved.get('codex_review', {}))
        except (TypeError, ValueError):
            self.codex_review = review_options()
        self.usage_notice_version = saved.get("usage_notice_version", 0)
        self.usage_notice = None
        font_size = saved.get("font_size")
        self.font_size = font_size if type(font_size) is int and font_size in FONT_SIZES else DEFAULT_FONT_SIZE
        apply_theme(root)
        configure_ui_fonts(root, self.font_size)
        self.directory = tk.StringVar(value=saved.get("directory", str(Path.home() / "Videos" / "ClipDL Studio")))
        self.quality = tk.StringVar(value=saved.get("quality", "1080p"))
        if self.quality.get() not in ("720p", "1080p", "最高画質"):
            self.quality.set("1080p")
        self.parallel = tk.StringVar(value=str(saved.get("parallel", 2)))
        if self.parallel.get() not in ("1", "2", "3", "4"):
            self.parallel.set("2")
        self.downloads = DownloadQueue(limit=int(self.parallel.get()))
        self.removing_jobs = set()
        self.skip_existing = tk.BooleanVar(value=True)
        self.partial = tk.BooleanVar()
        self.start_time = tk.StringVar(value="00:00:00")
        self.end_time = tk.StringVar(value="00:00:30")
        self.status = tk.StringVar(value="URLを1行に1件入力してください。")
        root.title(window_title().replace("ClipDL Studio", brand))
        self.workspace = Workspace(root)
        scale = self.workspace.scale
        width = min(round(1420 * scale), root.winfo_screenwidth() - round(54 * scale))
        height = min(round(920 * scale), root.winfo_screenheight() - round(108 * scale))
        root.geometry(f"{width}x{height}")
        root.minsize(780, 650)
        self.notebook = self.workspace.notebook
        frame = ttk.Frame(self.notebook, padding=18)
        self.download_frame = frame
        self.notebook.add(frame, text="ダウンロード・範囲書き出し")
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(7, weight=1)
        ttk.Label(frame, text=brand, font=("Segoe UI", 20)).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 12))
        ttk.Label(frame, text="動画URL\n1行に1件").grid(row=1, column=0, sticky="nw", padx=(0, 12))
        self.url_text = tk.Text(frame, height=4, wrap="none", undo=True)
        self.url_text.grid(row=1, column=1, columnspan=2, sticky="ew", pady=6)
        ttk.Label(frame, text="保存先").grid(row=2, column=0, sticky="w")
        ttk.Entry(frame, textvariable=self.directory).grid(row=2, column=1, sticky="ew")
        ttk.Button(frame, text="参照…", command=self.browse).grid(row=2, column=2, padx=(8, 0))
        options = ttk.Frame(frame)
        options.grid(row=3, column=0, columnspan=3, sticky="ew", pady=12)
        ttk.Label(options, text="画質").pack(side="left", padx=(0, 8))
        ttk.Combobox(options, textvariable=self.quality, state="readonly",
                     values=("720p", "1080p", "最高画質"), width=10).pack(side="left")
        ttk.Label(options, text="同時DL").pack(side="left", padx=(18, 8))
        parallel = ttk.Combobox(options, textvariable=self.parallel, state="readonly",
                                values=("1", "2", "3", "4"), width=3)
        parallel.pack(side="left")
        parallel.bind("<<ComboboxSelected>>", lambda _: self.set_parallel())
        ttk.Checkbutton(options, text="取得済みをスキップ", variable=self.skip_existing).pack(
            side="left", padx=18)
        times = ttk.Frame(frame)
        if not lite:
            times.grid(row=4, column=0, columnspan=3, sticky="ew")
        ttk.Checkbutton(times, text="指定区間のみ", variable=self.partial,
                        command=self.update_range).pack(side="left", padx=(0, 12))
        ttk.Label(times, text="開始").pack(side="left")
        self.start_entry = ttk.Entry(times, textvariable=self.start_time, width=12)
        self.start_entry.pack(side="left", padx=8)
        ttk.Label(times, text="終了").pack(side="left")
        self.end_entry = ttk.Entry(times, textvariable=self.end_time, width=12)
        self.end_entry.pack(side="left", padx=8)
        ttk.Label(times, text="時:分:秒（小数可）").pack(side="left")
        ttk.Label(frame, text="全編を取得します。保存後は「MP4・範囲クリップ」から編集できます。" if lite else "保存先内の完了情報と実ファイルで確認します。区間の境界は少しずれる場合があります。",
                  wraplength=860).grid(row=5, column=0, columnspan=3, sticky="w", pady=8)
        actions = ttk.Frame(frame)
        actions.grid(row=6, column=0, columnspan=3, sticky="ew", pady=8)
        self.start_button = ttk.Button(actions, text="全編をダウンロード" if lite else "キューに追加・開始", style="Primary.TButton", command=self.start)
        self.start_button.pack(side="left")
        ttk.Button(actions, text="選択をキャンセル", command=self.cancel_selected).pack(
            side="left", padx=8)
        ttk.Button(actions, text="すべて停止", command=self.cancel).pack(side="left")
        ttk.Button(actions, text="保存フォルダを開く", command=self.open_folder).pack(side="right")
        table_frame = ttk.Frame(frame)
        table_frame.grid(row=7, column=0, columnspan=3, sticky="nsew")
        resume_actions = ttk.Frame(table_frame)
        resume_actions.pack(side="top", fill="x")
        ttk.Button(resume_actions, text="選択したDLを再開", command=self.resume_selected).pack(side="left")
        ttk.Button(resume_actions, text="停止したDLを一覧から削除",
                   command=self.remove_selected).pack(side="left", padx=8)
        ttk.Button(resume_actions, text="完了したキューを削除",
                   command=self.remove_completed).pack(side="left")
        self.table = ttk.Treeview(table_frame, columns=("video", "range", "progress"),
                                  show="headings", selectmode="extended", height=8)
        for key, title, width in (("video", "動画", 390), ("range", "区間", 130),
                                  ("progress", "状態・進捗", 300)):
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=80)
        self.queue_menu = tk.Menu(self.table, tearoff=False)
        self.table.bind("<Button-3>", self.popup_queue_menu)
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)
        self.log = tk.Text(frame, height=3, wrap="word", state="disabled")
        self.log.grid(row=8, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        ttk.Label(frame, textvariable=self.status, wraplength=860).grid(
            row=9, column=0, columnspan=3, sticky="w", pady=(10, 0))
        if not lite:
            from clip_downloader.research import ResearchTab
            from clip_downloader.search import VideoSearch
            from clip_downloader.stream_calendar import CalendarTab
            from clip_downloader.youtube_tab import YouTubeTab
            self.search = VideoSearch(self.notebook, self.add_search_urls, self.queue_search_urls)
            self.notebook.insert(0, self.search.frame)
            self.research = ResearchTab(self.notebook, self.add_search_urls, self.queue_search_urls)
            self.notebook.insert(1, self.research.frame)
            self.youtube = YouTubeTab(self.notebook, saved.get("youtube_oauth_file", ""),
                                      self.save_settings, self.add_search_urls, self.queue_search_urls)
            self.calendar = CalendarTab(self.notebook, settings_file().with_name("calendar.json"),
                                        self.youtube.client_file.get, self.add_search_urls, self.queue_calendar_urls)
        self.library = DownloadLibrary(self.notebook, self.directory, self.submit_clip,
                                       lambda record: self.analysis.open(record), cancel_clip=self.downloads.cancel,
                                       lite=lite, english=english)
        self.analysis = AnalysisPanel(self.notebook, saved.get("analysis", {}), self.save_settings, lite=lite)
        self.analysis_history = AnalysisHistory(self.notebook, self.directory, saved.get("studio_wsl_path", STUDIO), self.save_settings,
                                                open_clip_studio=self.library.open_clip_studio,
                                                export_clip=self.library.export_analysis, lite=lite)
        self.analysis_history.find_candidates = self.analysis.open_candidates
        self.analysis_history.can_delete = lambda: (
            not self.analysis.queue.busy and not self.analysis.queue.active
            and not self.downloads.busy and not self.downloads.active
            and not self.library.players)
        self.analysis_history.on_deleted = self.analysis.remove_deleted_result
        self.analysis.bind_result_menu(self.analysis_history.completed_menu)
        self.manual = None
        self.analysis_history.review_options = lambda: dict(self.codex_review)
        if lite:
            self.analysis.on_completed = self.analysis_history.include_result
            self.workspace.navigation([
                ("素材", [("全編DL・出力", frame), ("MP4・範囲クリップ", self.library.frame)]),
                ("字幕", [("日本語文字起こし", self.analysis.frame),
                        ("AI補正・TL編集", self.analysis_history.frame)])], brand=brand)
            ttk.Button(actions, text="MP4を開く", command=self.library.choose_mp4).pack(side="right", padx=8)
        else:
            self.setup_full_workspace(frame)
        self.notebook.bind("<<NotebookTabChanged>>", self.tab_changed)
        self.update_range()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Control-w>", self.close_from_keyboard)
        root.after(150, self.poll)
        self.notebook.select(frame if lite else self.home.frame)
        self.restore_downloads()

    def setup_full_workspace(self, frame):
        import tkinter as tk
        from tkinter import ttk

        from clip_downloader.codex_settings import EFFORTS
        from clip_downloader.operation_history import OperationHistory

        settings = ttk.Notebook(self.notebook)
        appearance = ttk.Frame(settings, padding=18)
        people = ttk.Frame(settings, padding=18)
        settings.add(appearance, text="一般")
        settings.add(people, text="キャラクター")
        self.notebook.add(settings, text="設定")
        ttk.Label(appearance, text="文字サイズ（ポイント）").grid(row=0, column=0, sticky="w")
        self.font_size_choice = tk.StringVar(value=str(self.font_size))
        font_picker = ttk.Combobox(appearance, textvariable=self.font_size_choice,
                                   values=FONT_SIZES, state="readonly", width=4)
        font_picker.grid(row=0, column=1, padx=8)
        self.font_size_status = tk.StringVar()
        ttk.Button(appearance, text="適用", command=self.apply_font_size).grid(row=0, column=2)
        ttk.Label(appearance, textvariable=self.font_size_status).grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(8, 0))
        from clip_downloader.characters import CharacterEditor
        self.character_editor = CharacterEditor(people)
        ttk.Button(appearance, text="利用上の注意・免責事項", command=self.show_usage_notice).grid(
            row=3, column=0, columnspan=3, sticky="w", pady=8)
        codex_box = ttk.LabelFrame(appearance, text="Codex 日本語チェック", padding=10)
        codex_box.grid(row=4, column=0, columnspan=3, sticky="ew", pady=8)
        self.codex_model = tk.StringVar(value=self.codex_review["model"])
        self.codex_effort = tk.StringVar(value=self.codex_review["reasoning_effort"])
        ttk.Label(codex_box, text="モデル").grid(row=0, column=0, sticky="w")
        ttk.Combobox(codex_box, textvariable=self.codex_model,
                     values=("gpt-6.3-astra", "gpt-6.1-sol", "gpt-6-sol"), width=24).grid(row=0, column=1, padx=8)
        ttk.Label(codex_box, text="推論の強さ").grid(row=1, column=0, sticky="w")
        ttk.Combobox(codex_box, textvariable=self.codex_effort,
                     values=EFFORTS, state="readonly", width=24).grid(row=1, column=1, padx=8, pady=6)
        ttk.Button(codex_box, text="保存", command=self.save_codex_options).grid(row=0, column=2, rowspan=2)
        self.codex_status = tk.StringVar()
        ttk.Label(codex_box, textvariable=self.codex_status).grid(row=2, column=0, columnspan=3, sticky="w")
        from clip_downloader.outro import intro_music_path, music_path
        for row, (label, path) in enumerate([("イントロBGM", intro_music_path()), ("アウトロ音源", music_path())], 6):
            status = tk.StringVar(value="登録済み" if path.is_file() else "未登録")
            ttk.Button(appearance, text=label + "を選択",
                       command=lambda p=path, s=status: self.select_music(p, s)).grid(row=row, column=0, sticky="w", pady=8)
            ttk.Label(appearance, textvariable=status).grid(row=row, column=1, columnspan=2, sticky="w")
        ttk.Button(appearance, text="note操作マニュアル", command=self.open_manual).grid(
            row=5, column=0, columnspan=3, sticky="w", pady=8)
        self.operation_history = OperationHistory(self.notebook,
            settings_file().with_name("operation-history.db"), self.reopen_operation)
        self.library.on_open_player = self.record_player_operation
        self.analysis.on_open = lambda record: self.operation_history.record({
            "screen": "文字起こし・解析", "path": record["output"],
            "title": record.get("title") or Path(record["output"]).stem})
        self.home = Home(self)
        self.workspace.navigation([
            ("", [("ホーム", self.home.frame)]),
            ("素材を探す", [("カレンダー", self.calendar.frame), ("YouTube検索", self.search.frame),
                       ("リサーチ", self.research.frame)]),
            ("制作", [("ダウンロード・出力", frame), ("ダウンロード済み", self.library.frame),
                    ("文字起こし・解析", self.analysis.frame), ("解析履歴", self.analysis_history.frame)]),
            ("管理", [("動画分析", self.youtube.analytics.frame), ("操作履歴", self.operation_history.frame), ("YouTube連携", self.youtube.frame),
                    ("設定", settings)])])

    def select_music(self, target, status):
        import shutil
        from tkinter import filedialog, messagebox

        source = filedialog.askopenfilename(parent=self.root, filetypes=[("音源", "*" + target.suffix)])
        if not source:
            return
        if target.exists() and not messagebox.askyesno("音源の変更", "登録済みの音源を変更しますか？", parent=self.root):
            return
        temp = target.with_suffix(f".{uuid.uuid4().hex}{target.suffix}")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, temp)
            probe = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-v", "error",
                                    "-i", str(temp), "-map", "0:a:0", "-t", "1", "-f", "null", "-"],
                                   capture_output=True, timeout=10, check=False,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
            if probe.returncode:
                raise ValueError("音声を読み込めません。ファイル形式を確認してください。")
            temp.replace(target)
            status.set("登録済み。字幕編集を開き直すと反映されます。")
        except (ValueError, OSError, subprocess.TimeoutExpired) as error:
            messagebox.showerror("音源を登録できません", str(error), parent=self.root)
        finally:
            temp.unlink(missing_ok=True)

    def open_manual(self):
        from tkinter import messagebox

        from clip_downloader.note_manual import ManualEditor
        if self.manual and self.manual.window.winfo_exists():
            self.manual.window.lift()
            return
        try:
            self.manual = ManualEditor(self.root, settings_file().with_name("note-manual.json"))
        except (OSError, TypeError, ValueError):
            messagebox.showerror("note操作マニュアル", "保存した原稿を読み込めません。", parent=self.root)

    def show_usage_notice(self):
        from clip_downloader.usage_notice import UsageNotice
        if self.usage_notice and self.usage_notice.window.winfo_exists():
            self.usage_notice.window.lift()
            return
        self.usage_notice = UsageNotice(self.root, self.acknowledge_usage_notice)

    def acknowledge_usage_notice(self):
        from clip_downloader.usage_notice import NOTICE_VERSION
        previous = self.usage_notice_version
        self.usage_notice_version = NOTICE_VERSION
        if not self.save_settings():
            self.usage_notice_version = previous
            return False
        return True

    def restore_downloads(self):
        if not settings_file(self.lite).with_name("download-queue.db").is_file():
            return
        try:
            with closing(queue_database(self.lite)) as db:
                for (payload,) in db.execute("SELECT request FROM downloads ORDER BY rowid"):
                    try:
                        request = DownloadRequest(**json.loads(payload))
                        job = self.downloads.add(request)
                    except (TypeError, ValueError, AttributeError):
                        continue
                    job.state, job.progress = "cancelled", "中断（再開可能）"
                    self.table.insert("", "end", iid=job.id)
                    self.refresh_row(job)
        except (OSError, sqlite3.Error) as error:
            self.append_log(f"キューを復元できませんでした: {error}")

    def selected_interrupted(self):
        selected = set(self.table.selection())
        return [job for job in self.downloads.jobs if job.id in selected
                and isinstance(job.request, DownloadRequest) and job.state in ("cancelled", "error")]

    def resume_selected(self):
        if self.closing:
            return
        for job in self.selected_interrupted():
            if job.id in self.removing_jobs:
                continue
            job.state, job.progress = "pending", "再開待ち"
            job.terminal = None
            job.stopping = False
            job.stop_thread = None
            job.dead_polls = 0
            self.refresh_row(job)
        self.downloads.launch_pending()

    def forget_download(self, job):
        try:
            with closing(queue_database(self.lite)) as db, db:
                db.execute("DELETE FROM downloads WHERE id = ?", (job.request.resume_id,))
            return True
        except (OSError, sqlite3.Error) as error:
            self.append_log(f"保存したキューを更新できませんでした: {error}")
            return False

    def remove_selected(self):
        for job in self.selected_interrupted():
            if self.forget_download(job):
                self.table.delete(job.id)
                self.downloads.jobs.remove(job)
                self.removing_jobs.discard(job.id)

    def popup_queue_menu(self, event):
        if self.table.identify_region(event.x, event.y) not in ("tree", "cell"):
            return
        row = self.table.identify_row(event.y)
        if not row:
            return
        if row not in self.table.selection():
            self.table.selection_set(row)
        self.table.focus(row)
        self.table.focus_set()
        self.queue_menu.delete(0, "end")
        job = next((item for item in self.downloads.jobs if item.id == row), None)
        if (self.lite and len(self.table.selection()) == 1 and job is not None
                and isinstance(job.request, DownloadRequest) and job.state in ("done", "skipped")
                and (job.terminal or {}).get("result", {}).get("output")):
            for label, action in (("範囲クリップ", "clip"), ("日本語文字起こし", "transcribe"),
                                  ("削除（ごみ箱へ）…", "delete")):
                self.queue_menu.add_command(label=label, command=lambda key=action: self.download_action(job, key))
        else:
            self.queue_menu.add_command(label="選択したキューを削除", command=self.remove_queue_selection)
        try:
            self.queue_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.queue_menu.grab_release()
        return "break"

    def download_action(self, job, action):
        from tkinter import messagebox
        if self.closing or job not in self.downloads.jobs:
            return
        record = job.terminal["result"]
        path = Path(record["output"])
        if not path.is_file() or path.suffix.lower() != ".mp4":
            messagebox.showerror("動画を開けません", f"ダウンロード済みのMP4が見つかりません。\n{path}",
                                 parent=self.root)
            return
        if action == "clip":
            self.library.open_player(path, record, studio=False)
        elif action == "transcribe":
            self.analysis.open(record)
        elif action == "delete" and confirm_recycle_video(path, self.root):
            self.library.invalidate()
            for item in list(self.downloads.jobs):
                output = (item.terminal or {}).get("result", {}).get("output")
                if item.state in ("done", "skipped") and output and Path(output) == path:
                    self.table.delete(item.id)
                    self.downloads.jobs.remove(item)
            self.append_log(f"動画をごみ箱へ移しました。{path.name}")

    def remove_queue_selection(self):
        if self.closing:
            return
        selected = set(self.table.selection())
        for job in self.downloads.jobs:
            if job.id in selected:
                self.removing_jobs.add(job.id)
                self.downloads.cancel(job)
        self.finish_queue_removals()

    def finish_queue_removals(self):
        for job in list(self.downloads.jobs):
            if job.id not in self.removing_jobs or job.process is not None:
                continue
            self.removing_jobs.discard(job.id)
            if (isinstance(job.request, DownloadRequest) and job.request.resume_id
                    and not self.forget_download(job)):
                continue
            self.table.delete(job.id)
            self.downloads.jobs.remove(job)
            self.removing_jobs.discard(job.id)
            self.append_log(f"[{job.id}] キューを一覧から削除しました。動画ファイルは残しています。")

    def remove_completed(self):
        removed = 0
        for job in list(self.downloads.jobs):
            if job.state not in ("done", "skipped") or job.process is not None:
                continue
            if (isinstance(job.request, DownloadRequest) and job.request.resume_id
                    and not self.forget_download(job)):
                continue
            self.table.delete(job.id)
            self.downloads.jobs.remove(job)
            self.removing_jobs.discard(job.id)
            removed += 1
        self.append_log(f"完了したキューを{removed}件、一覧から削除しました。動画ファイルは残しています。")

    def add_search_urls(self, urls):
        if self.closing:
            return
        existing = self.url_text.get("1.0", "end").strip()
        known = set(existing.splitlines())
        added = [url for url in dict.fromkeys(urls) if url not in known]
        if added:
            self.url_text.insert("end-1c", ("\n" if existing else "") + "\n".join(added))
        self.notebook.select(self.download_frame)
        self.url_text.focus_set()

    def queue_search_urls(self, urls):
        if self.start(urls):
            self.notebook.select(self.download_frame)
            return True
        return False

    def queue_calendar_urls(self, urls):
        if self.start(urls):
            self.calendar.status.set(f'{len(urls)}件をDLキューに追加しました。')
            return True
        self.calendar.status.set('DLキューに追加できませんでした。')
        return False

    def submit_clip(self, request):
        if self.closing:
            raise ValueError("終了処理中です。")
        followup = None
        if self.lite and request.after_export != "none":
            review = dict(self.codex_review) if request.after_export == "review" else None
            followup = (self.analysis.read_configuration(), review)
        job = self.downloads.add(request)
        job.followup = followup
        self.table.insert("", "end", iid=job.id)
        self.refresh_row(job)
        self.downloads.launch_pending()
        self.notebook.select(self.download_frame)
        return job

    def record_player_operation(self, path, record, subtitles, studio):
        entry = {"screen": "ClipStudio" if studio else "下見・範囲クリップ",
                 "path": str(path), "title": record.get("title") or Path(path).stem}
        if subtitles:
            entry["subtitles"] = str(subtitles)
        for key in ("source_url", "range"):
            if key in record:
                entry[key] = record[key]
        self.operation_history.record(entry)
        if self.notebook.select() == str(self.home.frame):
            self.home.refresh(latest=True)

    def reopen_operation(self, entry):
        screen = entry["screen"]
        if screen in ("ClipStudio", "下見・範囲クリップ"):
            self.library.open_player(Path(entry["path"]), entry,
                Path(entry["subtitles"]) if entry.get("subtitles") else None,
                studio=screen == "ClipStudio")
        elif screen == "文字起こし・解析" and entry.get("path"):
            self.analysis.open(dict(entry, output=entry["path"]))
        else:
            for tab in self.notebook.tabs():
                if self.notebook.tab(tab, "text") == screen:
                    self.notebook.select(tab)
                    return
            raise ValueError("この画面は現在利用できません。")

    def tab_changed(self, _event=None):
        self.workspace.activate()
        if not self.lite:
            if self.notebook.select() == str(self.home.frame):
                self.home.refresh(latest=True)
            else:
                selected_tab = self.notebook.select()
                if selected_tab and selected_tab != str(self.operation_history.frame):
                    screen = self.notebook.tab(selected_tab, "text")
                    self.operation_history.record({"screen": screen})
        if self.analysis_history.visible:
            self.analysis_history.reload()
        if self.library.visible:
            self.library.refresh()

    def update_range(self):
        for widget in (self.start_entry, self.end_entry):
            widget.configure(state="normal" if self.partial.get() else "disabled")

    def set_parallel(self):
        self.downloads.limit = int(self.parallel.get())
        self.save_settings()

    def apply_font_size(self):
        previous = self.font_size
        self.font_size = int(self.font_size_choice.get())
        if self.save_settings():
            configure_ui_fonts(self.root, self.font_size)
            self.font_size_status.set("文字サイズを保存しました。")
        else:
            self.font_size = previous
            self.font_size_status.set("文字サイズを保存できませんでした。")

    def save_codex_options(self):
        from clip_downloader.codex_settings import review_options
        try:
            options = review_options(self.codex_model.get().strip(), self.codex_effort.get())
        except ValueError as error:
            self.codex_status.set(str(error))
            return
        previous = self.codex_review
        self.codex_review = options
        if self.save_settings():
            self.codex_status.set("保存しました。次回の日本語チェックから適用します。")
        else:
            self.codex_review = previous
            self.codex_status.set("設定を保存できませんでした。")

    def save_settings(self):
        try:
            target = settings_file(self.lite)
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_suffix(f".{os.getpid()}.tmp")
            temporary.write_text(json.dumps({"directory": self.directory.get(),
                                             "quality": self.quality.get(),
                                             "parallel": self.downloads.limit,
                                             "font_size": self.font_size,
                                             "usage_notice_version": self.usage_notice_version,
                                             "analysis": self.analysis.saved,
                                             "codex_review": self.codex_review,
                                             "youtube_oauth_file": self.youtube.client_file.get() if not self.lite else "",
                                             "studio_wsl_path": self.analysis_history.studio_location.get().strip()}, ensure_ascii=False),
                                 encoding="utf-8")
            temporary.replace(target)
            return True
        except OSError as error:
            self.append_log(f"設定を保存できませんでした: {error}")
            return False

    def append_log(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", str(text) + "\n")
        if int(self.log.index("end-1c").split(".")[0]) > 250:
            self.log.delete("1.0", "50.0")
        self.log.see("end")
        self.log.configure(state="disabled")

    def browse(self):
        from tkinter import filedialog
        folder = filedialog.askdirectory()
        if folder:
            self.directory.set(folder)

    def open_folder(self):
        from tkinter import messagebox
        selected = set(self.table.selection())
        job = next((job for job in self.downloads.jobs if job.id in selected), None)
        path = Path(job.folder if job and job.folder else self.directory.get())
        try:
            if not path.is_dir():
                raise ValueError("保存先フォルダはまだ作成されていません。")
            os.startfile(str(path))
        except (OSError, ValueError) as error:
            messagebox.showerror("フォルダを開けません", str(error))

    def start(self, urls=None):
        from tkinter import messagebox
        if self.closing:
            return False
        from_input = urls is None
        try:
            if from_input:
                urls = [line.strip() for line in self.url_text.get("1.0", "end").splitlines()
                        if line.strip()]
            if not 1 <= len(urls) <= 100:
                raise ValueError("URLを1行に1件、1〜100件入力してください。")
            requests = [DownloadRequest(
                url, self.directory.get().strip(), self.quality.get(),
                parse_time(self.start_time.get()) if self.partial.get() else None,
                parse_time(self.end_time.get()) if self.partial.get() else None,
                self.skip_existing.get(),
                uuid.uuid4().hex,
            ) for url in urls]
            for request in requests:
                request.validate()
        except ValueError as error:
            messagebox.showerror("入力を確認してください", str(error))
            return False
        try:
            with closing(queue_database(self.lite)) as db, db:
                db.executemany("INSERT INTO downloads VALUES (?, ?)",
                               [(r.resume_id, json.dumps(asdict(r))) for r in requests])
        except (OSError, sqlite3.Error) as error:
            messagebox.showerror("キューを保存できません", str(error))
            return False
        self.set_parallel()
        for request in requests:
            job = self.downloads.add(request)
            self.table.insert("", "end", iid=job.id)
            self.refresh_row(job)
        if from_input:
            self.url_text.delete("1.0", "end")
        self.downloads.launch_pending()
        return True

    def refresh_row(self, job):
        result = (job.terminal or {}).get("result", {})
        title = result.get("title") or job.request.url
        interval = "全編" if job.request.start is None else f"{job.request.start:g}〜{job.request.end:g}秒"
        ranges = getattr(job.request, "ranges", ())
        if len(ranges) > 1:
            interval = f"{len(ranges)}区間 / 計{sum(b-a for a, b in ranges):g}秒"
        self.table.item(job.id, values=(title, interval, job.progress))

    def handle_event(self, job, event):
        kind = event["type"]
        if kind in ("log", "error"):
            self.append_log(f"[{job.id}] {event['text']}")
        elif kind == "download_phase":
            job.progress = event["text"]
        elif kind == "clip_progress":
            job.progress = f"ローカル切り出し {event['percent']:.0f}%"
        elif kind == "progress":
            total = event.get("total")
            if event.get("status") == "downloading" and total:
                percent = event.get("downloaded", 0) / total * 100
                speed = (event.get("speed") or 0) / 1024 / 1024
                eta = event.get("eta")
                remaining = f"{int(eta)}秒" if eta is not None else "計算中"
                job.progress = f"{percent:.0f}% / {speed:.1f}MB/s / 残り{remaining}"
            else:
                job.progress = "取得・結合中…"
        elif kind == "finished":
            if job.state in ("done", "skipped"):
                if isinstance(job.request, DownloadRequest) and job.request.resume_id:
                    self.forget_download(job)
                self.library.invalidate()
            result = (job.terminal or {}).get("result", {})
            if job.state == "done" and job.followup and not self.closing:
                try:
                    analysis = self.analysis.submit_export(result, *job.followup)
                    job.progress = f"MP4完了 → 日本語文字起こし #{analysis.id}"
                except (OSError, ValueError) as error:
                    job.progress = f"MP4保存済み・文字起こし受付失敗 {error}"
                job.followup = None
            self.append_log(f"[{job.id}] {job.progress}: {result.get('output', '')}")
        self.refresh_row(job)

    def cancel_selected(self):
        selected = set(self.table.selection())
        for job in self.downloads.jobs:
            if job.id in selected:
                self.downloads.cancel(job)

    def cancel(self):
        self.downloads.cancel_all()

    def poll(self):
        if not self.lite:
            self.home.poll()
            if self.notebook.select() == str(self.home.frame):
                active = [job for group in (self.downloads, self.analysis.queue)
                          for job in group.jobs if job.state in ("pending", "running")]
                self.home.activity.set(f"処理中・待機中 {len(active)} 件　{active[0].progress[:32]}" if active else "")
        self.analysis_history.poll()
        self.analysis.poll()
        if not self.lite:
            self.search.poll()
            self.research.poll()
            self.youtube.poll()
        self.library.poll()
        self.downloads.poll(self.handle_event)
        self.finish_queue_removals()
        for job in self.downloads.jobs:
            self.refresh_row(job)
        counts = {state: sum(j.state == state for j in self.downloads.jobs)
                  for state in ("pending", "running", "done", "skipped", "error", "cancelled")}
        self.status.set(f"待機 {counts['pending']} / 実行中 {counts['running']} / "
                        f"完了 {counts['done']} / 取得済み {counts['skipped']} / "
                        f"失敗 {counts['error']} / 停止 {counts['cancelled']}")
        if self.closing and not self.downloads.busy and not self.analysis.queue.busy:
            self.root.destroy()
        else:
            self.root.after(150, self.poll)

    def close_from_keyboard(self, event):
        if not self.closing:
            self.close()
        return "break"

    def close(self):
        from tkinter import messagebox
        if self.manual and self.manual.window.winfo_exists() and not self.manual.close():
            return
        if self.downloads.busy or self.analysis.queue.busy:
            if not messagebox.askyesno("終了", "実行中の処理を停止して終了しますか？"):
                return
            self.closing = True
            self.start_button.configure(state="disabled")
            self.cancel()
            self.analysis.submit_button.configure(state="disabled")
            self.analysis.queue.cancel_all()
        else:
            self.root.destroy()


def main(*, lite=False):
    mp.freeze_support()
    parser = argparse.ArgumentParser(description="ClipDL Studio")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--smoke-analysis-device", choices=("cpu", "cuda", "auto"), default="cpu", help=argparse.SUPPRESS)
    parser.add_argument("--smoke-analysis", help=argparse.SUPPRESS)
    parser.add_argument("--smoke-search", help=argparse.SUPPRESS)
    parser.add_argument("--smoke-player", help=argparse.SUPPRESS)
    parser.add_argument("--smoke-download", help=argparse.SUPPRESS)
    parser.add_argument("--smoke-directory", help=argparse.SUPPRESS)
    parser.add_argument('--english', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if lite and args.smoke_search:
        parser.error('Lite版では検索を利用できません。')
    if args.smoke_player:
        from clip_downloader.player import smoke_player
        sys.exit(0 if smoke_player(args.smoke_player, lite=lite, english=args.english) else 1)
    if args.check:
        print(json.dumps(check_environment(), ensure_ascii=False, indent=2))
        return
    configure_windows_dpi()
    import tkinter as tk
    root = tk.Tk()
    app = Application(root, lite=lite, english=args.english)
    from clip_downloader.usage_notice import NOTICE_VERSION
    if (not any((args.smoke, args.smoke_download, args.smoke_search, args.smoke_analysis))
            and app.usage_notice_version != NOTICE_VERSION):
        root.after_idle(app.show_usage_notice)
    smoke_ok = []
    if args.smoke_download:
        if not args.smoke_directory:
            parser.error("--smoke-directory is required")
        app.url_text.insert("1.0", args.smoke_download)
        app.directory.set(args.smoke_directory)
        app.start()

        def check_finished():
            if not app.downloads.busy:
                smoke_ok.append(bool(app.downloads.jobs) and all(
                    job.state in ("done", "skipped") for job in app.downloads.jobs))
                root.destroy()
            else:
                root.after(100, check_finished)
        root.after(100, check_finished)
    if args.smoke_analysis:
        import time
        deadline = time.monotonic() + 180
        app.analysis.open({"output": args.smoke_analysis})
        app.analysis.model.set("tiny")
        app.analysis.device.set(args.smoke_analysis_device)
        app.analysis.partial.set(True)
        app.analysis.start.set("1")
        app.analysis.end.set("9")
        app.analysis.save_settings = lambda: None
        app.analysis.submit()

        def check_analysis():
            if not app.analysis.queue.busy:
                smoke_ok.append(bool(app.analysis.queue.jobs) and all(
                    job.state == "done" and job.terminal["result"]["subtitle_count"] > 0
                    for job in app.analysis.queue.jobs))
                root.destroy()
            elif time.monotonic() > deadline:
                app.closing = True
                app.analysis.queue.cancel_all()
            else:
                root.after(100, check_analysis)
        root.after(100, check_analysis)
    if args.smoke_search:
        import time
        deadline = time.monotonic() + 60
        app.notebook.select(app.search.frame)
        app.search.query.set(args.smoke_search)
        app.search.start()

        def check_search():
            if app.search.rows and app.search.images:
                smoke_ok.append(True)
                root.destroy()
            elif (not app.search.busy and not app.search.rows) or time.monotonic() > deadline:
                root.destroy()
            else:
                root.after(100, check_search)
        root.after(100, check_search)
    if args.smoke:
        root.after(800, root.destroy)
    root.mainloop()
    if args.smoke_download or args.smoke_search or args.smoke_analysis:
        sys.exit(0 if smoke_ok and smoke_ok[0] else 1)


if __name__ == "__main__":
    main()
