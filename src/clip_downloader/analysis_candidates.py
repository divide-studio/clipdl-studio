"""Search recognition text and select a source-clock range for precise analysis."""
import json
import math
import unicodedata
from pathlib import Path
from tkinter import StringVar, Toplevel, messagebox, ttk


def candidate_range(rows, margin, duration):
    margin, duration = float(margin), float(duration)
    if not rows or not math.isfinite(margin) or not 0 <= margin <= 600:
        raise ValueError('字幕を選び、前後の余裕を0〜600秒で指定してください。')
    start = max(0, min(float(row['start']) for row in rows) - margin)
    end = min(duration, max(float(row['end']) for row in rows) + margin)
    if not all(math.isfinite(v) for v in (start, end, duration)) or not 0 <= start < end:
        raise ValueError('字幕の時刻を確認してください。')
    return round(start, 1), round(end, 1)


def matches(text, query):
    normalize = lambda value: unicodedata.normalize('NFKC', value).casefold()
    return all(term in normalize(text) for term in normalize(query).split())


class CandidateDialog:
    def __init__(self, parent, path, refine):
        from clip_downloader.analysis_history import read_record
        path = Path(path)
        if path.name == 'studio-package.json':
            original = path.parent.parent.parent / 'analysis.json'
            if not original.is_file():
                raise ValueError('元のanalysis.jsonを解析履歴から選んでください。')
            path = original
        read_record(path)
        self.data = json.loads(path.read_text(encoding='utf-8'))
        self.rows = self.data['segments']
        self.refine = refine
        self.duration = self.data.get('source_duration', self.data['analyzed_range'][1])
        self.window = Toplevel(parent)
        self.window.title('字幕から候補を探す — ' + Path(self.data['source_file']).name)
        self.window.transient(parent.winfo_toplevel())
        from clip_downloader.theme import size_dialog
        size_dialog(self.window, 1000, 590)
        self.window.columnconfigure(0, weight=1)
        self.window.rowconfigure(2, weight=1)
        self.query, self.margin = StringVar(), StringVar(value='30')
        self.start, self.end = StringVar(), StringVar()
        self.status = StringVar(value='字幕を検索し、Ctrl / Shiftで複数選択できます。離れた字幕を選ぶと、その間も解析対象になります。')
        bar = ttk.Frame(self.window, padding=10)
        bar.grid(row=0, column=0, sticky='ew')
        ttk.Label(bar, text='字幕検索').pack(side='left')
        entry = ttk.Entry(bar, textvariable=self.query)
        entry.pack(side='left', fill='x', expand=True, padx=8)
        entry.bind('<Return>', lambda _: self.search())
        ttk.Button(bar, text='検索', command=self.search).pack(side='left')
        ttk.Button(bar, text='全字幕', command=self.clear).pack(side='left', padx=6)
        ttk.Label(self.window, text='字幕を検索して再解析する区間を選択できます。高精度解析はlarge-v3で別の結果として保存します。', wraplength=1000).grid(row=1, column=0, sticky='w', padx=10)
        holder = ttk.Frame(self.window, padding=10)
        holder.grid(row=2, column=0, sticky='nsew')
        self.table = ttk.Treeview(holder, columns=('start', 'end', 'text'), show='headings', selectmode='extended')
        for key, label, width in (('start', '開始（秒）', 100), ('end', '終了（秒）', 100), ('text', '字幕', 780)):
            self.table.heading(key, text=label)
            self.table.column(key, width=self.window.winfo_pixels(f'{width * .75}p'), stretch=key == 'text')
        scroll = ttk.Scrollbar(holder, orient='vertical', command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.table.pack(fill='both', expand=True)
        self.table.bind('<<TreeviewSelect>>', lambda _: self.select())
        controls = ttk.Frame(self.window, padding=10)
        controls.grid(row=3, column=0, sticky='ew')
        for label, variable in (('前後の余裕（秒）', self.margin), ('開始（秒）', self.start), ('終了（秒）', self.end)):
            ttk.Label(controls, text=label).pack(side='left', padx=(0, 5))
            ttk.Entry(controls, textvariable=variable, width=6).pack(side='left', padx=(0, 12))
        self.margin.trace_add('write', lambda *_: self.select())
        ttk.Button(self.window, text='この区間を高精度解析', command=self.submit,
                   style='Primary.TButton').grid(row=5, column=0, sticky='e', padx=10, pady=8)
        ttk.Label(self.window, textvariable=self.status, wraplength=1000).grid(row=4, column=0, sticky='w', padx=10, pady=8)
        self.search()

    def clear(self):
        self.query.set('')
        self.search()

    def search(self):
        self.table.delete(*self.table.get_children())
        self.start.set('')
        self.end.set('')
        for index, row in enumerate(self.rows):
            if matches(row.get('text', ''), self.query.get()):
                self.table.insert('', 'end', iid=str(index), values=(f"{row['start']:.1f}", f"{row['end']:.1f}", row.get('text', '')))
        self.status.set(f'{len(self.table.get_children())}件。字幕を選ぶと前後の余裕を含む区間が入ります。開始・終了は手入力でも調整できます。')

    def select(self):
        try:
            rows = [self.rows[int(key)] for key in self.table.selection()]
            start, end = candidate_range(rows, self.margin.get(), self.duration)
            self.start.set(str(start))
            self.end.set(str(end))
            self.status.set(f'選択区間：{start:.1f}〜{end:.1f}秒 ／ 解析対象 {end-start:.1f}秒')
        except (ValueError, TypeError, KeyError):
            self.start.set('')
            self.end.set('')

    def submit(self):
        try:
            start, end = float(self.start.get()), float(self.end.get())
            if not all(math.isfinite(v) for v in (start, end)) or not 0 <= start < end <= self.duration:
                raise ValueError('動画の範囲内で開始・終了を指定してください。')
            if self.refine(self.data, start, end):
                self.window.destroy()
        except (OSError, ValueError, TypeError, KeyError) as error:
            messagebox.showerror('区間を解析できません', str(error), parent=self.window)
