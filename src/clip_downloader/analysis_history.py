"""Reload completed local analyses and import them into the existing WSL Studio."""
import json
import math
import os
import queue
import re
import subprocess
import threading
import uuid
import webbrowser
from datetime import datetime
from pathlib import Path, PurePosixPath
from tkinter import Menu, StringVar, filedialog, messagebox, ttk

STUDIO = '/home/miki/project/my-work/vtuber-clip-studio'


def wsl_path(path):
    value = str(path)
    if not re.match(r'^[A-Za-z]:[\\/]', value):
        raise ValueError('Studio連携はWindowsのローカルドライブ上の解析に対応しています。')
    return '/mnt/' + value[0].lower() + '/' + value[3:].replace('\\', '/')


def review_summary(path):
    """Historical completion, not a claim that later edits have been reviewed."""
    roots = [path.parent / 'codex-reviews']
    # A newly imported package still lives beside its original recognition file.
    if path.name == 'studio-package.json' and path.parent.parent.name == 'studio':
        original = path.parent.parent.parent
        if (original / 'analysis.json').is_file():
            roots.append(original / 'codex-reviews')
    candidates = sorted((p for root in roots for p in root.glob('*/report.json')),
                        key=lambda p: p.parent.name, reverse=True)
    for report in candidates:
        try:
            if report.stat().st_size > 10 * 1024 * 1024:
                continue
            data = json.loads(report.read_text(encoding='utf-8'))
            if not isinstance(data, dict) or data.get('applied') is not True:
                continue
            items = data.get('items')
            if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
                continue
            checks = sum(item.get('status') == 'check' for item in items)
            text = report.with_suffix('.txt')
            return {'review_status': f'チェック済み・要確認{checks}件' if checks else 'チェック済み',
                    'review_report': str(text if text.is_file() else report),
                    'review_metrics': data.get('metrics')}
        except (OSError, ValueError, TypeError):
            continue
    return {'review_status': '未チェック', 'review_report': None}


def read_record(path):
    if path.stat().st_size > 100 * 1024 * 1024:
        raise ValueError('解析JSONが大きすぎます。')
    data = json.loads(path.read_text(encoding='utf-8'))
    if isinstance(data, dict) and data.get('kind') == 'studio_package':
        if data.get('version') != 1 or not re.fullmatch(r'[a-f0-9]{32}', data.get('job_id', '')):
            raise ValueError('未対応のStudioデータです。')
        source = Path(data['source_file'])
        if source.is_absolute() or '..' in source.parts:
            raise ValueError('Studioデータの素材パスが不正です。')
        return {'path': str(path.resolve()), 'source_file': str(path.parent / source),
                'title': data.get('title', source.name), 'package': True,
                'count': data['count'], 'range': data['analyzed_range'],
                'created_at': data.get('created_at'), 'elapsed_seconds': data.get('elapsed_seconds')}
    if (not isinstance(data, dict) or data.get('kind') != 'whisper_analysis' or data.get('schema_version') != 1
            or not isinstance(data.get('segments'), list)
            or not re.fullmatch(r'[a-f0-9]{32}', data.get('id', ''))):
        raise ValueError('ClipDL Studioの完成した解析JSONを選んでください。')
    start, end = data['analyzed_range']
    if not isinstance(data['source_file'], str) or not data['source_file'] or not all(
            isinstance(v, (int, float)) and math.isfinite(v) for v in (start, end)) or not 0 <= start < end:
        raise ValueError('動画・解析範囲の記録が不正です。')
    created = data.get('completed_at') or data.get('created_at')
    if not isinstance(created, str):
        created = None
    return {'path': str(path.resolve()), 'source_file': data['source_file'],
            'count': len(data['segments']), 'range': data['analyzed_range'],
            'created_at': created,
            'title': ('[索引] ' if data.get('analysis_mode') == 'index' else '') + Path(data['source_file']).name,
            'elapsed_seconds': data.get('elapsed_seconds')}


