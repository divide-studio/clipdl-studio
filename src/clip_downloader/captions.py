"""Bilingual captions in source-video time, shared by preview and final render."""
import base64
import io
import json
import math
import re
from functools import cache
from pathlib import Path

from PIL import Image, ImageFont, ImageOps

from clip_downloader.speaker_colors import COLORS


def validate_anchor(anchor):
    if (not isinstance(anchor, list) or len(anchor) != 2
            or any(type(n) not in (float, int) or not 0 <= n <= 1 for n in anchor)):
        raise ValueError('字幕の配置座標を確認してください。')


def caption_track(data):
    if data is None:
        return None
    if not isinstance(data, dict):
        raise TypeError('字幕設定が不正です。')
    mode, position, size = data['mode'], data['position'], data['size']
    if not re.fullmatch(r'#[a-fA-F0-9]{6}', data.get('panelColor', '#060a11')):
        raise ValueError('字幕背景色を確認してください。')
    if 'cropX' in data and (type(data['cropX']) is not int or not 0 <= data['cropX'] <= 100):
        raise ValueError('縦型の切り抜き位置を確認してください。')
    effects = data.get('effects', [])
    if not isinstance(effects, list) or len(effects) > 100:
        raise ValueError('演出は100件までです。')
    for effect in effects:
        if (not isinstance(effect, dict) or effect.get('kind') not in ('zoom', 'chime')
                or type(effect.get('at')) not in (int, float) or not 0 <= effect['at'] <= 1e9
                or (effect['kind'] == 'zoom' and (type(effect.get('seconds')) not in (int, float)
                                                or not 0.1 <= effect['seconds'] <= 60))):
            raise ValueError('演出の種類・時刻・長さを確認してください。')
    if (mode not in ('off', 'ja', 'en', 'both') or position not in ('top', 'bottom')
            or size not in (26, 34, 44)):
        raise ValueError('字幕の表示設定を確認してください。')
    if not isinstance(data.get('sectionTitle', ''), str) or len(data.get('sectionTitle', '')) > 100:
        raise ValueError('区間タイトルは100文字以内で指定してください。')
    if not isinstance(data.get('showIcons', True), bool):
        raise TypeError('アイコン表示の設定を確認してください。')
    if not isinstance(data.get('playbackPreviewOnly', True), bool):
        raise TypeError('TL追従の設定を確認してください。')
    if not isinstance(data.get('hideHiddenTL', False), bool):
        raise TypeError('非表示TLの一覧設定を確認してください。')
    points = data.get('thumbnail_reference_times', [])
    if (not isinstance(points, list) or len(points) > 100
            or any(type(t) not in (int, float) or not math.isfinite(t) or not 0 <= t <= 1e9 for t in points)):
        raise ValueError('サムネ参考ポイントは有効な時刻を100件以内で指定してください。')
    order = data.get('speakerOrder', [])
    if (not isinstance(order, list) or len(order) > 256
            or any(not isinstance(name, str) or not name.strip() or len(name) > 80 for name in order)
            or len(set(order)) != len(order)):
        raise ValueError('話者の数字キー設定が不正です。')
    positions = data.get('speakerPositions', {})
    if (not isinstance(positions, dict) or len(positions) > 256
            or any(not isinstance(name, str) or len(name) > 80 or value not in ('top', 'bottom')
                   for name, value in positions.items())):
        raise ValueError('話者の字幕位置を確認してください。')
    characters = data.get('characters', {})
    if not isinstance(characters, dict) or len(characters) > 1024:
        raise ValueError('キャラクター設定が不正です。')
    for name, entry in characters.items():
        if (not isinstance(name, str) or not isinstance(entry, dict)
                or not re.fullmatch(r'#[0-9a-fA-F]{6}', entry.get('color', ''))
                or any(not isinstance(entry.get(k), str) or len(entry[k]) > 80 for k in ('ja', 'en'))):
            raise ValueError('キャラクター名または色が不正です。')
    intro = data.get('intro', {'title': '', 'ids': []})
    if (not isinstance(intro, dict) or not isinstance(intro.get('title'), str)
            or not isinstance(intro.get('description', ''), str)
            or len(intro.get('description', '')) > 1000
            or any(not isinstance(intro.get(k, ''), str) or len(intro.get(k, '')) > 4000
                   for k in ('title_en', 'description_en'))
            or len(intro['title']) > 4000 or not isinstance(intro.get('ids'), list)
            or len(intro['ids']) > 10
            or any(not isinstance(value, str) or len(value) > 80 for value in intro['ids'])):
        raise ValueError('イントロのタイトルまたはTL指定を確認してください。')
    if not isinstance(data.get('outro', False), bool):
        raise TypeError('アウトロ設定が不正です。')
    rows = data['rows']
    if not isinstance(rows, list) or len(rows) > 10000:
        raise ValueError('字幕は1万件までです。')
    icons = data.get('icons', {})
    if not isinstance(icons, dict) or len(icons) > 256:
        raise ValueError('話者アイコンが多すぎます。')
    for name, encoded in icons.items():
        if not isinstance(name, str) or len(name) > 80:
            raise ValueError('話者名が不正です。')
        icon_bytes(encoded)
    anchors = data.get('speakerAnchors', {})
    if (not isinstance(anchors, dict) or len(anchors) > 256
            or any(not isinstance(name, str) or not 1 <= len(name) <= 80 for name in anchors)):
        raise ValueError('話者の配置を確認してください。')
    for anchor in anchors.values():
        validate_anchor(anchor)
    reference_times = set(points)
    for row in rows:
        if isinstance(row, dict) and not isinstance(row.get('highlight', False), bool):
            raise TypeError('注目シーンの設定を確認してください。')
        if isinstance(row, dict) and 'thumbnailAt' in row:
            time = row['thumbnailAt']
            if type(time) not in (int, float) or not math.isfinite(time) or not 0 <= time <= 1e9:
                raise ValueError('サムネ参照シーンの時刻を確認してください。')
            reference_times.add(time)
            if len(reference_times) > 100:
                raise ValueError('参考ポイントは100件までです。')
        if isinstance(row, dict) and not isinstance(row.get('hidden', False), bool):
            raise TypeError('字幕の非表示設定を確認してください。')
        if (not isinstance(row, dict)
                or not all(type(row[k]) in (int, float) and math.isfinite(row[k])
                           for k in ('start', 'end'))
                or not isinstance(row.get('speaker', ''), str) or len(row.get('speaker', '')) > 80
                or not 0 <= row['start'] < row['end']
                or any(not isinstance(row[k], str) or len(row[k]) > 4000 for k in ('ja', 'en'))):
            raise ValueError('字幕の時刻または本文を確認してください。')
        if 'anchor' in row:
            validate_anchor(row['anchor'])
    return data


