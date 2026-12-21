"""User-editable character profiles stored outside the repository."""
import base64
import io
import json
import os
import re
import tempfile
from pathlib import Path

from PIL import Image, ImageOps, ImageTk

from clip_downloader.speaker_colors import COLORS, NAMES


def profile_file():
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ClipDownloader/characters.json"


def profiles():
    from clip_downloader.captions import builtin_speakers
    result = {name: {'ja': name, 'en': NAMES.get(name, name),
                     'color': COLORS.get(name, '#ffbd59'), 'icon': icon}
              for name, icon in builtin_speakers().items()}
    path = profile_file()
    if path.exists():
        result.update(json.loads(path.read_text(encoding='utf8')))
    return result


def save_profile(key, entry):
    from clip_downloader.captions import icon_bytes
    if not entry['ja'].strip() or max(len(entry['ja']), len(entry['en'])) > 80:
        raise ValueError('名前は日本語・英語とも80文字以内で入力してください。')
    if not re.fullmatch(r'#[0-9a-fA-F]{6}', entry['color']):
        raise ValueError('色は #RRGGBB の形式で指定してください。')
    icon_bytes(entry['icon'])
    path = profile_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(path.read_text(encoding='utf8')) if path.exists() else {}
    data[key] = entry
    with tempfile.NamedTemporaryFile('w', encoding='utf8', dir=path.parent, delete=False) as handle:
        json.dump(data, handle, ensure_ascii=False)
        temporary = handle.name
    os.replace(temporary, path)


def profile_aliases():
    return {alias: entry for key, entry in profiles().items()
            for alias in (key, entry['ja'], entry['en']) if alias}


class CharacterEditor:
    def __init__(self, parent):
        import tkinter as tk
        from tkinter import ttk
        self.frame = ttk.LabelFrame(parent, text='キャラクター管理', padding=10)
        self.frame.grid(row=2, column=0, columnspan=3, sticky='nsew', pady=16)
        self.data = profiles()
        self.key = None
        self.icon = ''
        self.list = ttk.Treeview(self.frame, show='tree', height=10)
        self.list.column('#0', width=parent.winfo_pixels('145p'))
        self.list.grid(row=0, column=0, rowspan=7, sticky='ns', padx=(0, 12))
        self.list.bind('<<TreeviewSelect>>', self.select)
        self.fields = {}
        for row, (key, label) in enumerate([('ja', '日本語名'), ('en', '英語名'), ('color', '文字の縁取り色')]):
            ttk.Label(self.frame, text=label).grid(row=row, column=1, sticky='w')
            value = tk.StringVar()
            self.fields[key] = value
            ttk.Entry(self.frame, textvariable=value, width=26).grid(row=row, column=2)
        ttk.Button(self.frame, text='色を選ぶ', command=self.choose_color).grid(row=2, column=3)
        self.preview = ttk.Label(self.frame)
        self.preview.grid(row=3, column=2)
        ttk.Button(self.frame, text='アイコンを選ぶ', command=self.choose_icon).grid(row=4, column=2)
        ttk.Button(self.frame, text='新規追加', command=self.new).grid(row=5, column=1)
        ttk.Button(self.frame, text='保存', command=self.save).grid(row=5, column=2)
        self.status = tk.StringVar(value='保存後、ClipDL Studioを開き直すと反映されます。')
        ttk.Label(self.frame, textvariable=self.status).grid(row=6, column=1, columnspan=3, sticky='w')
        self.refresh()

    def refresh(self):
        self.list.delete(*self.list.get_children())
        for key, entry in self.data.items():
            self.list.insert('', 'end', iid=key, text=entry['ja'])

    def select(self, _event=None):
        selected = self.list.selection()
        if not selected:
            return
        self.key = selected[0]
        entry = self.data[self.key]
        for key, value in self.fields.items():
            value.set(entry[key])
        self.icon = entry['icon']
        self.show_icon()

    def show_icon(self):
        image = Image.open(io.BytesIO(base64.b64decode(self.icon)))
        self.photo = ImageTk.PhotoImage(image)
        self.preview.configure(image=self.photo)

    def new(self):
        self.key = None
        for key, field in self.fields.items():
            field.set('#ffbd59' if key == 'color' else '')
        self.icon = ''
        self.preview.configure(image='')
        self.status.set('名前とアイコンを設定して保存してください。')

    def choose_color(self):
        from tkinter.colorchooser import askcolor
        color = askcolor(self.fields['color'].get() or '#ffbd59', parent=self.frame)[1]
        if color:
            self.fields['color'].set(color)

    def choose_icon(self):
        from tkinter.filedialog import askopenfilename
        filename = askopenfilename(parent=self.frame, filetypes=[('画像', '*.png *.jpg *.jpeg *.webp')])
        if not filename:
            return
        try:
            with Image.open(filename) as image:
                image = ImageOps.fit(image.convert('RGBA'), (96, 96), method=Image.Resampling.LANCZOS)
                buffer = io.BytesIO()
                image.save(buffer, format='PNG')
            self.icon = base64.b64encode(buffer.getvalue()).decode('ascii')
            self.show_icon()
        except (OSError, ValueError) as error:
            self.status.set(str(error))

    def save(self):
        try:
            entry = {key: field.get().strip() for key, field in self.fields.items()}
            entry['icon'] = self.icon
            key = self.key or entry['ja']
            if not self.key and key in self.data:
                raise ValueError('同じ名前が登録されています。一覧から選んで編集してください。')
            save_profile(key, entry)
            self.data[key] = entry
            self.key = key
            self.refresh()
            self.list.selection_set(key)
            self.status.set('保存しました。ClipDL Studioを開き直すと反映されます。')
        except (OSError, ValueError, KeyError) as error:
            self.status.set(str(error))
