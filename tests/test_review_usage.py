import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from clip_downloader.analysis_history import metric_values, review_summary


class ReviewUsageTests(unittest.TestCase):
    def bridge(self):
        path = Path(__file__).parents[1] / 'src/clip_downloader/codex_review_bridge.py'
        spec = importlib.util.spec_from_file_location('review_bridge', path)
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'fcntl': unittest.mock.Mock()}):
            spec.loader.exec_module(module)
        return module

    def test_misquoted_before_is_preserved_without_losing_valid_fixes(self):
        bridge = self.bridge()
        data = {'segments': [
            {'id': 'a', 'text': '元字幕', 'start': 0, 'end': 1},
            {'id': 'b', 'text': '誤字', 'start': 1, 'end': 2}]}
        items = [
            {'id': 'a', 'before': '異なる引用', 'after': '危険な修正', 'status': 'fix', 'reason': '理由'},
            {'id': 'b', 'before': '誤字', 'after': '修正', 'status': 'fix', 'reason': '理由'}]
        updated, report = bridge.apply_items(data, 'text', items)
        self.assertEqual(updated['segments'][0]['text'], '元字幕')
        self.assertEqual(updated['segments'][1]['text'], '修正')
        self.assertEqual(report[0]['status'], 'check')
        self.assertEqual(report[0]['before'], report[0]['after'])
        self.assertEqual(data['segments'][1]['text'], '誤字')
        with self.assertRaises(ValueError):
            bridge.apply_items(data, 'text', [items[0], items[0]])
        with self.assertRaises(ValueError):
            bridge.apply_items(data, 'text', [{**items[0], 'id': 'unknown'}])

    def test_aggregate_and_incomplete_usage(self):
        bridge = self.bridge()
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for i in range(2):
                batch = folder / f'batch-{i}'
                batch.mkdir()
                (batch / 'codex.log').write_text('shell noise\n' + json.dumps({
                    'type': 'turn.completed', 'usage': {
                        'input_tokens': 100, 'cached_input_tokens': 70, 'output_tokens': 20}}))
            totals = bridge.collect_usage(folder)
            self.assertEqual(metric_values({'tokens': totals})[0], '240')
            (folder / 'batch-1/codex.log').write_text('no completion')
            self.assertIsNone(bridge.collect_usage(folder))

    def test_quota_reset_and_missing_are_not_zero(self):
        bridge = self.bridge()
        before = {'primary': {'usedPercent': 20, 'resetsAt': 100, 'windowDurationMins': 300}}
        after = {'primary': {'usedPercent': 22, 'resetsAt': 100, 'windowDurationMins': 300}}
        delta = bridge.quota_delta(before, after)
        self.assertEqual(metric_values({'quota_change': delta})[1], '5時間枠 +2%')
        after['primary']['resetsAt'] = 200
        self.assertEqual(bridge.quota_delta(before, after), {})
        self.assertEqual(metric_values(None), ('未取得', '未取得', '未取得'))

    def test_metrics_survive_history_reload(self):
        metrics = {'tokens': {'input_tokens': 100, 'output_tokens': 25},
                   'elapsed_seconds': 32.5}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'analysis.json'
            report = path.parent / 'codex-reviews/20261205/report.json'
            report.parent.mkdir(parents=True)
            report.write_text(json.dumps({'applied': True, 'items': [], 'metrics': metrics}))
            result = review_summary(path)
            self.assertEqual(metric_values(result['review_metrics']), ('125', '未取得', '32.5秒'))

if __name__ == '__main__':
    unittest.main()