def caption_sources(source):
    """Offer only analyses of the selected, unchanged local media."""
    source = Path(source).resolve()
    stat = source.stat()
    options = []
    for path in sorted(source.parent.glob('analysis/*/analysis.json'), reverse=True):
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            matches = any(Path(data.get(prefix+'file', '')).resolve() == source
                          and data.get(prefix+'size', stat.st_size) == stat.st_size
                          and data.get(prefix+'mtime_ns', stat.st_mtime_ns) == stat.st_mtime_ns
                          for prefix in ('original_source_', 'source_'))
            if not matches or data.get('kind') != 'whisper_analysis':
                continue
            for result in sorted(path.parent.glob('studio/*/result.json')):
                options.append((f'{path.parent.name} / Studio {result.parent.name[:8]}', result))
            options.append((f'{path.parent.name} / 文字起こし', path))
        except (OSError, ValueError, TypeError, AttributeError):
            continue
    return options


def import_rows(path):
    studio = path.name == 'result.json'
    segments = json.loads(path.read_text(encoding='utf-8'))['segments']
    rows = [{**({'source_id': row['id']} if isinstance(row.get('id'), str) else {}),
             'start': row['start'], 'end': row['end'],
             'ja': row['source_text' if studio else 'text'],
             'en': (row.get('translations') or {}).get('en', ''),
             **({'speaker': speaker} if isinstance(speaker := (
                 row.get('speaker_name') or row.get('speaker') or row.get('speaker_id')), str) and speaker else {})}
            for row in segments if not row.get('hidden') and not row.get('commentary_only')]
    for row in segments if studio else ():
        if row.get('hidden'):
            continue
        ja = row.get('commentary_text') or ''
        en = (row.get('commentary_translations') or {}).get('en') or ''
        if ja.strip() or en.strip():
            rows.append({'start': row['start'], 'end': row['end'], 'ja': ja, 'en': en,
                         'commentary_only': True})
    caption_track({'rows': rows, 'mode': 'both', 'position': 'bottom', 'size': 44})
    return rows