def deletion_files(path):
    path = Path(path).absolute()
    if path.name != 'analysis.json' or path.parent.parent.name != 'analysis':
        raise ValueError('標準のanalysisフォルダ内の元解析が対象です。Studio編集データは保護されています。')
    for part in (path, *path.parents):
        if part.is_symlink() or part.is_junction():
            raise ValueError('リンクを含む解析は対象外です。')
    if read_record(path).get('package') or any((path.parent / 'studio').glob('*/studio-package.json')):
        raise ValueError('Studio編集データがある解析は保護されています。')
    targets = [path]
    subtitle = path.with_name('subtitles.srt')
    if subtitle.exists():
        targets.append(subtitle)
    data = json.loads(path.read_text(encoding='utf-8'))
    for target in targets:
        if target.is_symlink() or not target.is_file():
            raise ValueError('字幕ファイルを確認できません。')
        for key in ('source_file', 'original_source_file'):
            if data.get(key) and Path(data[key]).resolve() == target.resolve():
                raise ValueError('元動画として参照されたファイルは削除できません。')
    return targets


def delete_analysis_result(path):
    targets = deletion_files(path)
    suffix = '.deleted-' + uuid.uuid4().hex
    moved = []
    try:
        # Hide only generated recognition files; preserve all other files and allow restoration.
        for target in reversed(targets):
            backup = target.with_name(target.name + suffix)
            target.rename(backup)
            moved.append((target, backup))
    except OSError:
        for target, backup in reversed(moved):
            backup.rename(target)
        raise
    return targets[0]


def scan_history(directory, extra_paths=()):
    root = Path(directory)
    if not root.is_absolute() or not root.is_dir():
        raise ValueError('ダウンロード画面で有効な保存先フォルダを指定してください。')
    paths = list(root.rglob('analysis.json')) + list(root.rglob('studio-package.json')) + [Path(p) for p in extra_paths]
    rows, skipped, seen = [], 0, set()
    for path in paths:
        key = str(path.resolve()).casefold()
        if key in seen:
            continue
        seen.add(key)
        try:
            row = read_record(path)
            # Prefer a portable package over its original recognition JSON.
            if not row.get('package'):
                packages = list((path.parent / 'studio').glob('*/studio-package.json'))
                if any((package.parent / 'job.json').is_file() for package in packages):
                    continue
            row.update(review_summary(path))
            rows.append(row)
        except (OSError, ValueError, KeyError, TypeError):
            skipped += 1
    return sorted(rows, key=lambda r: r.get('created_at') or '', reverse=True), skipped


def bridge_command(path, studio, script):
    studio_path = PurePosixPath(studio)
    if not studio_path.is_absolute() or ".." in studio_path.parts:
        raise ValueError("WSLのStudioパスは絶対パスで指定してください。")
    engine_python = str(studio_path.parent / "vtuber-clip-engine/.venv/bin/python")
    return ['wsl.exe', '--exec', engine_python, str(studio_path / 'scripts' / script),
            '--analysis', wsl_path(path)]


def review_in_codex(path, studio, progress, *, model='gpt-6.1-sol', reasoning_effort='medium'):
    command = bridge_command(path, studio, 'review-downloader-analysis.py')
    from clip_downloader.codex_settings import review_options
    options = review_options(model, reasoning_effort)
    command[3] = wsl_path(Path(__file__).with_name('codex_review_bridge.py'))
    command.extend(['--model', options['model'], '--reasoning-effort', options['reasoning_effort']])
    result = None
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding='utf-8', errors='replace',
                          creationflags=subprocess.CREATE_NO_WINDOW) as process:
        for line in process.stdout:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            if event.get('type') == 'progress':
                progress(event['text'])
            elif event.get('type') in ('done', 'error'):
                result = event
        code = process.wait()
    if not result or result.get('type') != 'done' or code:
        raise RuntimeError((result or {}).get('text') or 'Codex連携を実行できません。WSLとStudioの配置を確認してください。')
    report = result.get('report', '')
    match = re.fullmatch(r'/mnt/([a-z])/(.+)', report)
    if not match:
        raise ValueError('修正レポートの保存先がWindowsドライブではありません。')
    result['report'] = match[1].upper() + ':\\' + match[2].replace('/', '\\')
    return result


