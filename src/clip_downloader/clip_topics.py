"""Restore pre-cut topic ranges on the joined video's own timeline."""
import json
import math
from pathlib import Path

from clip_downloader.captions import intro_text


def exported_topics(path):
    path = Path(path).resolve()
    metadata = path.with_name('clip.json')
    try:
        data = json.loads(metadata.read_text(encoding='utf-8'))
        if (data.get('kind') != 'local_clip' or Path(data['output']).name != path.name
                or data.get('output_size', path.stat().st_size) != path.stat().st_size):
            return None
        pairs = data.get('requested_ranges') or [data.get('requested_range')]
        if (not isinstance(pairs, list) or not 1 <= len(pairs) <= 100
                or any(not isinstance(pair, list) or len(pair) != 2
                       or any(type(x) not in (int, float) or not math.isfinite(x) for x in pair)
                       or not 0 <= pair[0] < pair[1] for pair in pairs)):
            return None
        # Old exports include intro snippets/title in requested_ranges.
        captions = data.get('captions') or {}
        intro_count = len(captions.get('intro', {}).get('ids', []))
        if captions and intro_text(captions, 'title').strip():
            intro_count += 1
        if not 0 <= intro_count < len(pairs):
            return None
        elapsed, ranges = 0.0, []
        for i, (start, end) in enumerate(pairs):
            next_time = elapsed + end - start
            if i >= intro_count:
                ranges.append([round(elapsed, 6), round(next_time, 6)])
            elapsed = next_time
        titles = data.get('range_titles') or [''] * len(ranges)
        if not isinstance(titles, list) or len(titles) != len(ranges):
            titles = [''] * len(ranges)
        titles = [t if isinstance(t, str) and len(t) <= 100 else '' for t in titles]
        return {'ranges': ranges, 'topicTitles': titles, 'selected': 0,
                'topicInput': titles[0], 'topicTitle': str(data.get('title') or path.stem)[:4000],
                'start': str(ranges[0][0]), 'end': str(ranges[0][1])}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
