"""Bounded, metadata-only research of links shared by clipping channels."""

import calendar
import queue
import re
import threading
import time
import webbrowser
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from tkinter import StringVar, messagebox, ttk

import yt_dlp

from clip_downloader.search import SearchResult, search_videos
from clip_downloader.sources import SourceDialog, fetch_video_metadata, source_candidates

PERIODS = {"直近7日": 7, "直近30日": 30, "直近90日": 90, "全期間": None}
CUSTOM_PERIOD = "期間を指定"
FETCH_ERRORS = (yt_dlp.utils.DownloadError, OSError, ValueError, RuntimeError)


@dataclass
class Evidence:
    video: SearchResult
    channel_id: str
    context: str
    views: int
    published: str


@dataclass
class SourceGroup:
    id: str
    title: str = "（タイトル未取得）"
    channel: str = ""
    evidence: dict = field(default_factory=dict)

    @property
    def url(self):
        return f"https://www.youtube.com/watch?v={self.id}"

    @property
    def channel_count(self):
        # Unknown channel identities must not inflate the distinct-channel count.
        return len({item.channel_id for item in self.evidence.values() if item.channel_id})

    @property
    def views(self):
        return sum(item.views for item in self.evidence.values())


@dataclass
class ResearchReport:
    groups: list = field(default_factory=list)
    checked: int = 0
    matched: int = 0
    failed: int = 0
    undated: int = 0
    truncated: int = 0
    stopped: bool = False
    searches: int = 0
    search_failed: int = 0
    found: int = 0
    fetched: int = 0
    cached: int = 0


class MetadataCache:
    """Reuse public metadata for 30 minutes within the running app."""

    def __init__(self):
        self.entries = {}

    def get(self, url, report):
        timestamp, info = self.entries.get(url, (0, None))
        if info is not None and time.monotonic() - timestamp < 1800:
            report.cached += 1
            return info
        report.fetched += 1
        info = fetch_video_metadata(url)
        if len(self.entries) >= 2048:
            self.entries.pop(next(iter(self.entries)))
        self.entries[url] = (time.monotonic(), info)
        return info


def parse_period_dates(start_text, end_text):
    """Accept whole months or exact days; include the entire ending month."""
    values = []
    for index, text in enumerate((start_text, end_text)):
        text = text.strip()
        try:
            if re.fullmatch(r"\d{4}-\d{2}", text):
                year, month = map(int, text.split("-"))
                day = calendar.monthrange(year, month)[1] if index else 1
                values.append(date(year, month, day))
            else:
                values.append(date.fromisoformat(text))
        except ValueError:
            raise ValueError("開始・終了を YYYY-MM または YYYY-MM-DD で入力してください。"
                             "例：2023-01 〜 2023-03") from None
    return tuple(values)


def period_bounds(days, today, start_date=None, end_date=None):
    if start_date is not None or end_date is not None:
        if type(start_date) is not date or type(end_date) is not date:
            raise ValueError("開始日と終了日を両方指定してください。")
        if start_date > end_date:
            raise ValueError("開始日は終了日以前にしてください。")
        if start_date == date.min or end_date > today:
            raise ValueError("日付は今日以前の有効な範囲で指定してください。")
        return start_date, end_date
    if days is None:
        return None, None
    return today - timedelta(days=days - 1), today


