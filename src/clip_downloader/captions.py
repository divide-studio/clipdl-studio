"""Bilingual captions in source-video time, shared by preview and final render."""
import base64
import io
import json
import math
import re
from functools import cache
from pathlib import Path

from PIL import Image, ImageFont, ImageOps


def caption_track(data):
    if data is None:
        return None
    if not isinstance(data, dict):
        raise TypeError('字幕設定が不正です。')
    mode, position, size = data['mode'], data['position'], data['size']
    if (mode not in ('off', 'ja', 'en', 'both') or position not in ('top', 'bottom')
            or size not in (26, 34, 44)):
        raise ValueError('字幕の表示設定を確認してください。')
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
    for row in rows:
        if (not isinstance(row, dict)
                or not all(type(row[k]) in (int, float) and math.isfinite(row[k])
                           for k in ('start', 'end'))
                or not isinstance(row.get('speaker', ''), str) or len(row.get('speaker', '')) > 80
                or not 0 <= row['start'] < row['end']
                or any(not isinstance(row[k], str) or len(row[k]) > 4000 for k in ('ja', 'en'))):
            raise ValueError('字幕の時刻または本文を確認してください。')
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
    rows = [{'start': row['start'], 'end': row['end'],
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


def write_ass(path, track, start, end, width=1280):
    if not track or track['mode'] == 'off':
        return False
    alignment = 8 if track['position'] == 'top' else 2
    events = []
    languages = ('ja', 'en') if track['mode'] == 'both' else (track['mode'],)
    for row in track['rows']:
        a, b = max(start, row['start']) - start, min(end, row['end']) - start
        if b <= a:
            continue
        font = caption_font(track['size'])
        selected = languages
        if row.get('commentary_only') and track['mode'] == 'both':
            selected = ('en',) if row['en'].strip() else ('ja',)
        text = r'\N'.join(ass_text(wrapped_caption(row[lang], font, width * 0.88))
                          for lang in selected if row[lang].strip())
        if text and row.get('commentary_only'):
            text = (r'{\an2}' if alignment == 8 else r'{\an8}') + text
        if text and b > a and ass_time(a) != ass_time(b):
            events.append(f'Dialogue: 0,{ass_time(a)},{ass_time(b)},Default,,0,0,0,,{text}')
    if not events:
        return False
    path.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: 720
WrapStyle: 0
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Meiryo,{track['size']},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,2,0,{alignment},{round(width*0.05)},{round(width*0.05)},30,1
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


def icon_filter(work, track, start, end):
    """Combine timed speaker images with the existing source video in segment-local time."""
    filters = []
    inputs = []
    video = '[0:v:0]'
    for index, (name, encoded) in enumerate((track or {}).get('icons', {}).items()):
        periods = sorted((max(start, row['start'])-start, min(end, row['end'])-start)
                         for row in track['rows'] if row.get('speaker') == name
                         and row['start'] < end and row['end'] > start)
        if not periods:
            continue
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
        filters.extend([f'{video}split[base{index}][ref{index}]',
                        f'[{len(inputs)}:v][ref{index}]scale=w=rh*0.12:h=ow[badge{index}]',
                        f"[base{index}][badge{index}]overlay=x=W*0.025:y=H*0.04:enable='{enabled}'[v{index}]"])
        video = f'[v{index}]'
    if not filters:
        return None
    return ';\n'.join(filters), video, inputs
