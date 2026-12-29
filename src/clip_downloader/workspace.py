"""Windows navigation and resumable local projects."""
import io
import queue
import sqlite3
import subprocess
import threading
import tkinter as tk
from datetime import UTC, datetime
from pathlib import Path
from tkinter import filedialog, simpledialog, ttk

import imageio_ffmpeg
from PIL import Image, ImageTk

from clip_downloader.theme import MUTED

NAV = '#132c30'
ACTIVE = '#22534c'


class Workspace:
    def __init__(self, root):
        self.scale = root.winfo_fpixels('1i') / 96
        self.sidebar = tk.Canvas(root, background=NAV, highlightthickness=0)
        self.sidebar.pack(side='left', fill='y')
        self.nav_scroll = ttk.Scrollbar(root, command=self.sidebar.yview)
        self.sidebar.configure(yscrollcommand=self.nav_scroll.set)
        self.links = tk.Frame(self.sidebar, background=NAV)
        self.sidebar.create_window(0, 0, window=self.links, anchor='nw')
        self.links.bind('<Configure>', self.fit_links)
        self.sidebar.bind('<Configure>', self.fit_links)
        self.buttons = {}
        self.body = body = ttk.Frame(root)
        body.pack(fill='both', expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        self.view = tk.Canvas(body, highlightthickness=0)
        self.view.grid(row=0, column=0, sticky='nsew')
        self.vertical = ttk.Scrollbar(body, command=self.view.yview)
        self.horizontal = ttk.Scrollbar(body, orient='horizontal', command=self.view.xview)
        self.view.configure(yscrollcommand=self.vertical.set, xscrollcommand=self.horizontal.set)
        self.notebook = ttk.Notebook(self.view, style='Main.TNotebook')
        self.window = self.view.create_window(0, 0, window=self.notebook, anchor='nw')
        self.view.bind('<Configure>', self.resize)
        root.bind('<MouseWheel>', self.scroll, add='+')

    def navigation(self, groups, *, brand='ClipDL Studio'):
        tk.Label(self.links, text=brand, font=('Segoe UI', 15, 'bold'),
                 bg=NAV, fg='white', pady='12p').pack(anchor='w', padx='12p')
        for group, pages in groups:
            if group:
                tk.Label(self.links, text=group, bg=NAV, fg='#9bbdb8',
                         font=('Yu Gothic UI', 9, 'bold')).pack(anchor='w', padx='13p', pady=('9p','2p'))
            for label, page in pages:
                button = tk.Button(self.links, text=label, anchor='w', padx='14p', pady='5p',
                                   background=NAV, foreground='#e5f2f0', activebackground=ACTIVE,
                                   activeforeground='white', cursor='hand2', borderwidth=0,
                                   command=lambda target=page: self.notebook.select(target))
                button.pack(fill='x', padx='5p', pady=1)
                self.buttons[str(page)] = button

    def fit_links(self, event):
        width = self.links.winfo_reqwidth()
        height = self.links.winfo_reqheight()
        self.sidebar.configure(width=width, scrollregion=(0, 0, width, height))
        if height > self.sidebar.winfo_height():
            self.nav_scroll.pack(side='left', fill='y', before=self.body)
        else:
            self.nav_scroll.pack_forget()

    def scroll(self, event):
        if str(event.widget).startswith(str(self.sidebar)):
            self.sidebar.yview_scroll(-1 if event.delta > 0 else 1, 'units')
        elif str(event.widget).startswith(str(self.view)) and event.widget.winfo_class() not in (
                'Treeview', 'Text', 'TCombobox', 'Canvas', 'Listbox'):
            self.view.yview_scroll(-1 if event.delta > 0 else 1, 'units')

    def activate(self):
        selected = self.notebook.select()
        for key, button in self.buttons.items():
            button.configure(background=ACTIVE if key == selected else NAV,
                             foreground='#ffffff' if key == selected else '#cde0de')
        self.view.yview_moveto(0)
        self.view.xview_moveto(0)
        self.resize()

    def resize(self, event=None):
        selected = self.notebook.select()
        if not selected:
            return
        page = self.notebook.nametowidget(selected)
        # Keep the existing tools usable even below their minimum working area.
        width = max(self.view.winfo_width(), round(895*self.scale))
        height = max(self.view.winfo_height(), round(610*self.scale))
        height = max(height, min(page.winfo_reqheight(), round(690*self.scale)))
        self.view.itemconfigure(self.window, width=width, height=height)
        self.view.configure(scrollregion=(0, 0, width, height))
        if width > self.view.winfo_width():
            self.horizontal.grid(row=1, column=0, sticky='ew')
        else:
            self.horizontal.grid_remove()
        if height > self.view.winfo_height():
            self.vertical.grid(row=0, column=1, sticky='ns')
        else:
            self.vertical.grid_remove()


class Home:
    def __init__(self, app):
        self.app = app
        self.store = app.operation_history.store
        self.frame = frame = ttk.Frame(app.notebook, padding='18p')
        app.notebook.add(frame, text='ホーム')
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(3, weight=1)
        heading = ttk.Frame(frame)
        heading.grid(row=0, column=0, sticky='ew')
        ttk.Label(heading, text='ホーム', font=('Yu Gothic UI', 19, 'bold')).pack(side='left')
        self.activity = tk.StringVar()
        ttk.Label(heading, textvariable=self.activity, foreground=MUTED).pack(side='right')
        actions = ttk.Frame(frame)
        actions.grid(row=1, column=0, sticky='ew', pady='14p')
        ttk.Button(actions, text='MP4で編集を開始', style='Primary.TButton', command=self.open_video).pack(side='left')
        ttk.Button(actions, text='URLから取得', command=lambda: app.add_search_urls([])).pack(side='left', padx='6p')
        ttk.Button(actions, text='文字起こし', command=app.analysis.browse).pack(side='left')
        bar = ttk.Frame(frame)
        bar.grid(row=2, column=0, sticky='ew', pady='6p')
        ttk.Label(bar, text='プロジェクト', font=('Yu Gothic UI', 13, 'bold')).pack(side='left')
        self.query = tk.StringVar()
        ttk.Entry(bar, textvariable=self.query, width=24).pack(side='right')
        ttk.Label(bar, text='検索  ').pack(side='right')
        self.query.trace_add('write', self.filter)
        holder = ttk.Frame(frame)
        holder.grid(row=3, column=0, sticky='nsew')
        self.table = ttk.Treeview(holder, columns=('name','stage','last'), show='headings',
                                  selectmode='browse', height=6)
        for col, label, width in [('name','動画・プロジェクト名',205), ('stage','作業',105), ('last','最終使用',110)]:
            self.table.heading(col, text=label)
            self.table.column(col, width=frame.winfo_pixels(f'{width}p'), stretch=col=='name')
        scroll = ttk.Scrollbar(holder, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.table.pack(fill='both', expand=True)
        self.table.bind('<<TreeviewSelect>>', self.selection)
        self.table.bind('<Double-1>', lambda event: self.resume() if self.table.identify_row(event.y) else None)
        self.table.bind('<Return>', lambda _: self.resume())
        self.empty = ttk.Label(holder, foreground=MUTED, background='white')
        self.detail = tk.StringVar()
        self.poster = ttk.Label(frame)
        self.poster.grid(row=4, column=0, sticky='w', pady='9p')
        self.description = ttk.Label(frame, textvariable=self.detail, wraplength=frame.winfo_pixels('460p'))
        self.description.grid(row=4, column=0, sticky='w', padx=('126p',0))
        controls = ttk.Frame(frame)
        controls.grid(row=5, column=0, sticky='ew')
        self.resume_button = ttk.Button(controls, text='作業を再開', style='Primary.TButton', command=self.resume)
        self.resume_button.pack(side='left')
        self.pin = ttk.Button(controls, text='固定', command=lambda: self.organize(False))
        self.pin.pack(side='left', padx='6p')
        self.rename = ttk.Button(controls, text='名前を変更', command=lambda: self.organize(True))
        self.rename.pack(side='left')
        ttk.Button(controls, text='解析結果から開く', command=lambda: app.notebook.select(
            app.analysis_history.frame)).pack(side='right')
        self.results = queue.SimpleQueue()
        self.pending = None
        self.loading = False
        self.rows = {}

    def open_video(self):
        path = filedialog.askopenfilename(parent=self.frame, filetypes=[('MP4', '*.mp4')])
        if path:
            self.query.set('')
            self.app.library.open_player(Path(path), {'title': Path(path).stem}, studio=True)

    def refresh(self, *, latest=False):
        try:
            self.rows = {key: (visited, entry, name, pinned)
                         for key, visited, entry, name, pinned in self.store.projects()}
            self.filter(latest=latest)
        except (OSError, sqlite3.Error, ValueError) as error:
            self.detail.set(f'プロジェクトを読み込めません：{error}')

    def filter(self, *_, latest=False):
        selected = self.table.selection()
        self.table.delete(*self.table.get_children())
        query = self.query.get().strip().casefold()
        for key, (visited, entry, name, pinned) in self.rows.items():
            title = name or entry.get('title') or Path(entry['path']).stem
            if query not in (title + entry['path'] + entry['screen']).casefold():
                continue
            stage = '字幕編集' if entry['screen']=='ClipStudio' else entry['screen']
            self.table.insert('', 'end', iid=key, values=(
                ('★  ' if pinned else '') + title, stage, datetime.fromtimestamp(visited, UTC).astimezone().strftime('%m/%d %H:%M')))
        items = self.table.get_children()
        if items:
            self.empty.place_forget()
            if latest:
                self.table.selection_set(max(items, key=lambda key: self.rows[key][0]))
            else:
                self.table.selection_set(selected[0] if selected and selected[0] in items else items[0])
            self.table.see(self.table.selection()[0])
        else:
            self.empty.configure(text='一致するプロジェクトがありません' if query else '動画を開くと、ここから作業を再開できます。')
            self.empty.place(relx=.5, rely=.55, anchor='center')
            self.selection()

    def selection(self, event=None):
        selected = self.table.selection()
        for button in (self.pin, self.rename, self.resume_button):
            button.configure(state='normal' if selected else 'disabled')
        self.pending = None
        self.poster.configure(image='')
        self.detail.set('')
        if selected:
            _, entry, _, pinned = self.rows[selected[0]]
            self.pin.configure(text='固定を解除' if pinned else '固定')
            lines = [entry['path']]
            if entry.get('subtitles'):
                lines.append(entry['subtitles'])
            self.detail.set('\n'.join(lines))
            self.pending = entry['path']
            if not self.loading:
                self.load_poster()

    def load_poster(self):
        path = self.pending
        self.loading = True

        def read():
            try:
                result = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-nostdin', '-loglevel', 'error',
                                         '-i', path, '-frames:v', '1', '-vf', 'scale=320:180:force_original_aspect_ratio=decrease',
                                         '-f', 'image2pipe', '-vcodec', 'png', '-'],
                                        capture_output=True, check=True, timeout=6, creationflags=subprocess.CREATE_NO_WINDOW)
                image = Image.open(io.BytesIO(result.stdout))
                image.load()
            except (OSError, subprocess.SubprocessError):
                image = None
            self.results.put((path, image))

        threading.Thread(target=read, daemon=True).start()

    def poll(self):
        if not self.loading or self.results.empty():
            return
        path, image = self.results.get_nowait()
        self.loading = False
        if path != self.pending:
            if self.pending:
                self.load_poster()
        elif image:
            image.thumbnail((self.frame.winfo_pixels('116p'), self.frame.winfo_pixels('65p')))
            self.photo = ImageTk.PhotoImage(image, master=self.frame)
            self.poster.configure(image=self.photo)

    def organize(self, rename):
        key = self.table.selection()[0]
        _, entry, name, pinned = self.rows[key]
        if rename:
            name = simpledialog.askstring('名前を変更', 'プロジェクト名（空欄で元に戻す）',
                                          initialvalue=name or entry.get('title'), parent=self.frame)
            if name is None:
                return
            name = name.strip()
        else:
            pinned = not pinned
        try:
            self.store.organize(key, name, pinned)
            self.refresh()
        except sqlite3.Error as error:
            self.detail.set(f'保存できません：{error}')

    def resume(self):
        selected = self.table.selection()
        if selected:
            try:
                from clip_downloader.operation_history import reopen_entry
                reopen_entry(self.rows[selected[0]][1], self.app.reopen_operation)
            except (OSError, ValueError, KeyError) as error:
                self.detail.set(str(error))
