"""Bilingual captions in source-video time, shared by preview and final render."""
import json
import math
from pathlib import Path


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
    for row in rows:
        if (not isinstance(row, dict)
                or not all(type(row[k]) in (int, float) and math.isfinite(row[k])
                           for k in ('start', 'end'))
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
             'en': (row.get('translations') or {}).get('en', '')}
            for row in segments if not row.get('hidden') and not row.get('commentary_only')]
    caption_track({'rows': rows, 'mode': 'both', 'position': 'bottom', 'size': 34})
    return rows


def ass_time(seconds):
    centis = round(seconds * 100)
    return f'{centis//360000}:{centis//6000%60:02}:{centis//100%60:02}.{centis%100:02}'


def ass_text(text):
    # Prevent user text from becoming ASS overrides or literal backslash commands.
    return (text.strip().replace('\\', '\\\u2060').replace('{', r'\{').replace('}', r'\}')
            .replace('\r\n', '\n').replace('\r', '\n').replace('\n', r'\N'))


def write_ass(path, track, start, end):
    if not track or track['mode'] == 'off':
        return False
    alignment = 8 if track['position'] == 'top' else 2
    events = []
    languages = ('ja', 'en') if track['mode'] == 'both' else (track['mode'],)
    for row in track['rows']:
        a, b = max(start, row['start']) - start, min(end, row['end']) - start
        text = r'\N'.join(ass_text(row[lang]) for lang in languages if row[lang].strip())
        if text and b > a and ass_time(a) != ass_time(b):
            events.append(f'Dialogue: 0,{ass_time(a)},{ass_time(b)},Default,,0,0,0,,{text}')
    if not events:
        return False
    path.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720
WrapStyle: 0
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Meiryo,{track['size']},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,2,0,{alignment},40,40,30,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + '\n'.join(events) + '\n', encoding='utf-8-sig')
    return True
