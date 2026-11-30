"""Read-only channel calendar, with a local cache and clipping candidate notes."""
import io
import queue
import re
import threading
import time
import unicodedata
import urllib.request
import webbrowser
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

from clip_downloader.release_store import read_json, write_json

ZONES = {'日本時間': timezone(timedelta(hours=9)), 'タイ時間': timezone(timedelta(hours=7))}
CHANNEL = re.compile(r'UC[A-Za-z0-9_-]{22}\Z')
VIDEO = re.compile(r'[A-Za-z0-9_-]{11}\Z')


MAX_FAVORITES = 8


def official_channels(people=None):
    catalog = read_json(Path(__file__).with_name('official-channels.json'))['channels']
    result = {name: entry['url'] for name, entry in catalog.items()}
    def normalize(text):
        return ''.join(unicodedata.normalize('NFKC', text).casefold().split())
    aliases = {}
    for name, entry in catalog.items():
        for alias in (name, entry.get('en', '')):
            if alias:
                aliases[normalize(alias)] = entry['url']
        if entry.get('en', '').split()[:1] in (['Fuwawa'], ['Mococo']):
            aliases[normalize(entry['en'].split()[0])] = entry['url']
    for key, person in (people or {}).items():
        for alias in (key, person.get('ja', ''), person.get('en', '')):
            if normalize(alias) in aliases:
                result[key] = aliases[normalize(alias)]
                break
    return result


def bounds(days, zone, now=None):
    today = (now or datetime.now(UTC)).astimezone(zone).date()
    return today - timedelta(days=days - 1), today + timedelta(days=1)


def channel_filter(value):
    value = value.strip()
    if value.startswith(('https://', 'http://')):
        parsed = urlparse(value)
        if parsed.hostname not in ('youtube.com', 'www.youtube.com', 'm.youtube.com'):
            raise ValueError('YouTubeチャンネルのURLを指定してください。')
        parts = unquote(parsed.path).strip('/').split('/')
        value = parts[1] if len(parts) >= 2 and parts[0] == 'channel' else parts[0]
    if CHANNEL.fullmatch(value):
        return {'id': value}
    if value.startswith('@') and 1 < len(value) <= 100 and not any(c in value for c in '/?# '):
        return {'forHandle': value}
    raise ValueError('チャンネルURL（/@名前 または /channel/UC…）、@ハンドル、UCから始まるIDを指定してください。')


def resolve_channel(client, profile, value):
    items = client.get('channels', part='snippet,contentDetails', **channel_filter(value)).get('items', [])
    if not items:
        raise ValueError(f'{profile}: チャンネルが見つかりません。')
    item = items[0]
    return {'profile': profile, 'id': item['id'], 'title': item['snippet']['title'],
            'uploads': item['contentDetails']['relatedPlaylists']['uploads'], 'input': value}


def holodule_ids(path):
    cache = read_json(path)
    if time.time() - cache.get('time', 0) < 900:
        return cache.get('ids', [])
    request = urllib.request.Request('https://schedule.hololive.tv/',
                                     headers={'User-Agent': 'ClipDLStudio/0.1 (calendar)'})
    with urllib.request.urlopen(request, timeout=20) as response:
        html = response.read(4_000_001)
    if len(html) > 4_000_000:
        raise ValueError('ホロジュールの応答が大きすぎます。')
    ids = list(dict.fromkeys(re.findall(r'https://www\.youtube\.com/watch\?v=([\w-]{11})(?=["&])',
                                       html.decode('utf-8'))))
    if not ids:
        raise ValueError('ホロジュールから配信リンクを取得できませんでした。')
    write_json(path, {'time': time.time(), 'ids': ids})
    return ids