def ass_time(seconds):
    centis = round(seconds * 100)
    return f'{centis//360000}:{centis//6000%60:02}:{centis//100%60:02}.{centis%100:02}'


def ass_text(text):
    # Prevent user text from becoming ASS overrides or literal backslash commands.
    return (text.strip().replace('\\', '\\\u2060').replace('{', r'\{').replace('}', r'\}')
            .replace('\r\n', '\n').replace('\r', '\n').replace('\n', r'\N'))


@cache
def caption_font(size):
    try:
        return ImageFont.truetype('meiryob.ttc', size)
    except OSError:
        return ImageFont.load_default(size=size)


def wrapped_caption(text, font, width):
    lines = []
    for paragraph in text.splitlines():
        line = ''
        for token in re.findall(r'\s+|[!-~]+|.', paragraph):
            if font.getlength(line + token) <= width:
                line += token
                continue
            if line.strip():
                lines.append(line.rstrip())
            line = token.lstrip()
            if font.getlength(line) <= width:
                continue
            line = ''
            for char in token.lstrip():
                if line and font.getlength(line + char) > width:
                    lines.append(line)
                    line = ''
                line += char
        lines.append(line.rstrip())
    return '\n'.join(lines)


def panel_path(width, height, radius=18.667):
    r = min(radius, width/2, height/2)
    k = r*.55228475
    return (f'm {r} 0 l {width-r} 0 b {width-r+k} 0 {width} {r-k} {width} {r} '
            f'l {width} {height-r} b {width} {height-r+k} {width-r+k} {height} {width-r} {height} '
            f'l {r} {height} b {r-k} {height} 0 {height-r+k} 0 {height-r} '
            f'l 0 {r} b 0 {r-k} {r-k} 0 {r} 0')


def intro_text(track, key):
    intro = track.get('intro', {})
    ja, en = intro.get(key, ''), intro.get(key + '_en', '')
    if track['mode'] == 'en':
        return en or ja
    if track['mode'] == 'both':
        return '\n'.join(value for value in (en, ja) if value)
    return ja


INTRO_LIMITS = {'description': 80, 'description_en': 160}
INTRO_MIN_TITLE_SIZE = 32
INTRO_MAX_TITLE_SIZE = 44


def title_layout(title, description, width):
    if not math.isfinite(width) or not 200 <= width <= 10000:
        raise ValueError('動画の縦横比を確認してください。')
    for size in range(INTRO_MAX_TITLE_SIZE, INTRO_MIN_TITLE_SIZE-1, -1):
        body_size = max(24, round(size * .64))
        heading = wrapped_caption(title, caption_font(size), width*.76)
        body = wrapped_caption(description, caption_font(body_size), width*.76) if description else ''
        heading_height = len(heading.splitlines())*size*1.25
        body_height = len(body.splitlines())*body_size*1.3 if body else 0
        total = heading_height + (24 if body else 0) + body_height
        if total <= 480:
            return {'title': heading, 'description': body, 'size': size, 'bodySize': body_size,
                    'titleY': (720-total)/2, 'bodyY': (720-total)/2+heading_height+24,
                    'width': width}
    raise ValueError('読みやすさのため見出しは32px（720p基準）未満にしません。このサイズでは枠に収まらないため、タイトル・解説を短くするか余分な改行を減らしてください。')


def intro_layout(track, width):
    if not isinstance(track, dict):
        raise TypeError('イントロ設定を確認してください。')
    intro = track.get('intro', {})
    labels = {'title': '日本語タイトル', 'description': '日本語解説',
              'title_en': '英語タイトル', 'description_en': '英語解説'}
    for key, limit in INTRO_LIMITS.items():
        if len(intro.get(key, '')) > limit:
            raise ValueError(f'{labels[key]}は{limit}文字以内にしてください（現在{len(intro[key])}文字）。')
    return title_layout(intro_text(track, 'title'), intro_text(track, 'description'), width)


