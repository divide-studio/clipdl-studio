"""Codex check report data for the local subtitle editor."""
import hashlib
import json
from pathlib import Path

from clip_downloader.analysis_history import review_summary


def review_checks(caption_path):
    if not caption_path:
        return {'key': '', 'items': []}
    summary = review_summary(Path(caption_path))
    report = summary.get('review_report')
    if not report:
        return {'key': '', 'items': []}
    path = Path(report).with_suffix('.json')
    raw = path.read_bytes()
    data = json.loads(raw)
    return {'key': hashlib.sha256(raw).hexdigest(),
            'items': [{k: item.get(k, '') for k in ('id', 'start', 'end', 'before', 'after', 'reason')}
                      for item in data['items'] if item.get('status') == 'check']}
