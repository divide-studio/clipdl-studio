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


def search_channels(client, channels, query, tokens=None):
    """Search registered channels across all dates, then verify video ownership."""
    query = query.strip()
    if not query or len(query) > 200:
        raise ValueError('検索キーワードを1〜200文字で入力してください。')
    ids, next_tokens, warnings = [], {}, []
    successes = 0
    for channel in channels:
        cid = channel['id']
        if tokens is not None and cid not in tokens:
            continue
        params = {'part': 'snippet', 'channelId': cid, 'q': query, 'type': 'video',
                  'order': 'relevance', 'maxResults': 20}
        if tokens is not None:
            params['pageToken'] = tokens[cid]
        try:
            response = client.get('search', **params)
            successes += 1
            ids.extend(item.get('id', {}).get('videoId', '') for item in response.get('items', []))
            if response.get('nextPageToken'):
                next_tokens[cid] = response['nextPageToken']
        except (OSError, ValueError, RuntimeError) as error:
            warnings.append(f"{channel['profile']}: {error}")
    if warnings and not successes:
        raise ValueError('検索できませんでした。' + ' / '.join(warnings))
    ids = list(dict.fromkeys(value for value in ids if VIDEO.fullmatch(value)))
    allowed = {c['id'] for c in channels}
    rows = []
    for start in range(0, len(ids), 50):
        response = client.get('videos', part='snippet,liveStreamingDetails', id=','.join(ids[start:start+50]))
        for item in response.get('items', []):
            event = event_from_video(item, allowed)
            if event:
                rows.append(event)
    return rows, next_tokens, warnings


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
        self.config_button = ttk.Button(toolbar, text='チャンネル設定', command=self.configure)
        self.config_button.pack(side='right', padx=6)
        self.status = tk.StringVar(value='「チャンネル設定」で登録し、「配信情報を更新」を押してください。')
        ttk.Label(self.frame, textvariable=self.status, wraplength=self.frame.winfo_pixels('580p')).pack(fill='x')
        self.search_query = tk.StringVar()
        self.search_rows, self.search_tokens = {}, {}
        self.active_query = ''
        self.search_channels_snapshot = []
        searchbar = ttk.Frame(self.frame)
        searchbar.pack(fill='x', pady=(8, 4))
        ttk.Label(searchbar, text='登録チャンネルの動画検索').pack(side='left')
        self.search_entry = ttk.Entry(searchbar, textvariable=self.search_query)
        self.search_entry.pack(side='left', fill='x', expand=True, padx=8)
        self.search_entry.bind('<Return>', lambda _: self.search_registered())
        self.search_button = ttk.Button(searchbar, text='検索', command=self.search_registered)
        self.search_button.pack(side='left')
        self.more_button = ttk.Button(searchbar, text='さらに表示', command=lambda: self.search_registered(more=True), state='disabled')
        self.more_button.pack(side='left', padx=6)
        self.back_button = ttk.Button(searchbar, text='カレンダーに戻る', command=self.back_to_calendar)
        self.back_button.pack(side='left')
        self.search_panel = ttk.Frame(self.frame)
        self.search_table = ttk.Treeview(self.search_panel, columns=('time', 'channel', 'title', 'status'), show='headings', selectmode='browse')
        for key, title, width in (('time', '配信・公開日時', 210), ('channel', 'チャンネル', 150),
                                  ('title', '動画タイトル', 650), ('status', '状態', 85)):
            self.search_table.heading(key, text=title)
            pixels = self.frame.winfo_pixels(f'{width * .75}p')
            self.search_table.column(key, width=pixels, minwidth=70, stretch=key == 'title')
        scroll = ttk.Scrollbar(self.search_panel, orient='vertical', command=self.search_table.yview)
        scroll.pack(side='right', fill='y')
        self.search_table.configure(yscrollcommand=scroll.set)
        self.search_table.pack(fill='both', expand=True)
        self.search_table.bind('<Button-3>', self.popup_search)
        self.search_table.bind('<Double-Button-1>', self.play_search)
        body = ttk.Frame(self.frame)
        self.calendar_body = body
        body.pack(fill='both', expand=True, pady=6)
        self.canvas = tk.Canvas(body, highlightthickness=0, yscrollincrement=24)
        self.wheel_tag = 'CalendarWheel' + str(id(self))
        self.wheel_remainder = 0
        self.frame.bind_class(self.wheel_tag, '<MouseWheel>', self.wheel)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(1, weight=1)
        self.header = tk.Canvas(body, height=42, highlightthickness=0)
        self.dates = tk.Canvas(body, width=self.frame.winfo_pixels('75p'), highlightthickness=0, yscrollincrement=24)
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
        self.mini_players = []
        self.context_menu = tk.Menu(self.frame, tearoff=False)
        for label, command in (('DLキューに追加', self.queue_video),
                               ('YouTubeで開く', self.open_video)):
            self.context_menu.add_command(label=label, command=command)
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
            for player in self.mini_players:
                player.close()
            self.mini_players.clear()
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
        self.state.update(days=int(self.days.get()), zone=self.zone.get())
        self.save()
        self.render()

    def build_filters(self):
        from PIL import Image, ImageTk

        from clip_downloader.captions import icon_bytes
        from clip_downloader.characters import profiles
        self.people = profiles()
        self.images.clear()
        self.member_icons = {}
        self.switches = {}
        for channel in self.state['channels']:
            profile = self.people.get(channel['profile'], {})
            try:
                image = Image.open(io.BytesIO(icon_bytes(profile.get('icon', '')))).convert('RGBA')
                image.thumbnail((24, 24))
                photo = ImageTk.PhotoImage(image)
                self.images.append(photo)
                self.member_icons[channel['id']] = photo
            except (OSError, ValueError):
                pass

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
        date_width = int(self.dates.cget('width'))
        card_height = 5 * line + 20
        header_height = max(42, line + 20)
        self.header.configure(height=header_height, scrollregion=(0, 0, total_width, header_height))
        for column, channel in enumerate(channels):
            x = column * width
            self.header.create_rectangle(x, 0, x+width, header_height, fill='#eeeeef', outline='#dddddf')
            icon = self.member_icons.get(channel['id'])
            if icon:
                self.header.create_image(x+20, header_height/2, image=icon)
            self.header.create_text(x+(40 if icon else 10), header_height/2,
                                    text=channel['profile'], anchor='w', width=width-48, font='TkDefaultFont', fill='#252525')
        y = 0
        self.row_dates = []
        for row in range((last-first).days+1):
            date = last - timedelta(days=row)
            self.row_dates.append(date)
            max_cards = max((len(by_cell.get((date, c['id']), [])) for c in channels), default=0)
            height = max(line*3+16, max_cards * card_height + 12)
            background = '#e3f0e9' if date == today else '#ffffff'
            self.dates.create_rectangle(0, y, date_width, y+height, fill=background, outline='#dddddf')
            suffix = '今日' if date == today else '明日' if date == last else ''
            label = f'{date.month}/{date.day} ({"月火水木金土日"[date.weekday()]})' + ('\n'+suffix if suffix else '')
            self.dates.create_text(date_width/2, y+12, text=label, anchor='n', font='TkDefaultFont',
                                   fill='#28583f' if date == today else '#555555')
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
                    stripe = self.tk.Frame(cell, background=color, height=3)
                    stripe.pack(fill='x')
                    stripe.bind('<Button-3>', lambda click, event=event: self.popup_video(click, event))
                    button = self.tk.Button(cell, text=f"{marker}{stamp:%H:%M}  {event['status']}\n{title}",
                                            height=5, anchor='nw', justify='left', relief='flat', padx=3, pady=2,
                                            wraplength=width-24, command=lambda event=event: self.select(event))
                    button.bind('<Button-3>', lambda click, event=event: self.popup_video(click, event))
                    button.bind('<Double-Button-1>', lambda click, event=event: self.play_mini(event))
                    button.pack(fill='x', pady=(0, 5))
                    self.card_widgets.append(button)
            y += height
        self.canvas.itemconfigure(self.window, width=total_width, height=y)
        self.canvas.configure(scrollregion=(0, 0, total_width, y))
        self.dates.configure(scrollregion=(0, 0, date_width, y))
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

    def back_to_calendar(self):
        if self.busy:
            return
        self.search_panel.pack_forget()
        self.calendar_body.pack(fill='both', expand=True, pady=6)
        self.status.set('カレンダーを表示しています。検索対象は登録チャンネル全員・期間指定なしです。')

    def search_registered(self, more=False):
        if self.busy:
            return
        query = self.active_query if more else self.search_query.get().strip()
        if not query or len(query) > 200:
            self.status.set('検索キーワードを1〜200文字で入力してください。')
            return
        channels = self.search_channels_snapshot if more else list(self.state['channels'])
        if not channels:
            self.status.set('先に「チャンネル設定」で登録してください。')
            return
        if more and not self.search_tokens:
            return
        self.pending_search = (query, channels)
        path = self.oauth_path()
        tokens = dict(self.search_tokens) if more else None
        self.set_busy(True)
        self.status.set(f'「{query}」を登録{len(channels)}チャンネルから検索中…（過去動画を含む・期間指定なし）')
        self.work('search_more' if more else 'search', lambda: search_channels(make_client(path), channels, query, tokens))

    def show_search_results(self):
        self.search_table.delete(*self.search_table.get_children())
        names = {c['id']: c['profile'] for c in self.search_channels_snapshot}
        for row in sorted(self.search_rows.values(), key=lambda row: row['time'], reverse=True):
            stamp = datetime.fromisoformat(row['time']).astimezone(ZONES[self.zone.get()])
            self.search_table.insert('', 'end', iid=row['id'], values=(stamp.strftime('%Y/%m/%d %H:%M'),
                                     names.get(row['channel'], ''), row['title'], row['status']))
        self.calendar_body.pack_forget()
        self.search_panel.pack(fill='both', expand=True, pady=6)
        self.more_button.configure(state='normal' if self.search_tokens else 'disabled')

    def popup_search(self, click):
        row = self.search_table.identify_row(click.y)
        if self.search_table.identify_region(click.x, click.y) != 'cell' or row not in self.search_rows:
            return
        self.search_table.selection_set(row)
        return self.popup_video(click, self.search_rows[row])

    def play_search(self, click):
        row = self.search_table.identify_row(click.y)
        if self.search_table.identify_region(click.x, click.y) == 'cell' and row in self.search_rows:
            return self.play_mini(self.search_rows[row])

    def set_busy(self, busy):
        self.busy = busy
        for button in (self.refresh_button, self.config_button, self.search_button, self.back_button):
            button.configure(state='disabled' if busy else 'normal')
        self.more_button.configure(state='normal' if not busy and self.search_tokens else 'disabled')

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
        dialog.title('チャンネル設定（最大8人）')
        dialog.transient(self.frame.winfo_toplevel())
        dialog.grab_set()
        self.dialog = dialog
        self.ttk.Label(dialog, text='ホロライブのタレントは選ぶだけで公式チャンネルを自動入力します。空欄は未登録です。').grid(
            row=0, column=0, columnspan=3, padx=12, pady=8)
        self.ttk.Label(dialog, text='キャラクター').grid(row=1, column=0)
        self.ttk.Label(dialog, text='公式チャンネル（自動入力）／その他は手入力').grid(row=1, column=1)
        self.ttk.Label(dialog, text='表示').grid(row=1, column=2)
        self.config_visible = []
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
            visible = self.tk.BooleanVar(value=saved.get('id') not in self.state.get('hidden', []))
            self.config_visible.append(visible)
            self.ttk.Checkbutton(dialog, variable=visible).grid(row=i+2, column=2, padx=12)
            fields.append((who, url))
        original = [(who.get(), url.get().strip()) for who, url in fields if who.get() or url.get().strip()]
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
            self.config_hidden_profiles = {who.get() for (who, _), visible in zip(fields, self.config_visible) if not visible.get()}
            if chosen == original:
                self.state['hidden'] = [c['id'] for c in self.state['channels'] if c['profile'] in self.config_hidden_profiles]
                if self.save():
                    dialog.destroy()
                    self.render()
                    self.status.set('チャンネルの表示設定を保存しました。')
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
        self.selected = event

    def popup_video(self, click, event):
        self.select(event)
        self.context_menu.entryconfigure(0, state='disabled' if event['status'] in ('配信予定', '配信中') else 'normal')
        try:
            self.context_menu.tk_popup(click.x_root, click.y_root)
        finally:
            self.context_menu.grab_release()
        return 'break'

    def play_mini(self, event):
        from clip_downloader.player import YouTubeMiniPlayer
        self.select(event)
        try:
            for player in self.mini_players:
                player.closing.set()
            self.mini_players.append(YouTubeMiniPlayer(event['id'], event['title']))
            self.status.set('YouTubeをミニウィンドウで開きました。再生が始まらない場合は再生ボタンを押してください。')
        except (OSError, RuntimeError, ValueError) as error:
            self.status.set(str(error))
        return 'break'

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
        for player in list(self.mini_players):
            for kind, message in player.poll():
                if kind == 'error':
                    self.status.set(message)
            if player.finished:
                player.close()
                self.mini_players.remove(player)
        while not self.results.empty():
            action, result, error = self.results.get()
            self.set_busy(False)
            if error:
                self.status.set(('検索に失敗しました。前の表示を維持しています。 ' if action.startswith('search')
                                 else '更新できませんでした。保存済み情報を表示しています。 ') + error)
                if action == 'configure' and self.dialog.winfo_exists():
                    self.config_status.set(error)
                    self.config_save.configure(state='normal')
                continue
            if action in ('search', 'search_more'):
                self.active_query, self.search_channels_snapshot = self.pending_search
                rows, self.search_tokens, warnings = result
                if action == 'search':
                    self.search_rows = {}
                self.search_rows.update({row['id']: row for row in rows})
                self.show_search_results()
                self.status.set(f'「{self.active_query}」: {len(self.search_rows)}件（登録チャンネル全員・期間指定なし／配信・公開日時順）'
                                + (' ／ ' + '・'.join(warnings) if warnings else ''))
                continue
            if action == 'configure':
                if not self.dialog.winfo_exists():
                    continue
                self.state['channels'] = result
                self.state['hidden'] = [c['id'] for c in result if c['profile'] in self.config_hidden_profiles]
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