def row_languages(track, row):
    if row.get('commentary_only') and track['mode'] in ('both', 'en'):
        return ('en',) if row.get('en', '').strip() else ('ja',)
    return ('en', 'ja') if track['mode'] == 'both' else (track['mode'],)


def panel_origin(track, row, width, height, elapsed):
    """Store fractions of available travel so different aspect ratios keep panels in frame."""
    anchor = row.get('anchor') or track.get('speakerAnchors', {}).get(row.get('speaker'))
    if anchor:
        return width*.296*anchor[0], max(0, 720-height)*anchor[1]
    edge = track.get('speakerPositions', {}).get(row.get('speaker'), track['position'])
    top = (edge == 'top') != bool(row.get('commentary_only'))
    return width*.148, section_top(track, width, elapsed) if top else max(720*.04, 720*.96-height)


def display_rows(track):
    """End a caption when the next visible caption in its lane begins."""
    lanes = {True: [], False: []}
    if track['mode'] == 'off':
        return []
    for row in track['rows']:
        if row.get('hidden'):
            continue
        if not any(row.get(lang, '').strip() for lang in row_languages(track, row)):
            continue
        top = (track.get('speakerPositions', {}).get(row.get('speaker'), track['position']) == 'top') != bool(row.get('commentary_only'))
        lanes[top].append(row)
    result = []
    for rows in lanes.values():
        rows = sorted(rows, key=lambda row: row['start'])
        for i, row in enumerate(rows):
            end = min(row['end'], rows[i+1]['start']) if i+1 < len(rows) else row['end']
            if end > row['start']:
                result.append(dict(row, end=end))
    return result


def caption_lines(track, row, width):
    """Measure each language at its actual size, before allocating the panel."""
    spoken = bool(track.get('icons', {}).get(row.get('speaker'))) and track.get('showIcons', True)
    available = width * (.624 if spoken else .684) - 4
    lines = []
    for lang in row_languages(track, row):
        if not row.get(lang, '').strip():
            continue
        size = track['size'] * (.75 if lang == 'ja' and track['mode'] == 'both' else 1)
        font = caption_font(round(size))
        # libass sizes Meiryo by ascent+descent; Pillow/CSS use its em size.
        # Convert measurements, not the rendered font size, to center the actual glyphs.
        ascent, descent = font.getmetrics()
        metric_scale = size / (ascent + descent)
        for text in wrapped_caption(row[lang], font, available).split('\n'):
            lines.append({'text': text, 'lang': lang, 'size': size,
                          'width': font.getlength(text)*metric_scale, 'height': size})
    return lines


def section_top(track, width, elapsed=0):
    return 92 if track.get('sectionTitle', '').strip() and elapsed < 3 else 720*.04


def section_rows(track, start, end):
    rows = display_rows(track)
    boundary = start + 3
    if not track.get('sectionTitle', '').strip() or boundary >= end:
        return rows
    result = []
    for row in rows:
        if row['start'] < boundary < row['end']:
            result.extend((dict(row, end=boundary), dict(row, start=boundary)))
        else:
            result.append(row)
    return result


