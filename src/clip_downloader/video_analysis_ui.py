"""Video list and retention view. Tk owns widgets and image handles."""

import queue
import threading
import time
import tkinter as tk
import webbrowser
from datetime import UTC, datetime
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from PIL import ImageTk

from clip_downloader import video_analysis as data
from clip_downloader.youtube_analytics import analytics_account, analytics_file, report_text

TEAL = "#087767"
INK = "#153b40"


def clock(seconds):
    m, s = divmod(round(seconds), 60)
    return f"{m}:{s:02d}"


def count(value):
    return "—" if value is None else f"{int(value):,}"


class AnalyticsPage:
    def __init__(self, notebook, path):
        self.path = path
        self.events = queue.SimpleQueue()
        self.generation = 0
        self.request = 0
        self.lock = threading.Lock()
        self.loaded = 0
        self.loading = False
        self.rows = []
        self.images = {}
        self.selected = None
        self.report = None
        self.positions = []
        self.delay = None
        self.next_page = None
        self.frame = f = ttk.Frame(notebook, padding=14)
        f.bind("<Destroy>", self.destroyed)
        notebook.add(f, text="動画分析")
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        self.channel = ttk.Label(
            bar, text="動画分析", font=("Yu Gothic UI", 14, "bold"), foreground=INK
        )
        self.channel.pack(side="left")
        self.buttons = []
        for title, action in [
            ("再読み込み", self.refresh),
            ("分析用に接続", lambda: self.refresh(True)),
            ("分析用の接続を解除", self.disconnect),
        ]:
            button = ttk.Button(bar, text=title, command=action)
            button.pack(side="left", padx=(8, 0))
            self.buttons.append(button)
        self.status = ttk.Label(f, text="YouTube連携でOAuth JSONを設定してください。")
        self.status.pack(fill="x", pady=(4, 10))
        sides = ttk.Panedwindow(f, orient="horizontal")
        sides.pack(fill="both", expand=True)
        left = ttk.Frame(sides, padding=(0, 0, 10, 0))
        right = ttk.Frame(sides, padding=(10, 0, 0, 0))
        sides.add(left, weight=4)
        sides.add(right, weight=6)
        self.search = tk.StringVar(f)
        search = ttk.Frame(left)
        search.pack(fill="x", pady=(0, 6))
        ttk.Label(search, text="タイトル・URL").pack(side="left")
        ttk.Entry(search, textvariable=self.search, width=15).pack(
            side="left", fill="x", expand=True, padx=5
        )
        ttk.Button(search, text="クリア", width=7, command=lambda: self.search.set("")).pack(
            side="right"
        )
        self.search.trace_add("write", lambda *_: self.filter())
        style = ttk.Style(f)
        style.configure("Uploads.Treeview", rowheight=72)
        self.tree = t = ttk.Treeview(
            left, show="tree", style="Uploads.Treeview", selectmode="browse", height=6
        )
        t.column("#0", width=390, minwidth=140)
        scroll = ttk.Scrollbar(left, command=t.yview)
        t.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        t.pack(fill="both", expand=True)
        t.bind("<<TreeviewSelect>>", self.select)
        self.title = ttk.Label(
            right,
            text="投稿動画を選択してください",
            wraplength=480,
            font=("Yu Gothic UI", 12, "bold"),
            foreground=INK,
        )
        self.title.pack(fill="x")
        right.bind("<Configure>", lambda e: self.title.configure(wraplength=max(150, e.width - 24)))
        self.stats = ttk.Label(right, text="")
        self.stats.pack(fill="x", pady=(4, 8))
        cards = ttk.Frame(right)
        cards.pack(fill="x")
        self.values = []
        for i, label in enumerate(["再生回数", "平均視聴時間", "平均視聴率"]):
            cards.columnconfigure(i, weight=1, uniform="metric")
            box = tk.Frame(cards, bg="#e3f3ef", pady=5)
            box.grid(row=0, column=i, sticky="ew", padx=2)
            tk.Label(box, text=label, fg=INK, bg="#e3f3ef").pack()
            number = tk.Label(box, text="—", font=("Segoe UI", 15, "bold"), fg=TEAL, bg="#e3f3ef")
            number.pack()
            self.values.append(number)
        self.note = ttk.Label(right, text="", wraplength=505)
        self.note.pack(fill="x", pady=5)
        tabs = ttk.Notebook(right)
        tabs.pack(fill="both", expand=True)
        graph = ttk.Frame(tabs)
        discussion = ttk.Frame(tabs)
        tabs.add(graph, text="視聴者維持率")
        tabs.add(discussion, text="コメント")
        self.numbers = ScrolledText(tabs, width=38, height=8, state="disabled", wrap="word")
        tabs.add(self.numbers, text="時刻別の数値")
        self.canvas = c = tk.Canvas(graph, width=390, height=210, bg="white", highlightthickness=0)
        c.pack(fill="both", expand=True)
        c.bind("<Configure>", self.draw)
        c.bind("<Motion>", self.hover)
        c.bind("<Leave>", lambda _: c.delete("hover"))
        c.bind("<Button-1>", self.play)
        ttk.Label(
            graph,
            text="グラフの位置をクリックすると、YouTubeでその時刻から再生します。",
            wraplength=440,
        ).pack(anchor="w", pady=4)
        self.more = ttk.Button(
            discussion, text="続きを読み込む", command=self.more_comments, state="disabled"
        )
        self.more.pack(side="bottom", pady=4)
        self.comments = ScrolledText(
            discussion, width=38, height=8, state="disabled", wrap="word", padx=10, pady=8
        )
        self.comments.pack(fill="both", expand=True)
        path.trace_add("write", lambda *_: self.reset())
        f.bind("<Map>", self.show)

    def destroyed(self, event):
        if event.widget == self.frame:
            self.generation += 1
            self.request += 1
            if self.delay:
                self.frame.after_cancel(self.delay)

    @staticmethod
    def text(widget, content, append=False):
        widget.configure(state="normal")
        if not append:
            widget.delete("1.0", "end")
        widget.insert("end", content)
        widget.configure(state="disabled")

    def show(self, event=None):
        if not self.loading and self.path.get() and time.time() - self.loaded > 600:
            self.refresh()

    def reset(self):
        self.generation += 1
        self.loaded = 0
        self.rows = []
        self.images = {}
        self.client = None
        self.cid = None
        self.channel.configure(text="動画分析")
        self.tree.delete(*self.tree.get_children())
        self.clear()
        self.busy(False)
        self.status.configure(text="「分析用に接続」でチャンネルを選んでください。")

    def disconnect(self):
        if self.loading:
            return
        if not self.lock.acquire(False):
            self.status.configure(text="取得中です。完了後にもう一度解除してください。")
            return
        try:
            analytics_file().unlink(missing_ok=True)
            self.reset()
        except OSError:
            self.status.configure(text="分析用の接続を解除できませんでした。")
        finally:
            self.lock.release()

    def busy(self, value):
        self.loading = value
        for button in self.buttons:
            button.configure(state="disabled" if value else "normal")

    def refresh(self, connect=False):
        if self.loading:
            return
        path = self.path.get()
        if not path:
            self.status.configure(text="管理 → YouTube連携でOAuth JSONを選択してください。")
            return
        prev = self.selected
        force = bool(self.loaded)
        self.reset()
        if connect:
            self.search.set("")
            prev = None
        self.busy(True)
        generation = self.generation
        self.status.configure(
            text="ブラウザで分析の閲覧を許可してください。" if connect else "投稿一覧を取得中…"
        )

        def load():
            with self.lock:
                try:
                    client = analytics_account(path, connect)
                    cid, name, rows = data.uploads(client)
                    self.events.put((generation, 0, "list", (client, cid, name, rows, prev, force)))
                except (OSError, ValueError, KeyError, TypeError, IndexError, RuntimeError) as exc:
                    message = (
                        str(exc)
                        if isinstance(exc, ValueError)
                        else "投稿一覧を取得できません。接続を確認してください。"
                    )
                    self.events.put((generation, 0, "error", message))

        threading.Thread(target=load, daemon=True).start()

    def pictures(self):
        generation = self.generation
        cid = self.cid
        pending = queue.SimpleQueue()
        for row in self.rows:
            pending.put(row)

        def worker():
            while generation == self.generation:
                try:
                    row = pending.get_nowait()
                except queue.Empty:
                    return
                try:
                    image = data.thumbnail(cid, row)
                    if image:
                        self.events.put((generation, 0, "picture", (row["id"], image)))
                except (ValueError, OSError):
                    continue

        for _ in range(3):
            threading.Thread(target=worker, daemon=True).start()

    def filter(self, prefer=None, force=False):
        if not self.loaded:
            return
        items = data.matches(self.rows, self.search.get())
        self.tree.delete(*self.tree.get_children())
        for row in items:
            vid = row["id"]
            date = row["published"].astimezone().strftime("%Y/%m/%d")
            visibility = {"private": "非公開", "unlisted": "限定公開", "public": "公開"}.get(
                row["privacy"], ""
            )
            title = row["title"].replace("\n", " ")
            label = f"{title}\n{date}　{count(row['views'])} 回　{visibility}"
            self.tree.insert("", "end", iid=vid, text=label, image=self.images.get(vid, ""))
        self.status.configure(
            text=f"投稿動画　{len(items)} / {len(self.rows)} 件　・　新しい順　　{datetime.fromtimestamp(self.loaded, UTC).astimezone():%H:%M} 更新"
        )
        if not items:
            self.clear()
            self.title.configure(text="該当する投稿動画はありません")
            return
        key = prefer or self.selected
        if not key or not self.tree.exists(key):
            key = items[0]["id"]
        self.tree.selection_set(key)
        self.tree.see(key)
        self.select(force=force)

    def clear(self):
        self.request += 1
        if self.delay:
            self.frame.after_cancel(self.delay)
            self.delay = None
        self.selected = None
        self.report = None
        self.next_page = None
        self.more.configure(state="disabled")
        self.title.configure(text="投稿動画を選択してください")
        for label in [self.stats, self.note]:
            label.configure(text="")
        for label in self.values:
            label.configure(text="—")
        for widget in (self.comments, self.numbers):
            self.text(widget, "")
        self.draw()

    def select(self, event=None, force=False):
        ids = self.tree.selection()
        if not ids or self.selected == ids[0]:
            return
        self.clear()
        self.selected = ids[0]
        row = next(r for r in self.rows if r["id"] == self.selected)
        self.title.configure(text=row["title"])
        self.stats.configure(
            text=f"高評価 {count(row['likes'])}　　コメント {count(row['comments'])}"
        )
        self.values[0].configure(text=count(row["views"]))
        self.note.configure(text="分析データを取得中…")
        self.text(self.comments, "コメントを取得中…")
        self.delay = self.frame.after(240, lambda: self.details(force))

    def more_comments(self):
        if self.next_page:
            self.more.configure(state="disabled")
            self.details(False, self.next_page)

    def details(self, force, page=None):
        self.delay = None
        gen, req, vid, client, cid = (
            self.generation,
            self.request,
            self.selected,
            self.client,
            self.cid,
        )

        def load():
            with self.lock:
                if req != self.request:
                    return
                if not page:
                    try:
                        report = data.cache_report(client, cid, vid, force)
                        self.events.put((gen, req, "report", report))
                    except (
                        OSError,
                        ValueError,
                        KeyError,
                        TypeError,
                        IndexError,
                        RuntimeError,
                    ) as exc:
                        msg = (
                            str(exc)
                            if isinstance(exc, ValueError)
                            else "分析データの取得に失敗しました。"
                        )
                        self.events.put((gen, req, "failed", msg))
                if req != self.request:
                    return
                try:
                    entries, token = data.comments(cid, vid, page)
                    content = "".join(f"{date}　{name}\n{body}\n\n" for date, name, body in entries)
                    self.events.put(
                        (gen, req, "comments", (content or "コメントはありません。", token, page))
                    )
                except (OSError, ValueError, KeyError, TypeError, IndexError, RuntimeError):
                    self.events.put(
                        (
                            gen,
                            req,
                            "comments",
                            (
                                "コメントを取得できません。同じチャンネルの投稿用接続と動画のコメント設定を確認してください。",
                                page,
                                page,
                            ),
                        )
                    )

        threading.Thread(target=load, daemon=True).start()

    def poll(self):
        for _ in range(12):
            try:
                gen, req, kind, result = self.events.get_nowait()
            except queue.Empty:
                return
            if gen != self.generation or (req and req != self.request):
                continue
            if kind == "list":
                self.client, self.cid, name, self.rows, prev, force = result
                self.loaded = time.time()
                self.busy(False)
                self.channel.configure(text=name)
                self.filter(prev, force)
                self.pictures()
            elif kind == "error":
                self.busy(False)
                self.status.configure(text=result)
            elif kind == "picture":
                key, image = result
                self.images[key] = ImageTk.PhotoImage(image.resize((96, 54)), master=self.frame)
                if self.tree.exists(key):
                    self.tree.item(key, image=self.images[key])
            elif kind == "comments":
                content, self.next_page, page = result
                self.text(self.comments, content, bool(page))
                self.more.configure(state="normal" if self.next_page else "disabled")
            elif kind == "failed":
                self.note.configure(text=result)
                self.text(self.numbers, result)
            elif kind == "report":
                self.report, fetched, source = result
                if self.report["summary"]:
                    stats = self.report["summary"][0]
                    self.values[1].configure(text=clock(stats["averageViewDuration"]))
                    self.values[2].configure(text=f"{stats['averageViewPercentage']:.1f}%")
                self.note.configure(
                    text=f"{source}　{datetime.fromtimestamp(fetched, UTC).astimezone():%m/%d %H:%M}　・　分析値は反映に時間がかかります"
                )
                self.text(self.numbers, report_text(self.report))
                self.draw()

    def draw(self, event=None):
        c = self.canvas
        c.delete("all")
        self.positions = []
        w, h = c.winfo_width(), c.winfo_height()
        if w < 130 or h < 80 or not self.report:
            return
        if not self.report["points"]:
            c.create_text(
                w / 2,
                h / 2,
                text="維持率は未集計、またはデータ不足です。\n時間をおいて再読み込みしてください。",
                justify="center",
                fill="#536979",
                width=w - 24,
            )
            return
        points = self.report["points"]
        peak = max(1, max(r["audienceWatchRatio"] for r in points))

        def x(t):
            return 52 + t * (w - 76)

        def y(v):
            return 16 + (1 - v / peak) * (h - 48)

        for i in range(5):
            v = peak * i / 4
            c.create_line(x(0), y(v), x(1), y(v), fill="#dbe9e6")
            c.create_text(45, y(v), text=f"{v:.0%}", anchor="e", fill="#4b646c")
            c.create_text(
                x(i / 4), h - 15, text=clock(self.report["seconds"] * i / 4), fill="#4b646c"
            )
        for row in points:
            t, v = row["elapsedVideoTimeRatio"], row["audienceWatchRatio"]
            self.positions.append((x(t), y(v), t * self.report["seconds"], v))
        if len(points) > 1:
            c.create_line([(a, b) for a, b, _, _ in self.positions], fill=TEAL, width=3)
        else:
            a, b, *_ = self.positions[0]
            c.create_oval(a - 3, b - 3, a + 3, b + 3, fill=TEAL)

    def nearest(self, event):
        return min(self.positions, key=lambda p: abs(p[0] - event.x))

    def hover(self, event):
        if not self.positions:
            return
        c = self.canvas
        c.delete("hover")
        x, y, sec, value = self.nearest(event)
        c.create_line(x, 10, x, c.winfo_height() - 30, fill=TEAL, dash=(3, 3), tags="hover")
        c.create_oval(x - 4, y - 4, x + 4, y + 4, fill=TEAL, tags="hover")
        a = min(c.winfo_width() - 65, max(65, x))
        b = y - 21 if y > 48 else y + 21
        c.create_rectangle(a - 62, b - 14, a + 62, b + 14, fill=INK, outline="", tags="hover")
        c.create_text(a, b, text=f"{clock(sec)}   {value:.1%}", fill="white", tags="hover")

    def play(self, event):
        if self.positions:
            sec = min(int(self.nearest(event)[2]), max(0, self.report["seconds"] - 1))
            webbrowser.open(f"https://www.youtube.com/watch?v={self.selected}&t={sec}s")
