import json
import tempfile
import unittest
from pathlib import Path

from clip_downloader.captions import import_rows
from clip_downloader.codex_checks import review_checks
from clip_downloader.preview import PreviewServer


class CodexChecksTests(unittest.TestCase):
    def test_load_latest_applied_and_stable_source_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'analysis.json'
            path.write_text(json.dumps({'segments': [
                {'id': 'stable-id', 'start': 1, 'end': 2, 'text': '本文'}]}))
            self.assertEqual(import_rows(path)[0]['source_id'], 'stable-id')
            self.assertEqual(review_checks(path)['items'], [])
            folder = root / 'codex-reviews/20261206-001'
            folder.mkdir(parents=True)
            report = {'applied': True, 'items': [
                {'id': 'stable-id', 'status': 'check', 'before': '本文', 'after': '本文',
                 'start': 1, 'end': 2, 'reason': '音声確認'},
                {'id': 'fixed', 'status': 'fix'}]}
            (folder / 'report.json').write_text(json.dumps(report))
            checks = review_checks(path)
            self.assertEqual(len(checks['items']), 1)
            self.assertEqual(checks['items'][0]['id'], 'stable-id')
            newer = root / 'codex-reviews/20261206-002'
            newer.mkdir()
            (newer / 'report.json').write_text(json.dumps(dict(report, applied=False)))
            self.assertEqual(review_checks(path), checks)

    def test_confirmations_persist_and_validate(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / 'draft.db'
            server = PreviewServer(db)
            state = {'ranges': [], 'selected': -1, 'revision': 0, 'start': '0', 'end': '30',
                     'zoom': '100%', 'codexReviewed': {'report:row': '["修正",1,2]'}}
            try:
                self.assertEqual(server.save_draft('source', state), 1)
                with self.assertRaises(ValueError):
                    server.save_draft('bad', dict(state, codexReviewed={'row': True}))
            finally:
                server.close()
            other = PreviewServer(db)
            try:
                self.assertEqual(other.load_draft('source')['codexReviewed'], state['codexReviewed'])
                self.assertNotIn('codexReviewed', other.load_draft('other'))
            finally:
                other.close()


if __name__ == '__main__':
    unittest.main()