def write_ass(path, track, start, end, width=1280, *, centered=False):
    if not track or (track['mode'] == 'off' and not track.get('sectionTitle', '').strip()):
        return False
    scale = 1
    alignment = 8 if track['position'] == 'top' else 2
    events = []
    heading = track.get('sectionTitle', '').strip() if not centered else ''
    if heading:
        height, size = 88, 48
        font = caption_font(size)
        limit = width*(1-64/1920)
        heading = heading.replace('\n', ' ').replace('\r', ' ')
        if font.getlength(heading) > limit:
            while heading and font.getlength(heading+'…') > limit:
                heading = heading[:-1]
            heading += '…'
        period = f'{ass_time(0)},{ass_time(min(3, end-start))},Default,,0,0,0,,'
        events.append('Dialogue: 3,' + period + r'{\an7\pos(0,0)\bord0\shad0\1c&H110A06&\1a&H59&\p1}'
                      + f'm 0 0 l {width} 0 {width} {height} 0 {height}')
        events.append('Dialogue: 4,' + period + rf'{{\an5\pos({width/2},{height/2})\fs{size}\bord0\shad0\1c&HFFFFFF&}}'
                      + ass_text(heading))
    for row in ([] if track['mode'] == 'off' else section_rows(track, start, end)):
        a, b = max(start, row['start']) - start, min(end, row['end']) - start
        if centered:
            if b <= a:
                continue
            layout = track.get('titleLayout') or title_layout(row['ja'], track.get('titleDescription', ''), width)
            prefix = f'Dialogue: 0,{ass_time(a)},{ass_time(b)},Default,,0,0,0,,'
            events.append(prefix + r'{\an7\pos(0,0)\bord0\shad0\1c&HFDF8EE&\1a&H61&\p1}' + f'm 0 0 l {width} 0 {width} 720 0 720')
            events.append(prefix + r'{\an7' + f'\\pos({width*.06},72)' + r'\bord0\shad0\1c&HFFFFFF&\p1}' + panel_path(width*.88, 576, 28))
            for text, font_size, y, spacing in [(layout['title'], layout['size'], layout['titleY'], 1.25),
                                                (layout['description'], layout['bodySize'], layout['bodyY'], 1.3)]:
                for line in text.splitlines():
                    events.append(f'Dialogue: 1,{ass_time(a)},{ass_time(b)},Default,,0,0,0,,'
                                  + r'{\an8' + f'\\pos({width/2},{y})\\fs{font_size}'
                                  + r'\bord0\shad0\1c&H4F2B10&}' + ass_text(line))
                    y += font_size*spacing
            continue

        if b <= a:
            continue
        lines = caption_lines(track, row, width)
        if not lines or ass_time(a) == ass_time(b):
            continue
        spoken = bool(track.get('icons', {}).get(row.get('speaker'))) and track.get('showIcons', True)
        text_width = max(line['width'] for line in lines)
        text_height = sum(line['height'] for line in lines)
        icon_size = min(width*.065, 720*.12)*scale if spoken else 0
        panel_height = max(icon_size, text_height) + 24
        x, panel_y = panel_origin(track, row, width, panel_height, a)
        shape = panel_path(width*.704, panel_height, radius=18.667)
        prefix = f'{ass_time(a)},{ass_time(b)},Default,,0,0,0,,'
        panel_color = track.get('panelColor', '#060a11')
        background = (panel_color[5:7]+panel_color[3:5]+panel_color[1:3]).upper()
        events.append('Dialogue: 0,' + prefix + rf'{{\an7\pos({x:.3f},{panel_y:.3f})\bord0\shad0\1c&H{background}&\1a&H66&\p1}}' + shape)
        if spoken:
            profile = track.get('characters', {}).get(row.get('speaker'), {})
            label = ass_text(profile.get('en') or row['speaker'])
            color = profile.get('color', COLORS.get(row['speaker'], '#ffbd59'))
            bgr = color[5:7]+color[3:5]+color[1:3]
            events.append('Dialogue: 2,' + prefix + rf'{{\an8\pos({x+max(width*.06, icon_size)-icon_size/2:.3f},{panel_y+12+icon_size:.3f})\fs12\bord1\3c&H000000&\1c&H{bgr}&}}{label}')
        left = x + width*(.08 if spoken else .01)
        right = x + width*.694
        text_x = left + max(0, (right-left-text_width)/2)
        text_y = panel_y + (panel_height-text_height)/2
        for line in lines:
            color = track.get('characters', {}).get(row.get('speaker'), {}).get('color', COLORS.get(row.get('speaker'), '#ffbd59')) if line['lang'] == 'en' else '#000000'
            bgr = color[5:7]+color[3:5]+color[1:3]
            rim = 1.85 if line['lang'] == 'en' else 1.35
            # Explicit per-line positions prevent ASS wrapping or mixed-size line boxes
            # from moving the Japanese text independently of its measured background.
            position = rf'\q2\an7\pos({text_x:.3f},{text_y:.3f})\fs{line["size"]}\1c&HFFFFFF&'
            events.append('Dialogue: 1,' + prefix + '{' + position + rf'\3c&H{bgr}&\bord{rim}' + '}' + ass_text(line['text']))
            events.append('Dialogue: 2,' + prefix + '{' + position + r'\3c&HFFFFFF&\bord0.35}' + ass_text(line['text']))
            text_y += line['height']
    if not events:
        return False
    path.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: 720
