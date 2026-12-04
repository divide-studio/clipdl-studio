import json
import os
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from clip_downloader.analysis import (
    AnalysisRequest,
    correct_text,
    parse_corrections,
    run_analysis,
    select_device,
)
from clip_downloader.app import Application


class AnalysisTests(unittest.TestCase):
    def test_automatic_index_keeps_tab_and_playback_available(self):
        from clip_downloader.download import DownloadRequest
        with tempfile.TemporaryDirectory() as directory:
            settings = Path(directory) / 'settings.json'
            with patch('clip_downloader.app.settings_file', return_value=settings):
                root = tk.Tk()
                app = Application(root)
                try:
                    video = Path(directory) / 'video.mp4'
                    video.write_bytes(b'video')
                    panel = app.analysis
                    tab = app.notebook.select()
                    form = (panel.path.get(), panel.model.get(), panel.mode.get())
                    job = app.downloads.add(DownloadRequest('https://youtu.be/abcdefghijk', directory))
                    app.table.insert('', 'end', iid=job.id)
                    job.terminal = {'result': {'output': str(video), 'title': 'test'}}
                    for state in ('error', 'cancelled', 'skipped'):
                        job.state = state
                        app.handle_event(job, {'type': 'finished'})
                    self.assertEqual(len(panel.queue.jobs), 0)
                    job.state = 'done'
                    app.handle_event(job, {'type': 'finished'})
                    app.handle_event(job, {'type': 'finished'})
                    self.assertEqual(len(panel.queue.jobs), 1)
                    request = panel.queue.jobs[0].request
                    self.assertEqual((request.model, request.mode, request.start), ('base', 'index', None))
                    self.assertFalse(request.prepare_playback)
                    self.assertEqual(app.notebook.select(), tab)
                    self.assertEqual((panel.path.get(), panel.model.get(), panel.mode.get()), form)
                    panel.queue.jobs[0].state = 'running'
                    panel.table.selection_set(panel.queue.jobs[0].id)
                    with patch('clip_downloader.analysis_ui.os.startfile') as play:
                        panel.play_source()
                        play.assert_called_once_with(str(video))
                    panel.auto_index.set(False)
                    panel.save_auto_index()
                    self.assertFalse(json.loads(settings.read_text(encoding='utf-8'))['analysis']['auto_index'])
                    self.assertFalse(panel.enqueue_download_index({'output': 'missing.mp4'}))
                    app.closing = True
                    with patch.object(panel, 'enqueue_download_index') as enqueue:
                        app.handle_event(job, {'type': 'finished'})
                        enqueue.assert_not_called()
                finally:
                    for task in root.tk.call('after', 'info'):
                        root.after_cancel(task)
                    root.destroy()

    def test_reset_queue_waits_for_worker_and_keeps_new_jobs_and_results(self):
        from clip_downloader.analysis_ui import AnalysisPanel
        from clip_downloader.jobs import DownloadQueue
        root = tk.Tk()
        try:
            from tkinter import ttk
            panel = AnalysisPanel(ttk.Notebook(root), {}, lambda: True)
            with tempfile.TemporaryDirectory() as directory:
                video = Path(directory) / 'video.mp4'
                video.write_bytes(b'original')
                folder = video.parent / 'analysis' / 'result'
                folder.mkdir(parents=True)
                result = folder / 'analysis.json'
                result.write_text('{}', encoding='utf-8')
                audio = folder / 'audio.part.wav'
                audio.write_bytes(b'temporary')
                for state in ('done', 'error', 'pending', 'running'):
                    job = panel.queue.add(AnalysisRequest(str(video)))
                    job.state = state
                    panel.table.insert('', 'end', iid=job.id)
                active = panel.queue.jobs[-1]
                active.folder = str(folder)
                active.process = object()
                def cancel(job):
                    if job.state == 'pending':
                        job.state = 'cancelled'
                with patch.object(panel.queue, 'cancel', side_effect=cancel):
                    panel.reset_queue()
                self.assertEqual(panel.queue.jobs, [active])
                self.assertTrue(audio.exists())
                later = panel.queue.add(AnalysisRequest(str(video)))
                panel.table.insert('', 'end', iid=later.id)
                active.process = None
                active.state = 'cancelled'
                panel.event(active, {'type': 'finished'})
                panel.finish_queue_reset()
                self.assertEqual(panel.queue.jobs, [later])
                self.assertFalse(panel.reset_jobs)
                self.assertTrue(result.exists())
                self.assertEqual(video.read_bytes(), b'original')
                self.assertFalse(audio.exists())
                panel.reset_queue()
                self.assertFalse(panel.queue.jobs)
                self.assertFalse(panel.table.get_children())
                self.assertIsInstance(panel.queue, DownloadQueue)
        finally:
            root.destroy()

    def test_corrections_longest_match_and_no_cascade(self):
        rules = parse_corrections('ミオシャ => ミオしゃ\nミオ => 大神ミオ\n不要 => ')
        self.assertEqual(correct_text('ミオシャ、ミオ 不要', rules), 'ミオしゃ、大神ミオ ')
        for invalid in ('=> x', 'a => b\na => c', 'no arrow'):
            with self.assertRaises(ValueError):
                parse_corrections(invalid)

    def test_range_offset_raw_words_unique_outputs_and_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            video = Path(directory) / '日本語.mp4'
            video.touch()
            playback = Path(directory) / 'aac.mp4'
            playback.write_bytes(b'prepared')
            request = AnalysisRequest(str(video), 60, 70, hotwords=('ミオしゃ',), prepare_playback=True)
            segment = SimpleNamespace(start=1.5, end=3, text='ミオシャ', words=[
                SimpleNamespace(start=1.5, end=3, word='ミオシャ', probability=.9)])
            events = []
            with patch('clip_downloader.analysis.duration_of', return_value=120), \
                 patch('clip_downloader.analysis.prepare_analysis_media', return_value=playback), \
                 patch('clip_downloader.analysis.subprocess.run', return_value=SimpleNamespace(returncode=0)), \
                 patch('clip_downloader.analysis.select_device', return_value='cpu'), \
                 patch('clip_downloader.analysis.read_audio', return_value=None), \
                 patch('faster_whisper.WhisperModel') as model:
                model.return_value.transcribe.side_effect = lambda *a, **kw: (iter([segment]), SimpleNamespace(language='ja'))
                result = run_analysis(request, events.append)
                second = run_analysis(request, events.append)
                self.assertNotEqual(result['output'], second['output'])
                data = json.loads(Path(result['output']).read_text(encoding='utf-8'))
                self.assertEqual(data['source_file'], str(playback))
                self.assertEqual(data['source_size'], playback.stat().st_size)
                self.assertEqual(data['original_source_file'], str(video))
                row = data['segments'][0]
                self.assertEqual((row['start'], row['end']), (61.5, 63))
                self.assertEqual(row['raw_text'], 'ミオシャ')
                self.assertEqual(row['text'], 'ミオしゃ')
                self.assertEqual(row['words'][0]['start'], 61.5)
                self.assertIsNone(row['speaker'])
                self.assertIn('00:01:01,500 --> 00:01:03,000', Path(result['output']).with_name('subtitles.srt').read_text(encoding='utf-8'))
                self.assertEqual(data['analyzed_range'], [60, 70])
                self.assertGreaterEqual(data['elapsed_seconds'], 0)
                self.assertEqual(result['elapsed_seconds'], data['elapsed_seconds'])
                self.assertEqual(result['completed_at'], data['created_at'])
                self.assertTrue(data['started_at'])
                self.assertEqual(model.return_value.transcribe.call_args.kwargs['hotwords'], 'ミオしゃ')
                self.assertFalse(model.return_value.transcribe.call_args.kwargs['vad_filter'])
                self.assertEqual(data['timing_policy'], 'original_audio_clock_v1')
                self.assertFalse(list(Path(directory).rglob('audio.part.wav')))
                with self.assertRaises(ValueError):
                    run_analysis(AnalysisRequest(str(video), 119, 121), events.append)
                model.return_value.transcribe.side_effect = RuntimeError('test failure')
                with self.assertRaises(RuntimeError):
                    run_analysis(request, events.append)
                self.assertEqual(len(list(Path(directory).rglob('analysis.json'))), 2)
                self.assertEqual(len(list(Path(directory).rglob('error.txt'))), 1)

    def test_real_ffmpeg_direct_audio_range(self):
        import subprocess

        import imageio_ffmpeg
        with tempfile.TemporaryDirectory() as directory:
            video = Path(directory)/'source.mp4'
            subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-nostdin', '-v', 'error',
                            '-f', 'lavfi', '-i', 'color=size=160x90:rate=10:duration=2',
                            '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=48000:duration=2',
                            '-c:v', 'libx264', '-c:a', 'aac', '-shortest', str(video)],
                           check=True, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            segment = SimpleNamespace(start=.1, end=.7, text='sample', words=None)
            with patch('clip_downloader.analysis.prepare_analysis_media') as prepare, \
                 patch('clip_downloader.analysis.select_device', return_value='cpu'), \
                 patch('faster_whisper.WhisperModel') as model:
                model.return_value.transcribe.return_value = (iter([segment]), SimpleNamespace(language='ja'))
                result = run_analysis(AnalysisRequest(str(video), .5, 1.5), lambda _: None)
                samples = model.return_value.transcribe.call_args.args[0]
                self.assertAlmostEqual(len(samples)/16000, 1, places=2)
                prepare.assert_not_called()
                data = json.loads(Path(result['output']).read_text(encoding='utf-8'))
                self.assertAlmostEqual(data['segments'][0]['start'], .6)
                self.assertFalse(list(Path(directory).rglob('audio.part.wav')))
                self.assertFalse((Path(directory)/'analysis-media').exists())

    def test_index_and_precise_extract_directly_without_video_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            video = Path(directory)/'video.mp4'
            video.write_bytes(b'original')
            segment = SimpleNamespace(start=1.5, end=3, text='hello', words=None)
            with patch('clip_downloader.analysis.duration_of', return_value=120), \
                 patch('clip_downloader.analysis.prepare_analysis_media') as prepare, \
                 patch('clip_downloader.analysis.subprocess.run', return_value=SimpleNamespace(returncode=0)) as ffmpeg, \
                 patch('clip_downloader.analysis.select_device', return_value='cpu'), \
                 patch('clip_downloader.analysis.read_audio', return_value=None), \
                 patch('faster_whisper.WhisperModel') as model:
                model.return_value.transcribe.side_effect = lambda *a, **kw: (iter([segment]), SimpleNamespace(language='ja'))
                result = run_analysis(AnalysisRequest(str(video), model='base', mode='index'), lambda _: None)
                prepare.assert_not_called()
                data = json.loads(Path(result['output']).read_text(encoding='utf-8'))
                self.assertEqual(data['analysis_mode'], 'index')
                self.assertEqual(data['source_file'], str(video))
                self.assertEqual(data['analyzed_range'], [0, 120])
                self.assertEqual(model.return_value.transcribe.call_args.kwargs['beam_size'], 1)
                self.assertFalse(model.return_value.transcribe.call_args.kwargs['word_timestamps'])
                result = run_analysis(AnalysisRequest(str(video), 60, 70), lambda _: None)
                prepare.assert_not_called()
                data = json.loads(Path(result['output']).read_text(encoding='utf-8'))
                self.assertEqual(data['segments'][0]['start'], 61.5)
                self.assertEqual(data['analysis_mode'], 'precise')
                self.assertEqual(model.return_value.transcribe.call_args.kwargs['beam_size'], 5)
                command = ffmpeg.call_args.args[0]
                self.assertEqual(command[command.index('-i')+1], str(video))
                self.assertFalse((Path(directory)/'analysis-media').exists())
                self.assertEqual(video.read_bytes(), b'original')
                self.assertFalse(list(Path(directory).rglob('audio.part.wav')))

    def test_validation_and_gpu_unavailable(self):
        with patch('ctranslate2.get_cuda_device_count', return_value=0):
            events = []
            self.assertEqual(select_device('auto', events.append), 'cpu')
            self.assertTrue(events)
            with self.assertRaises(RuntimeError):
                select_device('cuda', events.append)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'video.mp4'
            path.touch()
            for start, end in ((0, None), (None, 2), (-1, 2), (2, 2), (0, float('nan'))):
                with self.assertRaises(ValueError):
                    AnalysisRequest(str(path), start, end).validate()