def open_in_studio(path, studio=STUDIO):
    command = bridge_command(path, studio, 'open-downloader-analysis.py')
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding='utf-8',
                                errors='replace', creationflags=subprocess.CREATE_NO_WINDOW,
                                timeout=1800, check=False)
    except subprocess.TimeoutExpired as error:
        raise RuntimeError('取り込みの応答がタイムアウトしました。再度開くと同じ解析を確認して再利用します。') from error
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[-1800:] or 'Studio連携を開始できません。WSLとStudioの配置を確認してください。')
    data = json.loads(result.stdout)
    if not re.fullmatch(r'http://localhost:4174/\?job=[a-f0-9]{32}&view=browse', data.get('url', '')):
        raise ValueError('Studioからの応答が不正です。')
    return data['url']



def metric_values(metrics):
    metrics = metrics if isinstance(metrics, dict) else {}
    tokens = metrics.get('tokens')
    if (isinstance(tokens, dict) and all(type(tokens.get(k)) is int and tokens[k] >= 0
                                        for k in ('input_tokens', 'output_tokens'))):
        token_text = f"{tokens['input_tokens'] + tokens['output_tokens']:,}"
    else:
        token_text = '未取得'
    quota = metrics.get('quota_change')
    parts = []
    if isinstance(quota, dict):
        for key, label in (('primary', '短期'), ('secondary', '長期')):
            window = quota.get(key)
            if isinstance(window, dict):
                value = window.get('percentage_points')
                if type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 100:
                    minutes = window.get('window_minutes')
                    if type(minutes) in (int, float) and minutes > 0:
                        label = (f'{minutes / 1440:g}日枠' if minutes >= 1440
                                 else f'{minutes / 60:g}時間枠')
                    parts.append(f'{label} +{value:g}%')
    elapsed = metrics.get('elapsed_seconds')
    duration = (f'{elapsed:.1f}秒' if type(elapsed) in (int, float)
                and math.isfinite(elapsed) and elapsed >= 0 else '未取得')
    return token_text, ' / '.join(parts) or '未取得', duration


def display_values(row):
    elapsed = row.get('elapsed_seconds')
    if isinstance(elapsed, (int, float)) and 0 <= elapsed < 1e12:
        seconds = round(elapsed)
        elapsed = f'{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}'
    else:
        elapsed = '不明'
    try:
        created = datetime.fromisoformat(row['created_at']).astimezone().strftime('%Y-%m-%d %H:%M:%S')
    except (ValueError, TypeError):
        created = '不明'
    start, end = row['range']
    return (row.get('title') or Path(row['source_file']).name, f'{start:g}〜{end:g}', row['count'], elapsed,
            created, 'Studioで開く', row.get('review_status', '未チェック'), *metric_values(row.get('review_metrics')))