def search_plan(query, days, today, *, start_date=None, end_date=None):
    """Cover the whole period with at most seven disjoint date windows."""
    start, last = period_bounds(days, today, start_date, end_date)
    if start is None:
        return [(f"{query} 切り抜き", popularity) for popularity in (False, True)]
    days = (last - start).days + 1
    windows = min(days, 7)
    plan = []
    for index in range(windows):
        first = start + timedelta(days=days * index // windows)
        end = start + timedelta(days=days * (index + 1) // windows)
        terms = (f"{query} 切り抜き after:{first - timedelta(days=1):%Y-%m-%d}"
                 f" before:{end:%Y-%m-%d}")
        plan.extend((terms, popularity) for popularity in (False, True))
    return plan


def rank_groups(groups):
    return sorted(groups, key=lambda row: (
        -row.channel_count, -len(row.evidence), -row.views, row.id))


def research_videos(query, limit=10, days=30, *, stop=None, progress=None, today=None,
                    cache=None, start_date=None, end_date=None):
    query = query.strip()
    if not query or len(query) > 150:
        raise ValueError("キーワードを1〜150文字で入力してください。")
    if limit not in (10, 20, 50) or days not in (None, 7, 30, 90):
        raise ValueError("期間と各検索の上限を選択してください。")
    stop = stop or threading.Event()
    report = ResearchReport()
    groups = {}
    cache = cache or MetadataCache()
    today = today or datetime.now(UTC).astimezone().date()
    cutoff, last = period_bounds(days, today, start_date, end_date)
    rows = {}
    plan = search_plan(query, days, today, start_date=start_date, end_date=end_date)
    for terms, popularity in plan:
        if stop.is_set():
            break
        report.searches += 1
        if progress:
            progress(f"期間を分けて収集中 {report.searches}/{len(plan)}検索："
                     f"{'再生回数順' if popularity else '関連度順'} / 重複除外後 {len(rows)}本")
        try:
            found = search_videos(terms, limit, popularity=popularity)
        except FETCH_ERRORS:
            report.search_failed += 1
            continue
        for row in found[:limit]:
            rows.setdefault(row.id, row)
    report.found = len(rows)
    if report.searches and report.search_failed == report.searches and not stop.is_set():
        raise RuntimeError("すべての検索に失敗しました。時間をおいて再試行してください。")
    for row in rows.values():
        if stop.is_set():
            break
        report.checked += 1
        if progress:
            progress(f"説明欄を調査中 {report.checked}/{len(rows)}：{row.title[:60]}")
        try:
            info = cache.get(row.url, report)
        except FETCH_ERRORS:
            report.failed += 1
            continue
        published = info.get("upload_date") or ""
        if cutoff:
            try:
                published_date = date.fromisoformat(published)
            except (ValueError, TypeError):
                report.undated += 1
                continue
            if not cutoff <= published_date <= last:
                continue
        report.matched += 1
        candidates = source_candidates(info.get("description") or "", row.id)
        # Descriptions can contain very long recommendation lists. Bound both work and results.
        report.truncated += max(0, len(candidates) - 5)
        for candidate in candidates[:5]:
            source_id = candidate["url"].split("v=")[-1]
            group = groups.setdefault(source_id, SourceGroup(source_id))
            views = info.get("view_count")
            group.evidence[row.id] = Evidence(
                SearchResult(row.id, info.get("title") or row.title,
                             info.get("channel") or row.channel, row.duration),
                info.get("channel_id") or info.get("uploader_id") or "",
                candidate["context"],
                views if isinstance(views, int) and views >= 0 else 0,
                published)
    report.groups = rank_groups(groups.values())
    # Rank every candidate before limiting expensive title lookups, so later discoveries can win.
    for index, group in enumerate(report.groups[:50]):
        if stop.is_set():
            break
        if progress:
            progress(f"上位候補のタイトルを取得中 {index + 1}/{min(50, len(report.groups))}")
        try:
            info = cache.get(group.url, report)
            group.title = info.get("title") or group.title
            group.channel = info.get("channel") or info.get("uploader") or ""
        except FETCH_ERRORS:
            report.failed += 1
    report.stopped = stop.is_set()
    return report


class ResearchTab:
    def __init__(self, notebook, add_urls, queue_urls):
        self.add_urls, self.queue_urls = add_urls, queue_urls
        self.frame = ttk.Frame(notebook, padding=18)
        notebook.add(self.frame, text="リサーチ")
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(3, weight=2, minsize=self.frame.winfo_pixels('88p'))
        self.frame.rowconfigure(5, weight=1, minsize=self.frame.winfo_pixels('72p'))
        self.query = StringVar(value="ホロライブ")
        self.period = StringVar(value="直近30日")
        today = datetime.now(UTC).astimezone().date()
        self.start_date = StringVar(value=(today - timedelta(days=29)).isoformat())
        self.end_date = StringVar(value=today.isoformat())
        self.limit = StringVar(value="10")
        self.cache = MetadataCache()
        self.scope = StringVar()
        self.period.trace_add("write", self.update_scope)
        self.limit.trace_add("write", self.update_scope)
        self.start_date.trace_add("write", self.update_scope)
        self.end_date.trace_add("write", self.update_scope)
        self.status = StringVar(value="キーワードにメンバー名やゲーム名を加えて調査できます。")
        self.pending = queue.SimpleQueue()
        self.stop = threading.Event()
        self.busy = self.closed = False
        self.rows = {}
        self.evidence = {}
        self.source_dialog = None
        controls = ttk.Frame(self.frame)
        controls.grid(row=0, column=0, sticky="ew")
        controls.columnconfigure(0, weight=1)
        entry = ttk.Entry(controls, textvariable=self.query)
        entry.grid(row=0, column=0, sticky="ew")
        entry.bind("<Return>", lambda _: self.start())
        ttk.Combobox(controls, textvariable=self.period, values=[*PERIODS, CUSTOM_PERIOD],
                     state="readonly", width=10).grid(row=0, column=1, padx=6)
        depth = ttk.Frame(controls)
        depth.grid(row=0, column=2)
        ttk.Label(depth, text="各検索の上限").pack(side="left")
        ttk.Combobox(depth, textvariable=self.limit, values=(10, 20, 50),
                     state="readonly", width=4).pack(side="left")
        self.start_button = ttk.Button(controls, text="調査開始", command=self.start)
        self.start_button.grid(row=0, column=3, padx=6)
        self.stop_button = ttk.Button(controls, text="停止", command=self.cancel, state="disabled")
        self.stop_button.grid(row=0, column=4)
        self.date_controls = ttk.Frame(controls)
        self.date_controls.grid(row=1, column=0, columnspan=5, sticky="w", pady=(8, 0))
        ttk.Label(self.date_controls, text="開始").pack(side="left")
        ttk.Entry(self.date_controls, textvariable=self.start_date, width=12).pack(
            side="left", padx=6)
        ttk.Label(self.date_controls, text="〜 終了").pack(side="left")
        ttk.Entry(self.date_controls, textvariable=self.end_date, width=12).pack(
            side="left", padx=6)
        ttk.Label(self.date_controls, text="例：2023-01 〜 2023-03（月全体）／日付も指定可").pack(
            side="left")
        self.update_scope()
        ttk.Label(self.frame, wraplength=self.frame.winfo_pixels("560p"), textvariable=self.scope).grid(
            row=1, column=0, sticky="w", pady=8)
        actions = ttk.Frame(self.frame)
        actions.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        self.action_buttons = []
        for label, command in (("候補をDL欄へ追加", self.add_selected),
                               ("候補をDLキューへ追加", self.queue_selected),
                               ("候補をYouTubeで開く", self.open_selected)):
            button = ttk.Button(actions, text=label, command=command, state="disabled")
            button.pack(side="left", padx=(0, 8))
            self.action_buttons.append(button)
        self.table = self.make_table(3, (
            ("title", "元配信候補タイトル", 370), ("channel", "配信チャンネル", 170),
            ("channels", "切り抜きch数", 100), ("clips", "切り抜き本数", 100),
            ("views", "切り抜き再生数計", 120)))
        self.table.bind("<<TreeviewSelect>>", self.selected)
        ttk.Label(self.frame, text="根拠の切り抜き（ダブルクリックで概要欄全文とリンクを確認）").grid(
            row=4, column=0, sticky="w", pady=6)
        self.evidence_table = self.make_table(5, (
            ("title", "切り抜きタイトル", 320), ("channel", "切り抜きチャンネル", 180),
            ("date", "公開日", 90), ("context", "候補リンク前後の記載", 350)))
        self.evidence_table.bind("<Double-Button-1>", self.show_evidence)
        evidence_actions = ttk.Frame(self.frame)
        evidence_actions.grid(row=6, column=0, sticky="ew", pady=6)
        self.evidence_button = ttk.Button(evidence_actions, text="選択した切り抜きの概要欄を確認",
                                         command=self.show_evidence, state="disabled")
        self.evidence_button.pack(side="left")
        self.evidence_table.bind("<<TreeviewSelect>>", lambda _: self.evidence_button.configure(
            state="normal" if self.evidence_table.selection() else "disabled"))
        ttk.Label(self.frame, textvariable=self.status, wraplength=self.frame.winfo_pixels("560p")).grid(
            row=7, column=0, sticky="w", pady=6)
        self.frame.bind("<Destroy>", self.destroyed)

    def update_scope(self, *_):
        custom = self.period.get() == CUSTOM_PERIOD
        if custom:
            self.date_controls.grid()
        else:
            self.date_controls.grid_remove()
        try:
            days, first, last = self.selected_period()
        except ValueError as error:
            self.scope.set(str(error))
            return
        windows = min((last - first).days + 1, 7) if first is not None else (
            1 if days is None else 7)
        limit = int(self.limit.get())
        self.scope.set(
            (f"対象：{first:%Y-%m-%d} 〜 {last:%Y-%m-%d}（両日を含む）。" if custom else "") +
            f"期間全体を{windows}区間に分け、関連度順・再生回数順で検索。"
            f"各{limit}件→最大{windows * 2 * limit}本（重複除外前）。"
            "期間は切り抜きの公開日。Data API割り当ては消費せず、動画情報は30分間再利用します。"
            "宣伝・関連動画も含まれるため元配信か確認してください。")

    def selected_period(self):
        days = PERIODS.get(self.period.get())
        if self.period.get() != CUSTOM_PERIOD:
            return days, None, None
        first, last = parse_period_dates(self.start_date.get(), self.end_date.get())
        period_bounds(None, datetime.now(UTC).astimezone().date(), first, last)
        return None, first, last

    def make_table(self, row, columns):
        frame = ttk.Frame(self.frame)
        frame.grid(row=row, column=0, sticky="nsew")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        table = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings",
                             selectmode="browse", height=5)
        for key, label, width in columns:
            table.heading(key, text=label)
            table.column(key, width=width, minwidth=60)
        vertical = ttk.Scrollbar(frame, command=table.yview)
        horizontal = ttk.Scrollbar(frame, orient="horizontal", command=table.xview)
        table.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        table.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        return table

    def destroyed(self, event):
        if event.widget == self.frame:
            self.closed = True
            self.stop.set()

    def cancel(self):
        self.stop.set()
        self.stop_button.configure(state="disabled")
        self.status.set("停止中…取得中の情報を受け取ってから、集計済みの結果を表示します。")

    def start(self):
        if self.busy or self.closed:
            return
        query = self.query.get().strip()
        if not query or len(query) > 150:
            self.status.set("キーワードを1〜150文字で入力してください。")
            return
        try:
            days, first, last = self.selected_period()
        except ValueError as error:
            self.status.set(str(error))
            return
        limit = int(self.limit.get())
        self.busy = True
        self.stop = threading.Event()
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.rows.clear()
        self.table.delete(*self.table.get_children())
        self.selected()
        self.status.set(f"「{query} 切り抜き」を検索中…")

        def run():
            try:
                report = research_videos(query, limit, days, stop=self.stop,
                                         start_date=first, end_date=last,
                                         cache=self.cache,
                                         progress=lambda text: self.pending.put(("progress", text)))
                self.pending.put(("done", report))
            except FETCH_ERRORS as error:
                self.pending.put(("error", str(error)))
        threading.Thread(target=run, daemon=True).start()

    def poll(self):
        if self.closed:
            return
        for _ in range(100):
            try:
                kind, value = self.pending.get_nowait()
            except queue.Empty:
                break
            if kind == "progress":
                if not self.stop.is_set():
                    self.status.set(value)
                continue
            self.busy = False
            self.start_button.configure(state="normal")
            self.stop_button.configure(state="disabled")
            if kind == "error":
                self.status.set(f"調査に失敗しました。再試行できます：{value[:250]}")
                continue
            self.rows = {group.id: group for group in value.groups}
            for group in value.groups:
                self.table.insert("", "end", iid=group.id, values=(
                    group.url if group.title == "（タイトル未取得）" else group.title,
                    group.channel, group.channel_count, len(group.evidence),
                    f"{group.views:,}"))
            self.status.set(
                f"{'停止' if value.stopped else '完了'}：検索 {value.searches}回"
                f"（失敗{value.search_failed}）/ 収集 {value.found}本 / 調査 {value.checked}本 / "
                f"期間内 {value.matched}本 / 候補 {len(value.groups)}件 / "
                f"取得失敗 {value.failed}件 / 日付不明で除外 {value.undated}本 / "
                f"未集計リンク {value.truncated}件 / 情報取得 {value.fetched}回・再利用 {value.cached}回。"
                "切り抜きch数→本数→再生数計の順。収集範囲内のランキングです。")

    def selected(self, _event=None):
        selection = self.table.selection()
        group = self.rows.get(selection[0]) if selection else None
        for button in self.action_buttons:
            button.configure(state="normal" if group else "disabled")
        self.evidence_table.delete(*self.evidence_table.get_children())
        self.evidence_button.configure(state="disabled")
        self.evidence = group.evidence if group else {}
        for key, item in self.evidence.items():
            self.evidence_table.insert("", "end", iid=key, values=(
                item.video.title, item.video.channel, item.published, item.context))

    def selected_urls(self):
        return [self.rows[key].url for key in self.table.selection() if key in self.rows]

    def add_selected(self):
        if urls := self.selected_urls():
            self.add_urls(urls)

    def queue_selected(self):
        if urls := self.selected_urls():
            self.queue_urls(urls)

    def open_selected(self):
        if urls := self.selected_urls():
            try:
                if not webbrowser.open(urls[0]):
                    raise OSError("既定のブラウザを起動できませんでした。")
            except OSError as error:
                messagebox.showerror("動画を開けません", str(error), parent=self.frame)

    def show_evidence(self, _event=None):
        selected = self.evidence_table.selection()
        if not selected or selected[0] not in self.evidence:
            return
        if self.source_dialog and not self.source_dialog.closed:
            self.source_dialog.window.destroy()
        self.source_dialog = SourceDialog(self.frame, self.evidence[selected[0]].video,
                                          self.add_urls, self.queue_urls)