class AnalysisGuiTests(unittest.TestCase):
    def test_index_to_candidate_range_to_precise_queue(self):
        from clip_downloader.analysis_candidates import CandidateDialog, candidate_range, matches
        self.assertEqual(candidate_range([{'start': 10, 'end': 15}, {'start': 50, 'end': 60}], 30, 70), (0, 70))
        self.assertTrue(matches('ＧＴＡで遊ぶ', 'gta 遊ぶ'))
        with tempfile.TemporaryDirectory() as directory, patch('clip_downloader.app.settings_file', return_value=Path(directory)/'settings.json'):
            video = Path(directory)/'video.mp4'
            video.write_bytes(b'original')
            root = tk.Tk()
            app = Application(root)
            try:
                panel = app.analysis
                panel.open({'output': str(video)})
                panel.mode.set('index')
                panel.update_mode()
                with patch.object(panel.queue, 'launch_pending'):
                    panel.submit()
                self.assertEqual(panel.queue.jobs[0].request.model, 'base')
                self.assertIsNone(panel.queue.jobs[0].request.start)
                data = {'kind':'whisper_analysis', 'schema_version':1, 'id':'a'*32,
                        'source_file':str(video), 'source_size':video.stat().st_size,
                        'source_mtime_ns':video.stat().st_mtime_ns, 'source_duration':120,
                        'analyzed_range':[0,120], 'segments':[{'start':45.,'end':50.,'text':'GTA 面白い'}]}
                path = Path(directory)/'analysis.json'
                path.write_text(json.dumps(data), encoding='utf-8')
                dialog = CandidateDialog(panel.frame, path, panel.refine_range)
                dialog.query.set('GTA')
                dialog.search()
                dialog.table.selection_set('0')
                dialog.select()
                self.assertEqual((dialog.start.get(),dialog.end.get()), ('15.0','80.0'))
                with patch.object(panel.queue, 'launch_pending'):
                    dialog.submit()
                request = panel.queue.jobs[-1].request
                self.assertEqual((request.start,request.end,request.model,request.mode),(15.,80.,'large-v3','precise'))
                self.assertFalse(request.prepare_playback)
                self.assertEqual(len(panel.queue.jobs),2)
                self.assertTrue(path.is_file())
            finally:
                for task in root.tk.call('after','info'):
                    root.after_cancel(task)
                root.destroy()

    def test_library_selection_range_settings_duplicate_pending_and_close(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Path(directory) / 'settings.json'
            with patch('clip_downloader.app.settings_file', return_value=settings):
                root = tk.Tk()
                app = Application(root)
                try:
                    panel = app.analysis
                    video = Path(directory) / '日本語.mp4'
                    video.touch()
                    app.library.rows['fixture'] = {'output': str(video), 'source_url': 'https://youtu.be/example'}
                    app.library.table.insert('', 'end', iid='fixture')
                    app.library.table.selection_set('fixture')
                    app.library.analyze_selected()
                    self.assertEqual(panel.path.get(), str(video))
                    self.assertEqual(app.notebook.select(), str(panel.frame))
                    panel.partial.set(True)
                    panel.update_range()
                    panel.start.set('00:01:02.5')
                    panel.end.set('00:01:12.5')
                    with patch.object(panel.queue, 'launch_pending'):
                        panel.submit()
                        panel.submit()
                    self.assertEqual(len(panel.queue.jobs), 1)
                    request = panel.queue.jobs[0].request
                    self.assertEqual((request.start, request.end), (62.5, 72.5))
                    self.assertEqual(json.loads(settings.read_text(encoding='utf-8'))['analysis']['model'], 'large-v3')
                    self.assertEqual(panel.queue.limit, 1)
                    self.assertFalse(app.downloads.busy)
                    panel.table.selection_set('1')
                    panel.cancel_selected()
                    self.assertFalse(panel.queue.busy)
                    panel.start.set('bad')
                    with patch('clip_downloader.analysis_ui.messagebox.showerror') as error:
                        panel.submit()
                        error.assert_called_once()
                    self.assertEqual(len(panel.queue.jobs), 1)
                finally:
                    # Cancel Tk polling before destroying this test root.
                    for task in root.tk.call('after', 'info'):
                        root.after_cancel(task)
                    root.destroy()


def delayed_worker(request, events):
    events.put({'type': 'analysis_progress', 'text': '解析中'})
    time.sleep(120)


class AnalysisQueueTests(unittest.TestCase):
    def test_real_process_cancellation_serializes_analysis(self):
        from clip_downloader.jobs import DownloadQueue
        with tempfile.TemporaryDirectory() as directory:
            video = Path(directory) / 'video.mp4'
            video.touch()
            queue = DownloadQueue(limit=1, worker_target=delayed_worker)
            first = queue.add(AnalysisRequest(str(video)))
            second = queue.add(AnalysisRequest(str(video), 0, 1))
            queue.launch_pending()
            self.assertEqual(second.state, 'pending')
            queue.cancel_all()
            deadline = time.monotonic() + 10
            while queue.busy and time.monotonic() < deadline:
                queue.poll(lambda *_: None)
                time.sleep(.05)
            self.assertFalse(queue.busy)
            self.assertEqual(first.state, 'cancelled')
            self.assertEqual(second.state, 'cancelled')


@unittest.skipUnless(os.environ.get('CLIP_ANALYSIS_SAMPLE'), 'Set CLIP_ANALYSIS_SAMPLE for real inference')
class AnalysisRealTests(unittest.TestCase):
    def test_real_cpu_sample(self):
        events = []
        result = run_analysis(AnalysisRequest(os.environ['CLIP_ANALYSIS_SAMPLE'], 1, 9,
                                             model='tiny', device='cpu'), events.append)
        data = json.loads(Path(result['output']).read_text(encoding='utf-8'))
        self.assertTrue(data['segments'])
        self.assertTrue(all(1 <= row['start'] < row['end'] <= 9 for row in data['segments']))
