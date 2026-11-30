import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from clip_downloader.stream_calendar import (
    ZONES,
    CalendarTab,
    bounds,
    channel_filter,
    event_from_video,
    fetch_events,
)

CID = 'UC' + 'a' * 22
VID = 'a' * 11


class CalendarTests(unittest.TestCase):
    def test_date_bounds_across_timezones_and_year(self):
        now = datetime(2026, 12, 31, 16, tzinfo=UTC)
        first, last = bounds(7, ZONES['日本時間'], now)
        self.assertEqual((str(first), str(last)), ('2026-12-26', '2027-01-02'))
        self.assertEqual(str(bounds(14, ZONES['タイ時間'], now)[1]), '2027-01-01')

    def test_channel_inputs_reject_arbitrary_urls(self):
        self.assertEqual(channel_filter('https://www.youtube.com/@MikoCh/videos'), {'forHandle': '@MikoCh'})
        self.assertEqual(channel_filter('https://youtube.com/channel/' + CID), {'id': CID})
        for bad in ['https://example.com/@MikoCh', 'https://youtube.com/watch?v=abc', 'wrong']:
            with self.assertRaises(ValueError):
                channel_filter(bad)

    def test_actual_start_precedes_upload_date_and_other_channels_excluded(self):
        video = {'id': VID, 'snippet': {'channelId': CID, 'publishedAt': '2026-11-30T12:00:00Z'},
                 'liveStreamingDetails': {'actualStartTime': '2026-11-29T23:00:00Z'}}
        self.assertEqual(event_from_video(video, {CID})['time'], '2026-11-29T23:00:00+00:00')
        self.assertIsNone(event_from_video(video, set()))

    def test_history_pagination_dedup_and_schedule_failure(self):
        now = datetime(2026, 11, 30, tzinfo=UTC)
        class Client:
            def __init__(self):
                self.calls = []

            def get(self, endpoint, **params):
                self.calls.append((endpoint, params))
                if endpoint == 'playlistItems':
                    result = {'items': [{'contentDetails': {'videoId': VID,
                                                            'videoPublishedAt': '2026-11-29T00:00:00Z'}}]}
                    if 'pageToken' not in params:
                        result['nextPageToken'] = 'next'
                    return result
                self.assert_ids = params['id']
                return {'items': [{'id': VID, 'snippet': {'channelId': CID, 'title': 'hello',
                                                        'publishedAt': '2026-11-29T00:00:00Z'}}]}
        client = Client()
        def fail():
            raise OSError('offline')
        events, warnings = fetch_events(client, [{'id': CID, 'uploads': 'UU', 'profile': 'みこ'}], fail, now)
        self.assertEqual(len(events), 1)
        self.assertEqual(client.assert_ids, VID)
        self.assertEqual(len(client.calls), 3)
        self.assertIn('offline', warnings[0])

    def test_character_columns_and_frozen_headers_scroll_together(self):
        import tkinter as tk
        from tkinter import ttk
        with tempfile.TemporaryDirectory() as directory:
            root = tk.Tk()
            root.geometry('850x550')
            try:
                notebook = ttk.Notebook(root)
                notebook.pack(fill='both', expand=True)
                with patch('clip_downloader.characters.profiles', return_value={}):
                    tab = CalendarTab(notebook, Path(directory)/'calendar.json', lambda: '', lambda _: None, lambda _: None)
                    tab.state['channels'] = [{'id': f'channel{i}', 'profile': f'Person {i}'} for i in range(8)]
                    tab.build_filters()
                tab.render()
                root.update()
                self.assertEqual(len(tab.display_channels), 8)
                self.assertEqual(len(tab.row_dates), 8)
                cells = tab.grid.winfo_children()
                self.assertEqual(len(cells), 64)
                self.assertEqual(cells[0].place_info()['y'], cells[7].place_info()['y'])
                self.assertGreater(int(cells[7].place_info()['x']), int(cells[0].place_info()['x']))
                self.assertGreater(int(cells[8].place_info()['y']), int(cells[0].place_info()['y']))
                self.assertLess(tab.canvas.xview()[1], 1)
                tab.canvas.xview_moveto(.5)
                tab.canvas.yview_moveto(.5)
                root.update()
                self.assertAlmostEqual(tab.header.xview()[0], tab.canvas.xview()[0], places=2)
                self.assertAlmostEqual(tab.dates.yview()[0], tab.canvas.yview()[0], places=2)
                self.assertEqual(tab.header.winfo_y(), 0)
                self.assertEqual(tab.dates.winfo_x(), 0)
                tab.state['hidden'] = ['channel0']
                tab.render()
                self.assertEqual(len(tab.display_channels), 7)
                self.assertEqual(tab.display_channels[0]['id'], 'channel1')
            finally:
                root.destroy()

    def test_eight_slots_and_official_channels_autofill(self):
        import tkinter as tk
        from tkinter import ttk

        from clip_downloader.stream_calendar import official_channels
        mapping = official_channels({'FUWAWA': {'ja': 'FUWAWA', 'en': 'Fuwawa Abyssgard'}})
        self.assertIn('FUWAWA', mapping)
        self.assertTrue(mapping['さくらみこ'].startswith('https://'))
        with tempfile.TemporaryDirectory() as directory:
            root = tk.Tk()
            root.withdraw()
            try:
                notebook = ttk.Notebook(root)
                with patch('clip_downloader.characters.profiles', return_value={'Custom': {}}):
                    tab = CalendarTab(notebook, Path(directory) / 'calendar.json', lambda: '', lambda _: None, lambda _: None)
                    tab.configure()
                root.update()
                self.assertEqual(len(tab.config_fields), 8)
                pickers = [w for w in tab.dialog.winfo_children() if isinstance(w, ttk.Combobox)]
                entries = [w for w in tab.dialog.winfo_children() if isinstance(w, ttk.Entry)
                           and not isinstance(w, ttk.Combobox)]
                pickers[7].set('さくらみこ')
                pickers[7].event_generate('<<ComboboxSelected>>')
                self.assertEqual(tab.config_fields[7][1].get(), mapping['さくらみこ'])
                self.assertEqual(str(entries[7].cget('state')), 'readonly')
                pickers[7].set('Custom')
                pickers[7].event_generate('<<ComboboxSelected>>')
                self.assertEqual(tab.config_fields[7][1].get(), '')
                self.assertEqual(str(entries[7].cget('state')), 'normal')
                tab.dialog.destroy()
            finally:
                root.destroy()

    def test_wheel_handles_trackpad_deltas_and_labels(self):
        import tkinter as tk
        from tkinter import ttk
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as directory:
            root = tk.Tk()
            root.withdraw()
            try:
                notebook = ttk.Notebook(root)
                with patch('clip_downloader.characters.profiles', return_value={}):
                    tab = CalendarTab(notebook, Path(directory) / 'calendar.json', lambda: '', lambda _: None, lambda _: None)
                label = tab.grid.winfo_children()[0]
                self.assertIn(tab.wheel_tag, label.bindtags())
                tab.canvas.yview_scroll = Mock()
                for _ in range(4):
                    tab.wheel(SimpleNamespace(delta=-10))
                tab.canvas.yview_scroll.assert_called_once_with(1, 'units')
                self.assertEqual(tab.wheel_remainder, 0)
                tab.wheel(SimpleNamespace(delta=120))
                tab.canvas.yview_scroll.assert_called_with(-3, 'units')
            finally:
                root.destroy()

    def test_calendar_state_and_callbacks_survive_reopen(self):
        import tkinter as tk
        from tkinter import ttk
        with tempfile.TemporaryDirectory() as directory:
            root = tk.Tk()
            root.withdraw()
            try:
                notebook = ttk.Notebook(root)
                other = ttk.Frame(notebook)
                notebook.add(other, text='Other')
                calls = []
                path = Path(directory) / 'calendar.json'
                with patch('clip_downloader.characters.profiles', return_value={}):
                    tab = CalendarTab(notebook, path, lambda: '', calls.append, calls.append)
                    self.assertEqual(notebook.tabs()[0], str(tab.frame))
                    tab.days.set('14')
                    tab.zone.set('タイ時間')
                    tab.options_changed()
                    tab.selected = {'id': VID, 'status': '配信予定'}
                    tab.candidate.set(True)
                    tab.note.insert('1.0', '03:20 面白い場面')
                    tab.save_note()
                    tab.queue_video()
                    self.assertEqual(calls, [])
                    tab.add_video()
                    self.assertEqual(calls, [['https://www.youtube.com/watch?v=' + VID]])
                    tab.frame.destroy()
                    restored = CalendarTab(notebook, path, lambda: '', calls.append, calls.append)
                    self.assertEqual(restored.days.get(), '14')
                    self.assertEqual(restored.zone.get(), 'タイ時間')
                    self.assertTrue(restored.state['notes'][VID]['candidate'])
                    self.assertIn('03:20', restored.state['notes'][VID]['text'])
                    # Application tests and shutdown handlers can cancel root timers first.
                    for callback in root.tk.call('after', 'info'):
                        root.after_cancel(callback)
            finally:
                root.destroy()