def event_from_video(item, allowed):
    snippet = item.get('snippet', {})
    channel = snippet.get('channelId')
    if channel not in allowed or not VIDEO.fullmatch(item.get('id', '')):
        return None
    live = item.get('liveStreamingDetails', {})
    stamp = live.get('actualStartTime') or live.get('scheduledStartTime') or snippet.get('publishedAt')
    if not stamp:
        return None
    try:
        when = datetime.fromisoformat(stamp)
        if when.tzinfo is None:
            return None
    except ValueError:
        return None
    state = snippet.get('liveBroadcastContent')
    status = ('配信予定' if state == 'upcoming' else '配信中' if state == 'live'
              else '配信済み' if live.get('actualStartTime') else '動画')
    thumbnails = snippet.get('thumbnails', {})
    return {'id': item['id'], 'channel': channel, 'title': snippet.get('title', ''),
            'time': when.isoformat(), 'status': status,
            'thumbnail': (thumbnails.get('medium') or thumbnails.get('default') or {}).get('url', '')}


def fetch_events(client, channels, schedule_fetch, now=None):
    """Bound requests, verify ownership with videos.list, and expose incomplete fetches."""
    allowed = {c['id'] for c in channels}
    ids, warnings = [], []
    cutoff = (now or datetime.now(UTC)) - timedelta(days=17)
    for channel in channels:
        token = None
        for page in range(4):
            params = {'part': 'contentDetails', 'playlistId': channel['uploads'], 'maxResults': 50}
            if token:
                params['pageToken'] = token
            response = client.get('playlistItems', **params)
            items = response.get('items', [])
            ids.extend(x.get('contentDetails', {}).get('videoId', '') for x in items)
            token = response.get('nextPageToken')
            dates = [x.get('contentDetails', {}).get('videoPublishedAt') for x in items]
            dated = [datetime.fromisoformat(x) for x in dates if x]
            if not token or (dated and len(dated) == len(items) and max(dated) < cutoff):
                break
            if page == 3:
                warnings.append(f"{channel['profile']}: 直近200件まで取得（一部未取得の可能性）")
    try:
        ids.extend(schedule_fetch())
    except (OSError, ValueError) as error:
        warnings.append(f'予定の補完に失敗: {error}')
    ids = list(dict.fromkeys(x for x in ids if VIDEO.fullmatch(x)))
    events = []
    for start in range(0, len(ids), 50):
        response = client.get('videos', part='snippet,liveStreamingDetails', id=','.join(ids[start:start+50]))
        for item in response.get('items', []):
            event = event_from_video(item, allowed)
            if event and datetime.fromisoformat(event['time']) >= cutoff:
                events.append(event)
    return sorted(events, key=lambda x: x['time']), warnings


def make_client(path):
    from clip_downloader.youtube_account import YouTubeAccount, read_client
    if not path:
        raise ValueError('先に「YouTube連携」でOAuth JSONを指定し、接続してください。')
    client = YouTubeAccount(read_client(path))
    if not client.token:
        raise ValueError('先に「YouTube連携」でGoogleアカウントに接続してください。')
    return client


