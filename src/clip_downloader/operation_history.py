"""Persistent shortcuts to previously opened local work screens."""
import json
import sqlite3
import time
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from tkinter import StringVar, ttk


class OperationStore:
    def __init__(self, path):
        self.path = Path(path)

    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path)
        db.execute("CREATE TABLE IF NOT EXISTS operations (key TEXT PRIMARY KEY, visited REAL, payload TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS projects (key TEXT PRIMARY KEY, name TEXT, pinned INTEGER DEFAULT 0)")
        return db

    def add(self, entry):
        # Only navigation data; never persist credentials or arbitrary settings.
        entry = {k: entry[k] for k in ('screen', 'title', 'path', 'subtitles', 'source_url', 'range') if k in entry}
        key = json.dumps([entry['screen'], entry.get('path'), entry.get('subtitles')], ensure_ascii=False)
        with closing(self.connect()) as db, db:
            db.execute("INSERT OR REPLACE INTO operations VALUES (?, ?, ?)",
                       (key, time.time(), json.dumps(entry, ensure_ascii=False)))
            db.execute("""DELETE FROM operations WHERE key NOT IN
                          (SELECT key FROM operations ORDER BY visited DESC LIMIT 200)
                          AND key NOT IN (SELECT key FROM projects)""")

    def projects(self):
        with closing(self.connect()) as db:
            rows = db.execute("""SELECT key, visited, payload, name, coalesce(pinned, 0)
                                 FROM operations LEFT JOIN projects USING(key)
                                 ORDER BY coalesce(pinned, 0) DESC, visited DESC""")
            return [(key, visited, entry, name, pinned)
                    for key, visited, payload, name, pinned in rows
                    if (entry := json.loads(payload)).get('path')]

    def organize(self, key, name, pinned):
        with closing(self.connect()) as db, db:
            if name or pinned:
                db.execute("INSERT OR REPLACE INTO projects VALUES (?, ?, ?)", (key, name, pinned))
            else:
                db.execute("DELETE FROM projects WHERE key=?", (key,))

    def rows(self):
        with closing(self.connect()) as db:
            return [(key, visited, json.loads(payload)) for key, visited, payload in
                    db.execute("SELECT key, visited, payload FROM operations ORDER BY visited DESC")]


class OperationHistory:
    def __init__(self, notebook, path, reopen):
        self.notebook, self.reopen = notebook, reopen
        self.store = OperationStore(path)
        self.frame = ttk.Frame(notebook, padding=18)
        notebook.add(self.frame, text='操作履歴')
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(1, weight=1)
        tools = ttk.Frame(self.frame)
        tools.grid(row=0, column=0, sticky='ew', pady=(0, 8))
        ttk.Button(tools, text='選択した画面を開く', command=self.open_selected).pack(side='left')
        ttk.Button(tools, text='再読み込み', command=self.refresh).pack(side='left', padx=8)
        self.table = ttk.Treeview(self.frame, columns=('date', 'screen', 'title', 'path'),
                                  show='headings', selectmode='browse')
        for key, label, width in [('date', '最後に開いた日時', 170), ('screen', '画面', 180),
                                  ('title', '動画・タイトル', 400), ('path', 'ファイル', 350)]:
            self.table.heading(key, text=label)
            pixels = self.frame.winfo_pixels(f'{width * .75}p')
            self.table.column(key, width=pixels, minwidth=pixels if key in ('date', 'screen') else 120)
        self.table.grid(row=1, column=0, sticky='nsew')
        scroll = ttk.Scrollbar(self.frame, orient='vertical', command=self.table.yview)
        scroll.grid(row=1, column=1, sticky='ns')
        self.table.configure(yscrollcommand=scroll.set)
        horizontal = ttk.Scrollbar(self.frame, orient='horizontal', command=self.table.xview)
        horizontal.grid(row=2, column=0, sticky='ew')
        self.table.configure(xscrollcommand=horizontal.set)
        self.status = StringVar(value='ダブルクリックで以前の画面を開けます。編集内容は各画面の保存済みデータから復元します。')
        ttk.Label(self.frame, textvariable=self.status, wraplength=1000).grid(row=3, column=0, sticky='w', pady=8)
        self.table.bind('<Double-1>', lambda _: self.open_selected())
        self.table.bind('<Return>', lambda _: self.open_selected())
        self.entries = {}
        self.refresh()

    def record(self, entry):
        try:
            self.store.add(entry)
            self.refresh()
        except (OSError, ValueError, sqlite3.Error) as error:
            self.status.set(f'操作履歴を保存できません: {error}')

    def refresh(self):
        try:
            rows = self.store.rows()
            selected = self.table.selection()
            self.table.delete(*self.table.get_children())
            self.entries = {}
            for key, visited, entry in rows:
                self.entries[key] = entry
                self.table.insert('', 'end', iid=key, values=(
                    datetime.fromtimestamp(visited, UTC).astimezone().strftime('%Y-%m-%d %H:%M:%S'),
                    entry['screen'], entry.get('title', ''), entry.get('path', '')))
            if selected and selected[0] in self.entries:
                self.table.selection_set(selected[0])
        except (OSError, ValueError, sqlite3.Error) as error:
            self.status.set(f'操作履歴を読み込めません: {error}')

    def open_selected(self):
        selected = self.table.selection()
        if not selected:
            self.status.set('開く履歴を選択してください。')
            return
        try:
            entry = self.entries[selected[0]]
            reopen_entry(entry, self.reopen)
        except (OSError, ValueError, KeyError) as error:
            self.status.set(f'画面を開けません: {error}')


def reopen_entry(entry, reopen):
    for key in ('path', 'subtitles'):
        if entry.get(key) and not Path(entry[key]).is_file():
            raise FileNotFoundError(f"ファイルが移動・削除されています: {entry[key]}")
    reopen(entry)
