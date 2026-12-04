"""Analysis tab; native UI stays responsive while the worker owns Whisper."""
import os
from datetime import datetime
from pathlib import Path
from tkinter import BooleanVar, StringVar, Text, filedialog, messagebox, ttk

from clip_downloader.analysis import (
    DEFAULT_CORRECTIONS,
    MODELS,
    AnalysisRequest,
    analysis_worker,
    parse_corrections,
)
from clip_downloader.download import parse_time
from clip_downloader.jobs import DownloadQueue


class AnalysisPanel:
    def __init__(self, notebook, saved, save_settings):
        self.notebook = notebook
        self.save_settings = save_settings
        self.saved = saved if isinstance(saved, dict) else {}
        self.queue = DownloadQueue(limit=1, worker_target=analysis_worker)
        self.reset_jobs = set()
        self.source = {}
        self.auto_index = BooleanVar(value=self.saved.get("auto_index", True))
        self.auto_indexed = set()
        self.frame = ttk.Frame(notebook, padding=18)
        notebook.add(self.frame, text="文字起こし・解析")
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(6, weight=1)
        self.path = StringVar()
        self.partial = BooleanVar()
        self.start = StringVar(value="00:00:00")
        self.end = StringVar(value="00:00:30")
        self.model = StringVar(value=self.saved.get("model", "large-v3"))
        self.mode = StringVar(value=self.saved.get("mode", "precise"))
        if self.mode.get() not in ("precise", "index"):
            self.mode.set("precise")
        self.prepare_playback = BooleanVar(value=self.saved.get("prepare_playback", False))
        self.device = StringVar(value=self.saved.get("device", "auto"))
        if self.model.get() not in MODELS:
            self.model.set("large-v3")
        if self.device.get() not in ("auto", "cuda", "cpu"):
            self.device.set("auto")
        self.status = StringVar(value="MP4を選び、全編または指定範囲を解析します。話者分離は行いません。")
        line = ttk.Frame(self.frame)
        line.grid(row=0, column=0, sticky="ew")
        line.columnconfigure(0, weight=1)
        ttk.Entry(line, textvariable=self.path, state="readonly").grid(row=0, column=0, sticky="ew")
        ttk.Button(line, text="MP4を選択", command=self.browse).grid(row=0, column=1, padx=8)
        times = ttk.Frame(self.frame)
        times.grid(row=1, column=0, sticky="w", pady=10)
        self.partial_button = ttk.Checkbutton(times, text="指定範囲のみ", variable=self.partial,
                                              command=self.update_range)
        self.partial_button.pack(side="left")
        self.time_entries = []
        for label, var in (("開始", self.start), ("終了", self.end)):
            ttk.Label(times, text=label).pack(side="left", padx=8)
            entry = ttk.Entry(times, textvariable=var, width=14)
            entry.pack(side="left")
            self.time_entries.append(entry)
        ttk.Label(times, text="ファイル先頭からの時:分:秒").pack(side="left", padx=8)
        options = ttk.Frame(self.frame)
        options.grid(row=2, column=0, sticky="w", pady=8)
        ttk.Radiobutton(options, text="通常・高精度", variable=self.mode, value="precise", command=self.update_mode).pack(side="left")
        ttk.Radiobutton(options, text="索引用（base・全編）", variable=self.mode, value="index", command=self.update_mode).pack(side="left", padx=8)
        for label, var, values in (("Whisper", self.model, MODELS),
                                   ("実行先", self.device, ("auto", "cuda", "cpu"))):
            ttk.Label(options, text=label).pack(side="left", padx=(0, 8))
            picker = ttk.Combobox(options, textvariable=var, values=values, state="readonly", width=12)
            picker.pack(side="left", padx=(0, 12))
            if var is self.model:
                self.model_picker = picker
        ttk.Label(options, text="auto: GPU環境がなければCPU").pack(side="left")
        dictionaries = ttk.Frame(self.frame)
        dictionaries.grid(row=3, column=0, sticky="ew", pady=8)
        dictionaries.columnconfigure((0, 1), weight=1)
        ttk.Label(dictionaries, text="認識のヒント（1行1語）").grid(row=0, column=0, sticky="w")
        ttk.Label(dictionaries, text="認識後の補正（置換前 => 置換後）").grid(row=0, column=1, sticky="w")
        self.hotwords = Text(dictionaries, height=4, width=30)
        self.corrections = Text(dictionaries, height=4, width=30)
        self.hotwords.grid(row=1, column=0, sticky="ew", padx=(0, 8))
        self.corrections.grid(row=1, column=1, sticky="ew")
        self.hotwords.insert("1.0", "\n".join(self.saved.get("hotwords", [])))
        self.corrections.insert("1.0", "\n".join(f"{a} => {b}" for a, b in
                                                self.saved.get("corrections", DEFAULT_CORRECTIONS).items()))
        playback_options = ttk.Frame(self.frame)
        playback_options.grid(row=4, column=0, sticky="ew", pady=8)
        ttk.Checkbutton(playback_options, text="DL完了後に自動で索引字幕を作成（再生と並行）",
                        variable=self.auto_index, command=self.save_auto_index).pack(anchor="w")
        ttk.Checkbutton(playback_options, text="Studio用AAC動画も作成する（元動画に近い追加容量が必要／再生に問題がある場合のみ）",
                        variable=self.prepare_playback).pack(anchor="w")
        actions = ttk.Frame(self.frame)
        actions.grid(row=5, column=0, sticky="ew", pady=8)
        self.save_button = ttk.Button(actions, text="設定を保存", command=self.save_configuration)
        self.save_button.pack(side="left", padx=(0, 8))
        self.submit_button = ttk.Button(actions, text="解析キューに追加", command=self.submit)
        self.submit_button.pack(side="left")
        ttk.Button(actions, text="字幕から候補を探す", command=self.open_candidates).pack(side="left", padx=8)
        ttk.Button(actions, text="選択を停止", command=self.cancel_selected).pack(side="left", padx=8)
        ttk.Button(actions, text="元動画を再生", command=self.play_source).pack(side="right", padx=8)
        ttk.Button(actions, text="結果フォルダ", command=self.open_result).pack(side="right")
        ttk.Button(actions, text="全キューを削除・リセット", command=self.reset_queue).pack(side="left", padx=8)
        table_frame = ttk.Frame(self.frame)
        table_frame.grid(row=6, column=0, sticky="nsew")
        self.table = ttk.Treeview(table_frame, columns=("video", "range", "status", "elapsed", "completed"), show="headings")
        for key, label, width in (("video", "動画", 220), ("range", "範囲（秒）", 95),
                                   ("status", "進捗", 235), ("elapsed", "解析時間", 95),
                                   ("completed", "完了日時（作成日時）", 165)):
            self.table.heading(key, text=label)
            self.table.column(key, width=width, minwidth=width if key in ("elapsed", "completed") else 70)
        scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        horizontal = ttk.Scrollbar(table_frame, orient="horizontal", command=self.table.xview)
        self.table.configure(yscrollcommand=scroll.set, xscrollcommand=horizontal.set)
        horizontal.pack(side="bottom", fill="x")
        scroll.pack(side="right", fill="y")
        self.table.pack(fill="both", expand=True)
        self.table.bind("<Double-Button-1>", lambda _: self.open_result())
        ttk.Label(self.frame, textvariable=self.status, wraplength=850).grid(row=7, column=0, sticky="w", pady=8)
        self.update_mode()

    def save_auto_index(self):
        previous = self.saved.get("auto_index", True)
        if not self.persist_configuration(dict(self.saved, auto_index=self.auto_index.get())):
            self.auto_index.set(previous)
            self.status.set("自動索引の設定を保存できませんでした。")

    def enqueue_download_index(self, record):
        """Queue new downloads without changing the selected tab or manual form."""
        if not self.auto_index.get():
            return False
        path = Path(record["output"]).resolve()
        stat = path.stat()
        key = (str(path), stat.st_size, stat.st_mtime_ns)
        if key in self.auto_indexed:
            return False
        if any(Path(job.request.url).resolve() == path and job.request.mode == "index"
               and job.state in ("pending", "running", "done") for job in self.queue.jobs):
            return False
        request = AnalysisRequest(str(path), model="base", device=self.saved.get("device", "auto"),
                                  hotwords=tuple(self.saved.get("hotwords", [])),
                                  corrections=dict(self.saved.get("corrections", DEFAULT_CORRECTIONS)),
                                  source=dict(record), mode="index", prepare_playback=False)
        job = self.queue.add(request)
        self.auto_indexed.add(key)
        self.table.insert("", "end", iid=job.id)
        self.refresh(job)
        self.status.set("DL済み動画の索引をバックグラウンドで作成します。元動画は再生できます。")
        # The regular poll starts one worker at a time, after this DL callback returns.
        return True

    def play_source(self):
        selected = set(self.table.selection())
        job = next((job for job in self.queue.jobs if job.id in selected), None)
        if not job:
            self.status.set("再生する解析の行を選択してください。処理中でも再生できます。")
            return
        try:
            path = Path(job.request.url)
            if not path.is_file():
                raise FileNotFoundError("元動画が見つかりません。")
            os.startfile(str(path))
        except OSError as error:
            self.status.set(f"再生できません: {error}")

    def bind_result_menu(self, show_menu):
        def popup(event):
            if self.table.identify_region(event.x, event.y) not in ('tree', 'cell'):
                return
            iid = self.table.identify_row(event.y)
            job = next((job for job in self.queue.jobs if job.id == iid), None)
            if not job or job.state != 'done':
                return
            output = (job.terminal or {}).get('result', {}).get('output')
            if not output:
                return
            self.table.selection_set(iid)
            self.table.focus(iid)
            self.table.focus_set()
            return show_menu(event, output, self.status)
        self.table.bind('<Button-3>', popup)

    def open(self, record):
        self.source = dict(record)
        self.path.set(record["output"])
        self.partial.set(False)
        self.update_range()
        self.notebook.select(self.frame)

    def browse(self):
        path = filedialog.askopenfilename(parent=self.frame, filetypes=[("MP4", "*.mp4")])
        if path:
            self.open({"output": path})

    def update_range(self):
        if self.mode.get() == "index":
            self.partial.set(False)
        self.partial_button.configure(state="disabled" if self.mode.get() == "index" else "normal")
        for entry in self.time_entries:
            entry.configure(state="normal" if self.partial.get() else "disabled")

    def update_mode(self):
        indexing = self.mode.get() == 'index'
        if indexing:
            self.model.set('base')
            self.partial.set(False)
            self.status.set('索引用：全編をbaseモデルで文字起こしします。完了後「字幕から候補を探す」で区間を選べます。')
        self.model_picker.configure(state='disabled' if indexing else 'readonly')
        self.update_range()

    def open_candidates(self, row=None):
        from clip_downloader.analysis_candidates import CandidateDialog
        if row is None:
            selected = set(self.table.selection())
            job = next((job for job in self.queue.jobs if job.id in selected and job.state == 'done'), None)
            path = ((job.terminal or {}).get('result', {}).get('output') if job else None)
            if not path:
                self.status.set('完了した解析を選んでください。解析履歴の右クリックからも開けます。')
                return
        else:
            path = row['path']
        try:
            self.candidates = CandidateDialog(self.frame, path, self.refine_range)
        except (OSError, ValueError, KeyError, TypeError) as error:
            messagebox.showerror('字幕を開けません', str(error), parent=self.frame)

    def refine_range(self, data, start, end):
        source = Path(data['source_file'])
        stat = source.stat()
        if (stat.st_size, stat.st_mtime_ns) != (data['source_size'], data['source_mtime_ns']):
            raise ValueError('元動画が変更されています。再解析前にファイルを確認してください。')
        self.open(dict(data.get('source_metadata', {}), output=str(source)))
        self.source['index_analysis_id'] = data['id']
        self.mode.set('precise')
        self.model.set('large-v3')
        self.update_mode()
        self.partial.set(True)
        self.start.set(str(round(start, 1)))
        self.end.set(str(round(end, 1)))
        self.update_range()
        return self.submit()

    def read_configuration(self):
        if self.model.get() not in MODELS or self.device.get() not in ("auto", "cuda", "cpu"):
            raise ValueError("モデル・実行先を選び直してください。")
        return {"model": "base" if self.mode.get() == "index" else self.model.get(), "device": self.device.get(),
                "mode": self.mode.get(), "prepare_playback": self.prepare_playback.get(),
                "auto_index": self.auto_index.get(),
                "hotwords": list(dict.fromkeys(s.strip() for s in
                                 self.hotwords.get("1.0", "end").splitlines() if s.strip())),
                "corrections": parse_corrections(self.corrections.get("1.0", "end"))}

    def persist_configuration(self, configuration):
        previous = self.saved
        self.saved = configuration
        if self.save_settings() is False:
            self.saved = previous
            return False
        return True

    def save_configuration(self):
        try:
            configuration = self.read_configuration()
            if not self.persist_configuration(configuration):
                self.status.set("設定を保存できませんでした。ダウンロード画面のログを確認してください。")
                return
        except (ValueError, OSError) as error:
            messagebox.showerror("設定を保存できません", str(error), parent=self.frame)
            return
        self.status.set("設定を保存しました。次回起動時も使用します。追加済みの解析には影響しません。")

    def submit(self):
        try:
            configuration = self.read_configuration()
            request = AnalysisRequest(
                self.path.get(), parse_time(self.start.get()) if self.partial.get() and self.mode.get() != "index" else None,
                parse_time(self.end.get()) if self.partial.get() and self.mode.get() != "index" else None,
                configuration["model"], configuration["device"],
                tuple(configuration["hotwords"]), dict(configuration["corrections"]), dict(self.source),
                mode=configuration["mode"], prepare_playback=configuration["prepare_playback"])
            request.validate()
            if any(job.request == request and job.state in ("pending", "running") for job in self.queue.jobs):
                self.status.set("同じ解析はすでにキューにあります。")
                return
            job = self.queue.add(request)
        except (ValueError, OSError) as error:
            messagebox.showerror("解析を開始できません", str(error), parent=self.frame)
            return
        if not self.persist_configuration(configuration):
            self.status.set("解析は開始しますが、次回用の設定保存に失敗しました。ログを確認してください。")
        self.table.insert("", "end", iid=job.id)
        self.queue.launch_pending()
        self.refresh(job)
        return True

    def refresh(self, job):
        request = job.request
        interval = "全編" if request.start is None else f"{request.start:g}〜{request.end:g}"
        if request.mode == "index":
            interval = "索引・" + interval
        result = (job.terminal or {}).get("result", {}) if job.state == "done" else {}
        elapsed = result.get("elapsed_seconds")
        elapsed_text = "—"
        if elapsed is not None:
            seconds = max(0, round(elapsed))
            elapsed_text = f"{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}"
        completed_text = "—"
        completed = result.get("completed_at") or result.get("created_at")
        if completed:
            try:
                completed_text = datetime.fromisoformat(completed).astimezone().strftime("%Y-%m-%d %H:%M:%S")
            except ValueError:
                pass
        self.table.item(job.id, values=(Path(request.url).name, interval, job.progress,
                                       elapsed_text, completed_text))

    def event(self, job, event):
        if event["type"] == "folder":
            job.folder = event["path"]
        elif event["type"] == "analysis_progress":
            job.progress = event["text"]
        elif event["type"] in ("error", "log"):
            self.status.set(event["text"])
        elif event["type"] == "finished":
            if job.folder and job.process is None:
                folder = Path(job.folder).resolve()
                expected = Path(job.request.url).resolve().parent / 'analysis'
                if folder.parent == expected:
                    try:
                        (folder / 'audio.part.wav').unlink(missing_ok=True)
                    except OSError:
                        pass
            result = (job.terminal or {}).get("result", {})
            if job.state == "done":
                job.progress = f"完了 / 字幕 {result['subtitle_count']}件"
                self.status.set(f"保存しました: {result['output']}")
            else:
                self.status.set(job.progress)
        self.refresh(job)

    def remove_deleted_result(self, path):
        for job in list(self.queue.jobs):
            output = (job.terminal or {}).get('result', {}).get('output')
            if output and job.process is None and Path(output).resolve() == path:
                self.table.delete(job.id)
                self.queue.jobs.remove(job)
                self.reset_jobs.discard(job.id)

    def reset_queue(self):
        if not self.queue.jobs:
            self.status.set("解析キューは空です。")
            return
        # Keep running jobs until poll has joined their workers and cleaned temporary audio.
        self.reset_jobs.update(job.id for job in self.queue.jobs)
        for job in self.queue.jobs:
            if job.id in self.reset_jobs:
                self.queue.cancel(job)
        self.finish_queue_reset()
        if self.reset_jobs:
            self.status.set("全キューをリセット中…実行中の解析が停止するまでお待ちください。")

    def finish_queue_reset(self):
        was_resetting = bool(self.reset_jobs)
        for job in list(self.queue.jobs):
            if job.id not in self.reset_jobs or job.process is not None:
                continue
            if job.stop_thread is not None and job.stop_thread.is_alive():
                continue
            self.table.delete(job.id)
            self.queue.jobs.remove(job)
            self.reset_jobs.discard(job.id)
        if was_resetting and not self.reset_jobs:
            self.status.set("全キューを削除・リセットしました。元動画と保存済みの解析結果は残っています。")

    def poll(self):
        self.queue.poll(self.event)
        self.finish_queue_reset()
        for job in self.queue.jobs:
            self.refresh(job)

    def cancel_selected(self):
        for job in self.queue.jobs:
            if job.id in self.table.selection():
                self.queue.cancel(job)

    def open_result(self):
        selected = self.table.selection()
        job = next((j for j in self.queue.jobs if j.id in selected), None)
        if not job or not job.folder:
            self.status.set("解析の行を選択してください。結果は動画フォルダ内の analysis に残ります。")
            return
        try:
            os.startfile(job.folder)
        except OSError as error:
            messagebox.showerror("フォルダを開けません", str(error), parent=self.frame)
