"""Update completed clip names without touching the MP4."""
import json
import math
import os
import tempfile
import uuid
from pathlib import Path


def same_clip(data, source, ranges):
    if not isinstance(data, dict):
        return False
    try:
        return (data.get('kind') == 'local_clip'
                and Path(data['source_file']).resolve() == Path(source).resolve()
                and len(data['requested_ranges']) == len(ranges)
                and all(len(a) == len(b) == 2 and all(
                    math.isfinite(float(x)) and math.isfinite(float(y)) and abs(float(x)-float(y)) < .0001
                    for x, y in zip(a, b)) for a, b in zip(data['requested_ranges'], ranges)))
    except (KeyError, ValueError, TypeError, OSError):
        return False


def read_candidate(path, source, ranges):
    original = path.read_bytes()
    data = json.loads(original)
    if not same_clip(data, source, ranges):
        raise ValueError('元動画または区間構成が一致しません。再度対象を選んでください。')
    output = path.parent / Path(data['output']).name
    if not output.is_file():
        output = Path(data['output'])
    if not output.is_file() or output.stat().st_size != data.get('output_size', output.stat().st_size):
        raise ValueError('結合済みの動画を確認できません。')
    return original, data, output


def matching_clips(source, directory, ranges):
    found = []
    for path in Path(directory).rglob('clip.json'):
        try:
            _, data, output = read_candidate(path, source, ranges)
            found.append((path, data, output))
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return sorted(found, key=lambda item: item[0].stat().st_mtime, reverse=True)


def apply_titles(path, source, ranges, title, titles, expected):
    if (not isinstance(title, str) or len(title) > 100
            or not isinstance(titles, list) or len(titles) != len(ranges)
            or any(not isinstance(t, str) or len(t) > 100 for t in titles)):
        raise ValueError('タイトルは100文字以内で、各区間に対応させてください。')
    original, data, output = read_candidate(path, source, ranges)
    if original != expected:
        raise ValueError('対象の管理情報が更新されています。対象を選び直してください。')
    data.update(title=title.strip() or Path(source).stem, range_titles=titles)
    backup = path.with_name('clip.json.before-titles-' + uuid.uuid4().hex + '.bak')
    backup.write_bytes(original)
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix='.tmp', delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(json.dumps(data, ensure_ascii=False, indent=2).encode('utf-8'))
    try:
        if path.read_bytes() != original:
            raise ValueError('保存直前に管理情報が更新されました。上書きせず中止しました。')
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return str(output)