WrapStyle: 2
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Meiryo,{track['size']*scale},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,2,0,{alignment},{round(width*0.05)},{round(width*0.05)},30,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + '\n'.join(events) + '\n', encoding='utf-8-sig')
    return True


def icon_bytes(encoded):
    if not isinstance(encoded, str) or len(encoded) > 65536:
        raise ValueError('アイコンの画像サイズが不正です。')
    raw = base64.b64decode(encoded, validate=True)
    if (len(raw) < 33 or not raw.startswith(b'\x89PNG\r\n\x1a\n')
            or raw[16:24] != (96).to_bytes(4, 'big') * 2):
        raise ValueError('96pxのPNGアイコンを指定してください。')
    return raw


@cache
def builtin_speakers():
    return json.loads(Path(__file__).with_name('speaker-icons.json').read_text(encoding='utf-8'))


def speaker_catalog(path):
    catalog = builtin_speakers().copy()
    if path is None:
        return catalog
    resources = path.parent / 'resources'
    manifest = resources / 'speaker-visuals.json'
    if not manifest.is_file():
        return catalog
    for entry in json.loads(manifest.read_text(encoding='utf-8')):
        name, filename = entry['names'][0], entry['icon']
        if not filename or Path(filename).name != filename:
            continue
        try:
            with Image.open(resources / 'public' / 'speaker-icons' / filename) as image:
                icon = ImageOps.fit(image.convert('RGBA'), (96, 96), method=Image.Resampling.LANCZOS)
            with io.BytesIO() as buf:
                icon.save(buf, format='PNG')
                catalog[name] = base64.b64encode(buf.getvalue()).decode('ascii')
        except OSError:
            continue
    return catalog


def icon_filter(work, track, start, end, width=1280):
    """Combine timed speaker images with the existing source video in segment-local time."""
    filters = []
    inputs = []
    video = '[0:v:0]'
    if not track or track['mode'] == 'off' or not track.get('showIcons', True):
        return None
    grouped = {}
    for row in section_rows(track, start, end):
        name = row.get('speaker')
        if name not in track.get('icons', {}) or not any(row[k].strip() for k in row_languages(track, row)):
            continue
        a, b = max(start, row['start'])-start, min(end, row['end'])-start
        if b > a:
            lines = caption_lines(track, row, width)
            block = max(min(width*.065,720*.12), sum(line['height'] for line in lines))
            x, y = panel_origin(track, row, width, block+24, a)
            grouped.setdefault((name, x/width+max(.06, min(.065, 720*.12/width)), (y+12)/720), []).append((a, b))
    for index, ((name, x, y), periods) in enumerate(grouped.items()):
        encoded = track['icons'][name]
        periods.sort()
        merged = []
        for a, b in periods:
            if merged and a <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        enabled = '+'.join(f'gte(t,{a:.6f})*lt(t,{b:.6f})' for a, b in merged)
        filename = f'speaker-{index}.png'
        (work / filename).write_bytes(icon_bytes(encoded))
        inputs.append(filename)
        y = f'H*{y:.8f}'
        filters.extend([f'{video}split[base{index}][ref{index}]',
                        (f"[{len(inputs)}:v]format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':"
                        f"a='alpha(X,Y)*clip(W/2-sqrt(pow(X+0.5-W/2,2)+pow(Y+0.5-H/2,2)),0,1)'[round{index}];"
                        f'[round{index}][ref{index}]scale=w=min(rw*0.065\\,rh*0.12):h=ow[badge{index}]'),
                        f"[base{index}][badge{index}]overlay=x=W*{x:.8f}-w:y={y}:enable='{enabled}'[v{index}]"])
        video = f'[v{index}]'
    if not filters:
        return None
    return ';\n'.join(filters), video, inputs
