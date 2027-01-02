"""Read-only YouTube likes and playlists in the desktop application."""

import queue
import re
import threading
import webbrowser
from datetime import datetime
from tkinter import Menu, StringVar, filedialog, ttk
from tkinter.scrolledtext import ScrolledText
from urllib.parse import urlencode

from clip_downloader.search import SearchResult
from clip_downloader.sources import SourceDialog
from clip_downloader.video_menu import VideoContextMenu
from clip_downloader.youtube_account import YouTubeAccount, read_client, remove_token
from clip_downloader.youtube_analytics import (
    analytics_account,
    analytics_file,
    report_text,
    retention,
)

VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}\Z")


def video_rows(items, playlist=False, likes=False):
    rows = []
    for item in items:
        playlist_item = playlist or (likes and "videoId" in item.get("contentDetails", {}))
        video_id = item.get("contentDetails", {}).get("videoId") if playlist_item else item.get("id")
        if not isinstance(video_id, str) or not VIDEO_ID.fullmatch(video_id):
            continue
        snippet = item.get("snippet") or {}
        row = (video_id, snippet.get("title") or "（タイトル不明）",
               snippet.get("videoOwnerChannelTitle") or snippet.get("channelTitle") or "")
        if likes:
            added = "—"
            if playlist_item and snippet.get("publishedAt"):
                try:
                    added = datetime.fromisoformat(snippet["publishedAt"]).astimezone().strftime("%Y/%m/%d %H:%M")
                except (ValueError, TypeError, OverflowError, OSError):
                    pass
            row += (added,)
        rows.append(row)
    return rows