class AnalysisHistory:
    def __init__(self, notebook, directory, studio=STUDIO, save_settings=None, open_clip_studio=None, export_clip=None, find_candidates=None):
        self.notebook, self.directory = notebook, directory
        self.open_clip_studio = open_clip_studio
        self.export_clip = export_clip
        self.find_candidates = find_candidates
        self.can_delete = lambda: True
        self.on_deleted = lambda path: None
        self.studio_location = StringVar(value=studio)
        self.frame = ttk.Frame(notebook, padding=18)
        notebook.add(self.frame, text='解析履歴')
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(2, weight=1)
        self.rows = {}
        self.extra_paths = set()
        self.events = queue.SimpleQueue()
        self.scanning = False
        self.opening = False
        self.action_status = None
        self.revision = 0
        self.dirty = True
        self.status = StringVar(value='保存済みの解析結果を再読み込みできます。')
        ttk.Label(self.frame, textvariable=directory).grid(row=0, column=0, sticky='w')
        toolbar = ttk.Frame(self.frame)
        toolbar.grid(row=1, column=0, sticky='ew', pady=10)
        actions = ttk.Frame(toolbar)
        actions.pack(fill='x')
        review_actions = ttk.Frame(toolbar)
        review_actions.pack(fill='x', pady=(8, 0))
        ttk.Button(actions, text='再読み込み', command=self.reload).pack(side='left')
        ttk.Button(actions, text='解析・Studioデータを開く', command=self.choose).pack(side='left', padx=8)
        self.open_button = ttk.Button(actions, text='Studioで開く', command=self.open_selected)
        self.open_button.pack(side='left')
        self.reviewing = False
        self.review_options = dict
        self.review_report = None
        self.review_button = ttk.Button(review_actions, text='Codexで日本語チェック・修正', command=self.review_selected)
        self.review_button.pack(side='left', padx=8)
        self.report_button = ttk.Button(review_actions, text='修正結果', command=self.open_review_report, state='disabled')
        self.report_button.pack(side='left')
        ttk.Button(actions, text='結果フォルダ', command=self.open_folder).pack(side='right')
        holder = ttk.Frame(self.frame)
        holder.grid(row=2, column=0, sticky='nsew')
        self.table = ttk.Treeview(holder, columns=('title', 'range', 'count', 'elapsed', 'date', 'open', 'review', 'tokens', 'quota', 'review_time'),
                                  displaycolumns=('title', 'review', 'range', 'count', 'elapsed', 'date', 'open', 'tokens', 'quota', 'review_time'),
                                  show='headings', selectmode='browse')
        for key, name, width in (('title', '動画', 270), ('range', '範囲（秒）', 110),
                                 ('count', '字幕数', 65), ('elapsed', '解析時間', 85),
                                 ('date', '完了日時', 170), ('open', '操作', 100), ('review', 'Codexチェック', 170),
                                 ('tokens', 'チェックトークン数', 145),
                                 ('quota', '消費％（参考）', 170),
                                 ('review_time', 'チェック時間', 110)):
            self.table.heading(key, text=name)
            self.table.column(key, width=width, minwidth=70)
        horizontal = ttk.Scrollbar(holder, orient='horizontal', command=self.table.xview)
        vertical = ttk.Scrollbar(holder, orient='vertical', command=self.table.yview)
        self.table.configure(xscrollcommand=horizontal.set, yscrollcommand=vertical.set)
        horizontal.pack(side='bottom', fill='x')
        vertical.pack(side='right', fill='y')
        self.table.pack(fill='both', expand=True)
        self.table.bind('<ButtonRelease-1>', self.click)
        self.table.bind('<Return>', lambda _: self.open_selected())
        self.table.bind('<<TreeviewSelect>>', lambda _: self.sync_review_report())
        self.menu = Menu(self.table, tearoff=False)
        self.table.bind('<Button-3>', self.context_menu)
        ttk.Label(self.frame, textvariable=self.status, wraplength=860).grid(row=3, column=0, sticky='w', pady=8)
        connection = ttk.Frame(self.frame)
        connection.grid(row=4, column=0, sticky='ew')
        ttk.Label(connection, text='WSLのStudioパス').pack(side='left')
        ttk.Entry(connection, textvariable=self.studio_location, width=64).pack(side='left', padx=8, fill='x', expand=True)
        if save_settings:
            ttk.Button(connection, text='接続先を保存', command=save_settings).pack(side='left')
        self.directory.trace_add('write', lambda *_: self.invalidate())

    @property
    def visible(self):
        return self.notebook.select() == str(self.frame)

    def invalidate(self):
        self.revision += 1
        self.dirty = True

    def reload(self):
        self.invalidate()
        self.scan()

    def scan(self):
        if self.scanning:
            return
        self.dirty = False
        self.scanning = True
        revision, directory, extra = self.revision, self.directory.get(), tuple(self.extra_paths)
        self.status.set('解析履歴を読み込んでいます…')
        def work():
            try:
                rows, skipped = scan_history(directory, extra)
                self.events.put(('scan', revision, rows, skipped, None))
            except (OSError, ValueError) as error:
                self.events.put(('scan', revision, [], 0, str(error)))
        threading.Thread(target=work, daemon=True).start()

    def choose(self):
        path = filedialog.askopenfilename(parent=self.frame, filetypes=[('解析・Studioデータ', '*.json')])
        if path:
            self.extra_paths.add(path)
            self.reload()

    def click(self, event):
        if self.table.identify_region(event.x, event.y) == 'cell' and self.table.column(self.table.identify_column(event.x), 'id') == 'open':
            iid = self.table.identify_row(event.y)
            if iid in self.rows:
                self.table.selection_set(iid)
                self.open_selected()

    def sync_review_report(self):
        self.review_report = (self.selected() or {}).get('review_report')
        self.report_button.configure(state='normal' if self.review_report else 'disabled')

    def context_menu(self, event):
        if self.table.identify_region(event.x, event.y) not in ('tree', 'cell'):
            return
        iid = self.table.identify_row(event.y)
        if iid not in self.rows:
            return
        self.table.selection_set(iid)
        self.table.focus(iid)
        self.table.focus_set()
        self.sync_review_report()
        return self.show_result_menu(event, self.rows[iid], self.status)

    def completed_menu(self, event, path, status):
        try:
            path = Path(path)
            for package in sorted((path.parent / 'studio').glob('*/studio-package.json')):
                if (package.parent / 'job.json').is_file():
                    path = package
                    break
            row = read_record(path)
            row.update(review_summary(path))
        except (OSError, ValueError, KeyError, TypeError) as error:
            status.set(f'解析結果を開けません: {error}')
            return
        return self.show_result_menu(event, row, status)

    def show_result_menu(self, event, row, status):
        busy = self.opening or self.reviewing
        self.menu.delete(0, 'end')
        for label, command, enabled in (
            ('Codexで日本語チェック・修正', lambda: self.review_selected(row, status), not busy),
            ('Studioで開く', lambda: self.open_selected(row, status), not busy),
            ('修正結果を開く', lambda: self.open_review_report(row, status), bool(row.get('review_report'))),
            ('結果フォルダを開く', lambda: self.open_folder(row, status), True),
            ('字幕付きMP4を書き出す', lambda: self.export_clip(row, status), self.export_clip is not None and not busy),
            ('ClipDL Studioで開く', lambda: self.open_clip_studio(row), self.open_clip_studio is not None),
            ('字幕から候補を探す・区間を再解析', lambda: self.find_candidates(row), self.find_candidates is not None),
            ('解析結果を削除', lambda: self.delete_selected(row, status), not busy),
        ):
            self.menu.add_command(label=label, command=command, state='normal' if enabled else 'disabled')
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.menu.grab_release()
        return 'break'

    def delete_selected(self, row=None, status=None):
        row = row or self.selected()
        status = status or self.status
        if not row:
            return
        if self.opening or self.reviewing or not self.can_delete():
            status.set('解析・書き出し等を停止し、動画ウィンドウを閉じてから削除してください。')
            return
        try:
            targets = deletion_files(row['path'])
            if not messagebox.askyesno('解析結果を削除',
                    f"{row.get('title', '')}\n\n" + '\n'.join(str(p) for p in targets) +
                    '\n\n生成した字幕と解析JSONを履歴から削除します。'
                    '\n元動画・書き出し動画・その他のファイルは残ります。'
                    '\n復元用に同じフォルダへ .deleted- 付きの名前で保持します。\n\n削除しますか？',
                    parent=self.frame, default='no'):
                return
            if not self.can_delete():
                raise ValueError('処理が開始されたため削除を中止しました。')
            path = delete_analysis_result(row['path']).resolve()
            self.on_deleted(path)
            self.extra_paths = {p for p in self.extra_paths if Path(p).resolve() != path}
            self.invalidate()
            for iid, existing in list(self.rows.items()):
                if Path(existing['path']).resolve() == path:
                    self.table.delete(iid)
                    del self.rows[iid]
            self.sync_review_report()
            status.set('解析結果を削除しました。元動画と復元用バックアップは残っています。')
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.invalidate()
            status.set(f'解析結果を削除できません: {error}')

    def selected(self):
        selection = self.table.selection()
        return self.rows.get(selection[0]) if selection else None

    def action_message(self, text):
        self.status.set(text)
        if self.action_status is not None and self.action_status is not self.status:
            self.action_status.set(text)

    def open_selected(self, row=None, status=None):
        row = row or self.selected()
        if not row or self.opening or self.reviewing:
            return
        if not Path(row['source_file']).is_file():
            (status or self.status).set('元動画が見つかりません。動画を元の場所に戻してから開いてください。')
            return
        self.action_status = status
        self.opening = True
        self.open_button.configure(state='disabled')
        self.review_button.configure(state='disabled')
        self.action_message('Studioデータを準備中…（初回は動画・素材のコピーと音声抽出を行います）')
        studio = self.studio_location.get().strip()
        def work():
            try:
                self.events.put(('open', open_in_studio(row['path'], studio), None))
            except (OSError, ValueError, RuntimeError) as error:
                self.events.put(('open', None, str(error)))
        threading.Thread(target=work, daemon=True).start()

    def review_selected(self, row=None, status=None):
        row = row or self.selected()
        if not row or self.opening or self.reviewing:
            return
        options = self.review_options()
        self.action_status = status
        self.reviewing = True
        self.open_button.configure(state='disabled')
        self.review_button.configure(state='disabled')
        self.action_message('Codexで日本語チェックを開始します。処理中は対象字幕の編集を控えてください。')
        studio = self.studio_location.get().strip()

        def work():
            try:
                result = review_in_codex(row['path'], studio,
                                        lambda text: self.events.put(('review_progress', text)), **options)
                self.events.put(('review_done', row['path'], result, None))
            except (OSError, ValueError, RuntimeError) as error:
                self.events.put(('review_done', row['path'], None, str(error)))
        threading.Thread(target=work, daemon=True).start()

    def open_review_report(self, row=None, status=None):
        report = row.get('review_report') if row else self.review_report
        if report:
            try:
                os.startfile(report)
            except OSError as error:
                (status or self.status).set(str(error))

    def open_folder(self, row=None, status=None):
        row = row or self.selected()
        if row:
            try:
                os.startfile(str(Path(row['path']).parent))
            except OSError as error:
                (status or self.status).set(str(error))

    def poll(self):
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            if event[0] == 'review_progress':
                self.action_message(event[1])
            elif event[0] == 'review_done':
                _, reviewed_path, result, error = event
                self.reviewing = False
                self.open_button.configure(state='normal')
                self.review_button.configure(state='normal')
                if error:
                    self.action_message(error)
                else:
                    for iid, row in self.rows.items():
                        if row['path'] == reviewed_path:
                            row.update(review_metrics=result.get('metrics'), review_report=result['report'], review_status=(
                                f"チェック済み・要確認{result['checks']}件" if result['checks'] else 'チェック済み'))
                            self.table.item(iid, values=display_values(row))
                    # Discard any scan started before this review completed.
                    self.revision += 1
                    self.sync_review_report()
                    tokens, quota, duration = metric_values(result.get('metrics'))
                    self.action_message(f"トークン数 {tokens}・消費 {quota}（他の同時実行を含む参考値）・処理時間 {duration}。"
                                        f"日本語チェック完了：修正 {result['fixed']}件・要確認 {result['checks']}件。"
                                    '「修正結果」で確認できます。Studioを開いている場合は再読み込みしてください。')
                self.action_status = None
            elif event[0] == 'scan':
                _, revision, rows, skipped, error = event
                self.scanning = False
                if revision != self.revision:
                    continue
                selected = self.selected()
                old = selected['path'] if selected else None
                self.table.delete(*self.table.get_children())
                self.rows = {str(i): row for i, row in enumerate(rows)}
                for iid, row in self.rows.items():
                    self.table.insert('', 'end', iid=iid, values=display_values(row))
                    if row['path'] == old:
                        self.table.selection_set(iid)
                self.sync_review_report()
                if not self.reviewing:
                    self.status.set(error or f'{len(rows)}件（読めない結果 {skipped}件）— 行の「Studioで開く」をクリック')
            else:
                _, url, error = event
                self.opening = False
                self.open_button.configure(state='normal')
                self.review_button.configure(state='normal')
                if error:
                    self.action_message(error)
                else:
                    opened = webbrowser.open(url)
                    self.action_message('Studioで解析を開きました。' if opened else f'ブラウザで開いてください: {url}')
                self.action_status = None
        if self.visible and self.dirty and not self.scanning:
            self.scan()
