"""Application identity shown in the main window."""
import json
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path


def window_title():
    if getattr(sys, 'frozen', False):
        try:
            info = json.loads(Path(__file__).with_name('build-info.json').read_text(encoding='utf-8-sig'))
            return f"ClipDL Studio v{info['version']} — {info['built_at']}"
        except (OSError, ValueError, KeyError, TypeError):
            return "ClipDL Studio — ビルド情報不明"
    try:
        current = version('clip-downloader')
    except PackageNotFoundError:
        current = '不明'
    return f"ClipDL Studio v{current} — ソース版"