class YouTubeTab:
    def __init__(self, notebook, saved_path, save_settings, add_urls, queue_urls=None):
        self.frame = ttk.Frame(notebook, padding=18)
        notebook.add(self.frame, text="YouTube連携")
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(3, weight=1)
        self.client_file = StringVar(value=saved_path)
        self.status = StringVar(value="OAuth JSONを選び、Googleアカウントに接続してください。")
        self.account_name = StringVar(value="未接続")
        self.save_settings = save_settings
        self.add_urls = add_urls
        self.queue_urls = queue_urls
        self.source_dialog = None
        self.account = None
        self.results = queue.SimpleQueue()
        self.busy = False
        self.closed = False
        self.pages = {"likes": None, "playlists": None, "items": None}
        self.playlist_rows = {}
        self.selected_playlist = None

        config = ttk.Frame(self.frame)
        config.grid(row=0, column=0, sticky="ew")
        config.columnconfigure(1, weight=1)
        ttk.Label(config, text="OAuth JSON").grid(row=0, column=0, padx=(0, 8))
        ttk.Entry(config, textvariable=self.client_file, state="readonly").grid(
            row=0, column=1, sticky="ew")
        self.choose_button = ttk.Button(config, text="選択…", command=self.choose_client)
        self.choose_button.grid(row=0, column=2, padx=8)
        actions = ttk.Frame(self.frame)
        actions.grid(row=1, column=0, sticky="ew", pady=(12, 8))
        ttk.Label(actions, textvariable=self.account_name).pack(side="left")
        self.connect_button = ttk.Button(actions, text="アカウントを選んで接続", command=self.connect)
        self.connect_button.pack(side="left", padx=(12, 0))
        self.refresh_button = ttk.Button(actions, text="更新", command=self.refresh)
        self.refresh_button.pack(side="left", padx=12)
        ttk.Button(actions, text="接続解除", command=self.disconnect).pack(side="left")
        ttk.Label(self.frame, textvariable=self.status, wraplength=850).grid(
            row=2, column=0, sticky="w", pady=(0, 8))

        sections = ttk.Notebook(self.frame)
        sections.grid(row=3, column=0, sticky="nsew")
        likes_frame = ttk.Frame(sections, padding=8)
        lists_frame = ttk.Frame(sections, padding=8)
        sections.add(likes_frame, text="高評価")
        sections.add(lists_frame, text="再生リスト")
        analysis = ttk.Frame(sections, padding=8)
        sections.add(analysis, text="視聴者維持率")
        toolbar = ttk.Frame(analysis)
        toolbar.pack(fill="x")
        ttk.Button(toolbar, text="分析用に接続", command=self.connect_analysis).pack(side="left")
        ttk.Button(toolbar, text="分析用の接続を解除", command=self.disconnect_analysis).pack(side="left", padx=8)
        ttk.Label(analysis, text="チャンネル所有者として接続し、自分の動画URLまたは動画IDを入力してください。").pack(anchor="w",pady=6)
        entry = ttk.Frame(analysis)
        entry.pack(fill="x")
        self.analysis_video = StringVar()
        ttk.Entry(entry, textvariable=self.analysis_video).pack(side="left",fill="x",expand=True)
        ttk.Button(entry, text="維持率を取得", command=self.fetch_analysis).pack(side="left",padx=6)
        self.analysis_text = ScrolledText(analysis, height=12, width=50, state="disabled",wrap="word")
        self.analysis_text.pack(fill="both",expand=True,pady=8)
        likes_frame.columnconfigure(0, weight=1)
        likes_frame.rowconfigure(0, weight=1)
        self.likes_table = self.make_table(likes_frame, ("タイトル", "チャンネル", "高評価に追加した日時"))
        self.likes_table.grid(row=0, column=0, sticky="nsew")
        self.make_scroll(likes_frame, self.likes_table, 0)
        like_actions = ttk.Frame(likes_frame)
        like_actions.grid(row=1, column=0, sticky="ew", pady=8)
        ttk.Button(like_actions, text="選択動画をDL欄へ追加",
                   command=lambda: self.add_selected(self.likes_table)).pack(side="left")
        ttk.Button(like_actions, text="YouTubeで開く",
                   command=lambda: self.open_selected(self.likes_table)).pack(side="left", padx=8)
        self.more_likes = ttk.Button(like_actions, text="さらに表示",
                                     command=lambda: self.more("likes"))
        self.more_likes.pack(side="right")

        lists_frame.columnconfigure(0, weight=1)
        lists_frame.rowconfigure(2, weight=1)
        self.playlists_table = self.make_table(lists_frame, ("再生リスト", "動画数"))
        self.playlists_table.grid(row=0, column=0, sticky="ew")
        self.playlists_table.configure(height=4)
        self.make_scroll(lists_frame, self.playlists_table, 0)
        self.playlists_table.bind("<<TreeviewSelect>>", self.playlist_selected)
        self.playlist_menu = Menu(self.playlists_table, tearoff=False)
        self.playlist_menu.add_command(label="YouTubeで再生リストを開く", command=self.open_playlist)
        self.playlists_table.bind("<Button-3>", self.popup_playlist)
        self.more_playlists = ttk.Button(lists_frame, text="再生リストをさらに表示",
                                         command=lambda: self.more("playlists"))
        self.more_playlists.grid(row=1, column=0, sticky="e", pady=5)
        self.items_table = self.make_table(lists_frame, ("タイトル", "チャンネル"))
        self.items_table.grid(row=2, column=0, sticky="nsew")
        self.make_scroll(lists_frame, self.items_table, 2)
        for table in (self.likes_table, self.items_table):
            VideoContextMenu(table, lambda t=table: self.queue_urls(self.selected_urls(t)),
                             lambda t=table: self.add_selected(t), lambda t=table: self.show_sources(t),
                             lambda t=table: self.open_selected(t), queue_enabled=queue_urls is not None)
        item_actions = ttk.Frame(lists_frame)
        item_actions.grid(row=3, column=0, sticky="ew", pady=8)
        ttk.Button(item_actions, text="選択動画をDL欄へ追加",
                   command=lambda: self.add_selected(self.items_table)).pack(side="left")
        ttk.Button(item_actions, text="YouTubeで開く",
                   command=lambda: self.open_selected(self.items_table)).pack(side="left", padx=8)
        self.more_items = ttk.Button(item_actions, text="動画をさらに表示",
                                     command=lambda: self.more("items"))
        self.more_items.pack(side="right")
        ttk.Label(self.frame, text="視聴履歴・後で見るはYouTube公式APIから取得できません。",
                  wraplength=850).grid(row=4, column=0, sticky="w")
        self.frame.bind("<Destroy>", self.destroyed)
        self.update_buttons()
        if saved_path:
            self.refresh()

    @staticmethod
    def make_table(parent, labels):
        columns = ("name", "detail", "added")[:len(labels)]
        table = ttk.Treeview(parent, columns=columns, show="headings",
                             selectmode="extended", height=10)
        for key, label, width in zip(columns, labels, (500, 220, 220)):
            table.heading(key, text=label)
            table.column(key, width=width, minwidth=100)
        return table

    @staticmethod
    def make_scroll(parent, table, row):
        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=scrollbar.set)
        scrollbar.grid(row=row, column=1, sticky="ns")

    def destroyed(self, event):
        if event.widget == self.frame:
            self.closed = True

    def choose_client(self):
        if self.busy:
            return
        path = filedialog.askopenfilename(parent=self.frame, title="Google OAuth JSONを選択",
                                          filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            read_client(path)
        except (OSError, ValueError) as error:
            self.status.set(str(error))
            return
        self.client_file.set(path)
        self.account = None
        self.account_name.set("未接続")
        self.clear_tables()
        self.save_settings()
        self.status.set("OAuth JSONを設定しました。アカウントを選んで接続してください。")
        self.update_buttons()

    def run(self, kind, work):
        if self.busy or self.closed:
            return
        self.busy = True
        self.update_buttons()
        self.status.set("YouTubeから読み込み中…" if kind not in ("connect","analytics_connect") else
                        "ブラウザでGoogleアカウントを選び、アクセスを許可してください。")

        def worker():
            try:
                self.results.put((kind, work(), None))
            except (OSError, ValueError, TimeoutError, KeyError, TypeError) as error:
                self.results.put((kind, None, str(error)))
        threading.Thread(target=worker, daemon=True).start()

    def display_analysis(self, text):
        self.analysis_text.configure(state="normal")
        self.analysis_text.delete("1.0", "end")
        self.analysis_text.insert("1.0", text)
        self.analysis_text.configure(state="disabled")

    def connect_analysis(self):
        path = self.client_file.get()
        if not path:
            self.status.set("先にOAuth JSONを選んでください。")
            return
        self.run("analytics_connect", lambda: analytics_account(path, True).channel())

    def disconnect_analysis(self):
        if self.busy:
            return
        try:
            analytics_file().unlink(missing_ok=True)
        except OSError:
            self.status.set("分析用の接続情報を削除できませんでした。")
            return
        self.display_analysis("")
        self.status.set("このPCの分析用接続を解除しました。")

    def fetch_analysis(self):
        if self.busy:
            return
        path = self.client_file.get()
        video = self.analysis_video.get()
        if not path or not video.strip():
            self.status.set("OAuth JSONと動画URLまたは動画IDを確認してください。")
            return
        self.display_analysis("")
        self.run("analytics", lambda: report_text(retention(analytics_account(path),video)))

    def connect(self):
        path = self.client_file.get()
        if not path:
            self.status.set("先にGoogle Cloudのデスクトップアプリ用OAuth JSONを選んでください。")
            return

        def work():
            account = YouTubeAccount(read_client(path))
            account.connect()
            return account, account.channel(), account.likes(), account.playlists()
        self.run("connect", work)

    def refresh(self):
        path = self.client_file.get()
        if not path:
            return

        def work():
            account = YouTubeAccount(read_client(path))
            if not account.token:
                raise ValueError("未接続です。『アカウントを選んで接続』を押してください。")
            return account, account.channel(), account.likes(), account.playlists()
        self.run("refresh", work)

    def disconnect(self):
        if self.busy:
            return
        try:
            remove_token()
        except OSError as error:
            self.status.set(f"接続情報を削除できませんでした: {error}")
            return
        self.account = None
        self.account_name.set("未接続")
        self.clear_tables()
        self.status.set("このPCのYouTube接続情報を削除しました。")
        self.update_buttons()

    def clear_tables(self):
        for table in (self.likes_table, self.playlists_table, self.items_table):
            table.delete(*table.get_children())
        self.playlist_rows.clear()
        self.selected_playlist = None
        self.pages = {"likes": None, "playlists": None, "items": None}

    def playlist_selected(self, _event=None):
        selected = self.playlists_table.selection()
        if self.busy or len(selected) != 1 or selected[0] not in self.playlist_rows:
            return
        playlist_id = selected[0]
        if playlist_id == self.selected_playlist:
            return
        self.selected_playlist = playlist_id
        self.items_table.delete(*self.items_table.get_children())
        self.pages["items"] = None
        self.run("items", lambda: self.account.playlist_items(playlist_id))

    def more(self, kind):
        page = self.pages[kind]
        if self.busy or not self.account or not page:
            return
        if kind == "likes":
            self.run("more_likes", lambda: self.account.likes(page))
        elif kind == "playlists":
            self.run("more_playlists", lambda: self.account.playlists(page))
        elif self.selected_playlist:
            playlist_id = self.selected_playlist
            self.run("more_items", lambda: self.account.playlist_items(playlist_id, page))

    def append_videos(self, table, response, playlist=False):
        count = 0
        for video_id, *values in video_rows(response.get("items", []), playlist, likes=table is self.likes_table):
            if table.exists(video_id):
                continue
            table.insert("", "end", iid=video_id, values=values)
            count += 1
        return count

    def append_playlists(self, response):
        count = 0
        for item in response.get("items", []):
            playlist_id = item.get("id")
            if not isinstance(playlist_id, str) or self.playlists_table.exists(playlist_id):
                continue
            title = (item.get("snippet") or {}).get("title") or "（タイトル不明）"
            total = (item.get("contentDetails") or {}).get("itemCount", 0)
            self.playlists_table.insert("", "end", iid=playlist_id, values=(title, total))
            self.playlist_rows[playlist_id] = title
            count += 1
        return count

    def poll(self):
        if self.closed:
            return
        try:
            kind, value, error = self.results.get_nowait()
        except queue.Empty:
            return
        self.busy = False
        if error:
            self.status.set(f"読み込みに失敗しました: {error[:250]}")
        elif kind == "analytics_connect":
            self.display_analysis("")
            self.status.set(f"分析用の接続先　{value}")
        elif kind == "analytics":
            self.display_analysis(value)
            self.status.set("分析結果を確認してください。")
        elif kind in ("connect", "refresh"):
            self.account, name, likes, playlists = value
            self.account_name.set(f"接続先: {name}")
            self.clear_tables()
            likes_count = self.append_videos(self.likes_table, likes)
            lists_count = self.append_playlists(playlists)
            self.pages["likes"] = likes.get("nextPageToken")
            self.pages["playlists"] = playlists.get("nextPageToken")
            self.status.set(f"高評価 {likes_count}件、再生リスト {lists_count}件を表示中。")
        else:
            category = kind.removeprefix("more_")
            if category == "likes":
                count = self.append_videos(self.likes_table, value)
            elif category == "playlists":
                count = self.append_playlists(value)
            else:
                count = self.append_videos(self.items_table, value, playlist=True)
            self.pages[category] = value.get("nextPageToken")
            self.status.set(f"{count}件を表示しました。")
        self.update_buttons()

    def update_buttons(self):
        self.choose_button.configure(state="disabled" if self.busy else "normal")
        self.connect_button.configure(state="disabled" if self.busy else "normal")
        self.refresh_button.configure(state="normal" if self.account and not self.busy else "disabled")
        for kind, button in (("likes", self.more_likes), ("playlists", self.more_playlists),
                             ("items", self.more_items)):
            button.configure(state="normal" if self.account and self.pages[kind] and not self.busy
                             else "disabled")

    def popup_playlist(self, event):
        table = self.playlists_table
        row = table.identify_row(event.y)
        if not row or table.identify_region(event.x, event.y) not in ("tree", "cell"):
            return
        table.selection_set(row)
        table.focus(row)
        try:
            self.playlist_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.playlist_menu.grab_release()
        return "break"

    def open_playlist(self):
        selected = self.playlists_table.selection()
        if len(selected) == 1 and selected[0] in self.playlist_rows:
            webbrowser.open("https://www.youtube.com/playlist?" + urlencode({"list": selected[0]}))

    def show_sources(self, table):
        selected = table.selection()
        if len(selected) != 1 or not VIDEO_ID.fullmatch(selected[0]):
            return
        video_id = selected[0]
        if self.source_dialog and not self.source_dialog.closed:
            if self.source_dialog.video.id == video_id:
                self.source_dialog.window.lift()
                return
            self.source_dialog.window.destroy()
        video = SearchResult(video_id, table.set(video_id, "name"), table.set(video_id, "detail"), None)
        self.source_dialog = SourceDialog(self.frame, video, self.add_urls, self.queue_urls)

    @staticmethod
    def selected_urls(table):
        return [f"https://www.youtube.com/watch?v={item}" for item in table.selection()
                if VIDEO_ID.fullmatch(item)]

    def add_selected(self, table):
        urls = self.selected_urls(table)
        if urls:
            self.add_urls(urls)

    @staticmethod
    def open_selected(table):
        selected = table.selection()
        if len(selected) == 1 and VIDEO_ID.fullmatch(selected[0]):
            webbrowser.open(f"https://www.youtube.com/watch?v={selected[0]}")