class CalendarTab:
    def __init__(self, notebook, state_path, oauth_path, add_urls, queue_urls):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk = tk, ttk
        self.path, self.oauth_path = Path(state_path), oauth_path
        self.add_urls, self.queue_urls = add_urls, queue_urls
        try:
            self.state = read_json(self.path)
            if not isinstance(self.state, dict):
                self.state = {}
        except (OSError, ValueError):
            self.state = {}
        self.state.setdefault('channels', [])
        self.state.setdefault('notes', {})
        self.state.setdefault('events', [])
        self.results = queue.SimpleQueue()
        self.busy, self.closed, self.selected = False, False, None
        self.images, self.switches = [], {}
        self.frame = ttk.Frame(notebook, padding=8)
        self.timer = self.frame.winfo_toplevel()
        notebook.add(self.frame, text='カレンダー')
        notebook.insert(0, self.frame)
        self.frame.bind('<Destroy>', self.destroy, add='+')
        toolbar = ttk.Frame(self.frame)
        toolbar.pack(fill='x')
        ttk.Label(toolbar, text='過去').pack(side='left')
        self.days = tk.StringVar(value=str(self.state.get('days', 7)))
        if self.days.get() not in ('7', '14'):
            self.days.set('7')
        picker = ttk.Combobox(toolbar, textvariable=self.days, values=('7', '14'), width=3, state='readonly')
        picker.pack(side='left', padx=4)
        picker.bind('<<ComboboxSelected>>', self.options_changed)
        ttk.Label(toolbar, text='日（今日を含む）＋明日').pack(side='left')
        self.zone = tk.StringVar(value=self.state.get('zone', '日本時間'))
        if self.zone.get() not in ZONES:
            self.zone.set('日本時間')
        picker = ttk.Combobox(toolbar, textvariable=self.zone, values=tuple(ZONES), width=8, state='readonly')
        picker.pack(side='left', padx=8)
        picker.bind('<<ComboboxSelected>>', self.options_changed)
        self.refresh_button = ttk.Button(toolbar, text='配信情報を更新', command=self.refresh)
        self.refresh_button.pack(side='right')
        self.config_button = ttk.Button(toolbar, text='推しを設定（最大8人）', command=self.configure)
        self.config_button.pack(side='right', padx=6)
        self.filters = ttk.Frame(self.frame)
        self.filters.pack(fill='x', pady=8)
        self.status = tk.StringVar(value='推しを設定して「配信情報を更新」を押してください。')
        ttk.Label(self.frame, textvariable=self.status, wraplength=850).pack(fill='x')
        body = ttk.Frame(self.frame)
        body.pack(fill='both', expand=True, pady=6)
        self.canvas = tk.Canvas(body, highlightthickness=0, yscrollincrement=24)
        self.wheel_tag = 'CalendarWheel' + str(id(self))
        self.wheel_remainder = 0
        self.frame.bind_class(self.wheel_tag, '<MouseWheel>', self.wheel)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(1, weight=1)
        self.header = tk.Canvas(body, height=42, highlightthickness=0)
        self.dates = tk.Canvas(body, width=86, highlightthickness=0, yscrollincrement=24)
        ttk.Label(body, text='日付 / 推し', anchor='center').grid(row=0, column=0, sticky='nsew')
        self.header.grid(row=0, column=1, sticky='ew')
        self.dates.grid(row=1, column=0, sticky='ns')
        self.canvas.grid(row=1, column=1, sticky='nsew')
        self.vscroll = ttk.Scrollbar(body, orient='vertical', command=self.canvas.yview)
        self.hscroll = ttk.Scrollbar(body, orient='horizontal', command=self.canvas.xview)
        self.vscroll.grid(row=1, column=2, sticky='ns')
        self.hscroll.grid(row=2, column=1, sticky='ew')
        self.canvas.configure(yscrollcommand=self.sync_y, xscrollcommand=self.sync_x)
        self.grid = ttk.Frame(self.canvas)
        self.window = self.canvas.create_window(0, 0, anchor='nw', window=self.grid)
        self.canvas.bind('<Configure>', self.resize)
        for surface in (self.canvas, self.dates, self.header):
            surface.bindtags((self.wheel_tag, *surface.bindtags()))
        details = ttk.LabelFrame(self.frame, text='選択した配信・切り抜き候補', padding=8)
        details.pack(fill='x')
        self.thumbnail = ttk.Label(details)
        self.thumbnail.pack(side='left', padx=(0, 8))
        info = ttk.Frame(details)
        info.pack(fill='both', expand=True)
        self.title = tk.StringVar(value='日付内の配信をクリックしてください。')
        ttk.Label(info, textvariable=self.title, wraplength=650).pack(anchor='w')
        buttons = ttk.Frame(info)
        buttons.pack(fill='x', pady=4)
        ttk.Button(buttons, text='YouTubeで開く', command=self.open_video).pack(side='left')
        ttk.Button(buttons, text='DL欄へ追加', command=self.add_video).pack(side='left', padx=4)
        self.queue_button = ttk.Button(buttons, text='DLキューに追加', command=self.queue_video)
        self.queue_button.pack(side='left')
        self.candidate = tk.BooleanVar()
        ttk.Checkbutton(buttons, text='候補', variable=self.candidate).pack(side='left', padx=8)
        ttk.Button(buttons, text='メモを保存', command=self.save_note).pack(side='right')
        self.note = tk.Text(info, height=2, wrap='word')
        self.note.pack(fill='x')
        self.build_filters()
        self.render()
        self.poll_id = self.timer.after(150, self.poll)
        self.last_day = datetime.now(ZONES[self.zone.get()]).date()
        self.day_id = self.timer.after(60000, self.check_day)
        if self.state.get('fetched_at'):
            self.status.set('保存済みの配信情報を表示中。最終取得: ' + self.state['fetched_at'])

    def destroy(self, event):
        if event.widget == self.frame:
            self.closed = True
            self.frame.unbind_class(self.wheel_tag, '<MouseWheel>')
            for key in ('poll_id', 'day_id'):
                if hasattr(self, key):
                    self.timer.after_cancel(getattr(self, key))

    def check_day(self):
        day = datetime.now(ZONES[self.zone.get()]).date()
        if day != self.last_day:
            self.last_day = day
            self.render()
        self.day_id = self.timer.after(60000, self.check_day)

    def save(self):
        from tkinter import messagebox
        try:
            write_json(self.path, self.state)
            return True
        except OSError as error:
            messagebox.showerror('カレンダーを保存できません', str(error), parent=self.frame)
            return False

    def options_changed(self, _event=None):
        self.state.update(days=int(self.days.get()), zone=self.zone.get(),
                          hidden=[key for key, var in self.switches.items() if not var.get()])
        self.save()
        self.render()

    def build_filters(self):
        from PIL import Image, ImageTk

        from clip_downloader.captions import icon_bytes
        from clip_downloader.characters import profiles
        self.people = profiles()
        for widget in self.filters.winfo_children():
            widget.destroy()
        self.images.clear()
        self.member_icons = {}
        self.switches = {}
        for index, channel in enumerate(self.state['channels']):
            profile = self.people.get(channel['profile'], {})
            variable = self.tk.BooleanVar(value=channel['id'] not in self.state.get('hidden', []))
            self.switches[channel['id']] = variable
            options = {}
            try:
                image = Image.open(io.BytesIO(icon_bytes(profile.get('icon', '')))).convert('RGBA')
                image.thumbnail((24, 24))
                photo = ImageTk.PhotoImage(image)
                self.images.append(photo)
                self.member_icons[channel['id']] = photo
                options.update(image=photo, compound='left')
            except (OSError, ValueError):
                pass
            self.ttk.Checkbutton(self.filters, text=channel['profile'], variable=variable,
                                 command=self.options_changed, **options).grid(row=index // 4, column=index % 4, sticky='w', padx=4, pady=2)
        if not self.switches:
            self.ttk.Label(self.filters, text='未登録：右上の「推しを設定」から登録できます。').pack(anchor='w')

    def sync_y(self, first, last):
        self.vscroll.set(first, last)
        self.dates.yview_moveto(first)

    def sync_x(self, first, last):
        self.hscroll.set(first, last)
        self.header.xview_moveto(first)

    def resize(self, event):
        if getattr(self, 'viewport_width', None) != event.width:
            self.viewport_width = event.width
            self.render()

    def wheel(self, event):
        self.wheel_remainder += -event.delta / 120 * 3
        steps = int(self.wheel_remainder)
        if steps:
            if getattr(event, 'state', 0) & 1:
                self.canvas.xview_scroll(steps, 'units')
            else:
                self.canvas.yview_scroll(steps, 'units')
            self.wheel_remainder -= steps
        return 'break'

    def render(self):
        from tkinter import font
        old_x, old_y = self.canvas.xview()[0], self.canvas.yview()[0]
        for widget in self.grid.winfo_children():
            widget.destroy()
        self.header.delete('all')
        self.dates.delete('all')
        self.card_widgets = []
        zone = ZONES[self.zone.get()]
        first, last = bounds(int(self.days.get()), zone)
        today = last - timedelta(days=1)
        channels = [x for x in self.state['channels'] if x['id'] not in self.state.get('hidden', [])]
        self.display_channels = channels
        allowed = {x['id'] for x in channels}
        by_cell = {}
        for event in self.state['events']:
            if event['channel'] not in allowed:
                continue
            stamp = datetime.fromisoformat(event['time']).astimezone(zone)
            if first <= stamp.date() <= last:
                by_cell.setdefault((stamp.date(), event['channel']), []).append((stamp, event))
        count = max(1, len(channels))
        width = max(self.frame.winfo_pixels('150p'), self.canvas.winfo_width() // count)
        total_width = width * count
        line = font.nametofont('TkDefaultFont', root=self.frame).metrics('linespace')
        card_height = 5 * line + 20
        header_height = max(42, line + 20)
        self.header.configure(height=header_height, scrollregion=(0, 0, total_width, header_height))
        for column, channel in enumerate(channels):
            x = column * width
            self.header.create_rectangle(x, 0, x+width, header_height, fill='#e5edf5', outline='#c4cdd6')
            icon = self.member_icons.get(channel['id'])
            if icon:
                self.header.create_image(x+20, header_height/2, image=icon)
            self.header.create_text(x+(40 if icon else 10), header_height/2,
                                    text=channel['profile'], anchor='w', width=width-48, font='TkDefaultFont')
        y = 0
        self.row_dates = []
        for row in range((last-first).days+1):
            date = first + timedelta(days=row)
            self.row_dates.append(date)
            max_cards = max((len(by_cell.get((date, c['id']), [])) for c in channels), default=0)
            height = max(line*3+16, max_cards * card_height + 12)
            background = '#eaf5ff' if date == today else '#f1f3f5'
            self.dates.create_rectangle(0, y, 86, y+height, fill=background, outline='#c4cdd6')
            suffix = '今日' if date == today else '明日' if date == last else ''
            label = f'{date.month}/{date.day} ({"月火水木金土日"[date.weekday()]})' + ('\n'+suffix if suffix else '')
            self.dates.create_text(43, y+12, text=label, anchor='n', font='TkDefaultFont',
                                   fill='#0867ad' if date == today else '#444444')
            for column in range(count):
                cell = self.ttk.Frame(self.grid, relief='solid', borderwidth=1, padding=5)
                cell.place(x=column*width, y=y, width=width, height=height)
                if not channels:
                    self.ttk.Label(cell, text='表示する推しを選択してください。' if row == 0 else '—').pack(anchor='w')
                    continue
                channel = channels[column]
                color = self.people.get(channel['profile'], {}).get('color', '#71b3d5')
                if not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
                    color = '#71b3d5'
                rows = sorted(by_cell.get((date, channel['id']), []), key=lambda x: x[0])
                if not rows:
                    self.ttk.Label(cell, text='配信情報なし', foreground='#888888').pack(anchor='w', pady=8)
                for stamp, event in rows:
                    marker = '★ ' if self.state['notes'].get(event['id'], {}).get('candidate') else ''
                    title = event['title'][:38] + ('…' if len(event['title']) > 38 else '')
                    self.tk.Frame(cell, background=color, height=3).pack(fill='x')
                    button = self.tk.Button(cell, text=f"{marker}{stamp:%H:%M}  {event['status']}\n{title}",
                                            height=5, anchor='nw', justify='left', relief='flat', padx=3, pady=2,
                                            wraplength=width-24, command=lambda event=event: self.select(event))
                    button.pack(fill='x', pady=(0, 5))
                    self.card_widgets.append(button)
            y += height
        self.canvas.itemconfigure(self.window, width=total_width, height=y)
        self.canvas.configure(scrollregion=(0, 0, total_width, y))
        self.dates.configure(scrollregion=(0, 0, 86, y))
        self.bind_scroll_children(self.grid)
        self.canvas.xview_moveto(old_x)
        self.canvas.yview_moveto(old_y)

    def bind_scroll_children(self, parent):
        # A local bind tag covers labels and empty day cells without hijacking other tabs.
        if self.wheel_tag not in parent.bindtags():
            parent.bindtags((self.wheel_tag, *parent.bindtags()))
        for child in parent.winfo_children():
            self.bind_scroll_children(child)

    def work(self, action, function):
        def worker():
            try:
                self.results.put((action, function(), None))
            except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
                self.results.put((action, None, str(error)))
        threading.Thread(target=worker, daemon=True).start()

    def set_busy(self, busy):
        self.busy = busy
        for button in (self.refresh_button, self.config_button):
            button.configure(state='disabled' if busy else 'normal')

    def refresh(self):
        if self.busy:
            return
        if not self.state['channels']:
            self.configure()
            return
        path, channels = self.oauth_path(), list(self.state['channels'])
        self.set_busy(True)
        self.status.set('配信情報を取得中…（過去分はYouTube、直近の予定はホロジュールで補完）')
        self.work('refresh', lambda: fetch_events(make_client(path), channels,
                  lambda: holodule_ids(self.path.with_name('holodule-cache.json'))))

    def configure(self):
        from clip_downloader.characters import profiles
        if self.busy:
            return
        dialog = self.tk.Toplevel(self.frame)
        dialog.title('推しの設定（最大8人）')
        dialog.transient(self.frame.winfo_toplevel())
        dialog.grab_set()
        self.dialog = dialog
        self.ttk.Label(dialog, text='ホロライブのタレントは選ぶだけで公式チャンネルを自動入力します。空欄は未登録です。').grid(
            row=0, column=0, columnspan=2, padx=12, pady=8)
        self.ttk.Label(dialog, text='キャラクター').grid(row=1, column=0)
        self.ttk.Label(dialog, text='公式チャンネル（自動入力）／その他は手入力').grid(row=1, column=1)
        fields = []
        people = profiles()
        official = official_channels(people)
        choices = sorted(set(people) | set(official))
        self.config_fields = fields
        for i in range(MAX_FAVORITES):
            saved = self.state['channels'][i] if i < len(self.state['channels']) else {}
            who = self.tk.StringVar(value=saved.get('profile', ''))
            url = self.tk.StringVar(value=saved.get('input', saved.get('id', '')))
            picker = self.ttk.Combobox(dialog, textvariable=who, values=['', *choices], state='readonly', width=24)
            picker.grid(row=i+2, column=0, padx=10, pady=4)
            entry = self.ttk.Entry(dialog, textvariable=url, width=55)
            entry.grid(row=i+2, column=1, padx=10, pady=4)
            def fill(_event=None, who=who, url=url, entry=entry):
                entry.configure(state='normal')
                url.set(official.get(who.get(), ''))
                if who.get() in official:
                    entry.configure(state='readonly')
            picker.bind('<<ComboboxSelected>>', fill)
            if who.get() in official:
                fill()
            fields.append((who, url))
        self.config_status = self.tk.StringVar()
        self.ttk.Label(dialog, textvariable=self.config_status, wraplength=650).grid(row=MAX_FAVORITES+2, column=0, columnspan=2, pady=8)
        def submit():
            chosen = [(who.get(), url.get().strip()) for who, url in fields if who.get() or url.get().strip()]
            if any(not who or not url for who, url in chosen):
                self.config_status.set('キャラクターとチャンネルを両方指定してください。')
                return
            if len({who for who, _ in chosen}) != len(chosen):
                self.config_status.set('同じキャラクターは1回だけ登録してください。')
                return
            path = self.oauth_path()
            def resolve():
                if not chosen:
                    return []
                client = make_client(path)
                channels = [resolve_channel(client, who, url) for who, url in chosen]
                if len({c['id'] for c in channels}) != len(channels):
                    raise ValueError('同じチャンネルを重複登録できません。')
                return channels
            self.set_busy(True)
            save_button.configure(state='disabled')
            self.config_status.set('チャンネルを確認中…')
            self.work('configure', resolve)
        save_button = self.ttk.Button(dialog, text='確認して保存', command=submit)
        self.config_save = save_button
        save_button.grid(row=MAX_FAVORITES+3, column=1, sticky='e', padx=10, pady=10)

    def select(self, event):
        if self.selected:
            self.save_note(redraw=False)
        self.selected = event
        self.title.set(event['title'])
        self.thumbnail.configure(image='')
        self.photo = None
        memo = self.state['notes'].get(event['id'], {})
        self.candidate.set(bool(memo.get('candidate')))
        self.note.delete('1.0', 'end')
        self.note.insert('1.0', memo.get('text', ''))
        self.queue_button.configure(state='disabled' if event['status'] in ('配信予定', '配信中') else 'normal')
        def thumbnail():
            url = event.get('thumbnail', '')
            parsed = urlparse(url)
            if parsed.scheme != 'https' or parsed.hostname not in ('i.ytimg.com', 'img.youtube.com'):
                return event['id'], None
            with urllib.request.urlopen(url, timeout=10) as response:
                data = response.read(1_000_001)
            return event['id'], data if len(data) <= 1_000_000 else None
        self.work('thumbnail', thumbnail)

    def save_note(self, redraw=True):
        if not self.selected:
            return
        self.state['notes'][self.selected['id']] = {'candidate': self.candidate.get(),
                                                   'text': self.note.get('1.0', 'end-1c')}
        if self.save() and redraw:
            self.render()
            self.status.set('候補メモを保存しました。')

    def open_video(self):
        if self.selected:
            webbrowser.open('https://www.youtube.com/watch?v=' + self.selected['id'])

    def add_video(self):
        if self.selected:
            self.add_urls(['https://www.youtube.com/watch?v=' + self.selected['id']])

    def queue_video(self):
        if self.selected and self.selected['status'] not in ('配信予定', '配信中'):
            self.queue_urls(['https://www.youtube.com/watch?v=' + self.selected['id']])

    def poll(self):
        from PIL import Image, ImageTk
        while not self.results.empty():
            action, result, error = self.results.get()
            if action == 'thumbnail':
                if not error and self.selected and result[0] == self.selected['id'] and result[1]:
                    try:
                        image = Image.open(io.BytesIO(result[1]))
                        image.thumbnail((144, 81))
                        self.photo = ImageTk.PhotoImage(image)
                        self.thumbnail.configure(image=self.photo)
                    except (OSError, ValueError):
                        pass
                continue
            self.set_busy(False)
            if error:
                self.status.set('更新できませんでした。保存済み情報を表示しています。 ' + error)
                if action == 'configure' and self.dialog.winfo_exists():
                    self.config_status.set(error)
                    self.config_save.configure(state='normal')
                continue
            if action == 'configure':
                if not self.dialog.winfo_exists():
                    continue
                self.state['channels'] = result
                if self.save():
                    self.dialog.destroy()
                    self.build_filters()
                    self.render()
                    self.refresh() if result else self.status.set('推しの登録を解除しました。')
            else:
                events, warnings = result
                self.state.update(events=events, fetched_at=datetime.now().astimezone().strftime('%Y/%m/%d %H:%M %z'))
                self.save()
                self.render()
                self.status.set('最終取得: ' + self.state['fetched_at'] + ' ／ ' + ('・'.join(warnings) if warnings else '更新しました。公開済みの予定のみ表示します。'))
        self.poll_id = self.timer.after(150, self.poll)
