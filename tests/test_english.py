import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from clip_downloader.english import translate_rows


class EnglishTests(unittest.TestCase):
    def test_translation_and_incomplete_response(self):
        rows = [{'ja': 'こんにちは', 'speaker': 'さくらみこ'}]
        def response(values):
            return SimpleNamespace(returncode=0, stdout=json.dumps({
                'type': 'item.completed',
                'item': {'type': 'agent_message', 'text': json.dumps(values)}}))
        with patch('clip_downloader.native_codex.executable', return_value='C:/codex.exe'), patch('clip_downloader.native_codex.subprocess.run', return_value=response(['Hello!'])):
            self.assertEqual(translate_rows(rows), ['Hello!'])
        self.assertEqual(rows[0]['ja'], 'こんにちは')
        with patch('clip_downloader.native_codex.executable', return_value='C:/codex.exe'), patch('clip_downloader.native_codex.subprocess.run', return_value=response(['X'*65])), self.assertRaisesRegex(ValueError, '64文字'):
            translate_rows([{'ja': 'タイトル', 'kind': 'intro_title'}])
        with patch('clip_downloader.native_codex.executable', return_value='C:/codex.exe'), patch('clip_downloader.native_codex.subprocess.run', return_value=response([])), self.assertRaises(ValueError):
            translate_rows(rows)
