"""Local MP4 range export using the bundled FFmpeg."""
import json
import math
import os
import re
import subprocess
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

import imageio_ffmpeg

from clip_downloader.captions import caption_track, icon_filter, write_ass


@dataclass(frozen=True)
class LocalClipRequest:
    url: str  # Shared queue display field; a local source path, never a network URL.
    directory: str
    start: float
    end: float
    title: str = ""
    source_url: str = ""
    ranges: tuple[tuple[float, float], ...] = ()

    captions: dict | None = None
    range_titles: tuple[str, ...] = ()
    after_export: str = "none"

    @property
    def intervals(self):
        return self.ranges or ((self.start, self.end),)

    def validate(self):
        if self.after_export not in ("none", "transcribe", "review"):
            raise ValueError("書き出し後の処理を確認してください。")
        caption_track(self.captions)
        if self.range_titles and (len(self.range_titles) != len(self.intervals)
                                  or any(not isinstance(t, str) or len(t) > 100 for t in self.range_titles)):
            raise ValueError("区間タイトルは各区間に対応する100文字以内の文字列を指定してください。")
        source = Path(self.url)
        if not source.is_absolute() or not source.is_file() or source.suffix.lower() != ".mp4":
            raise ValueError("切り出し元のMP4が見つかりません。")
        if not self.directory.strip() or not Path(self.directory).is_absolute():
            raise ValueError("保存先は絶対パスで指定してください。")
        if len(self.intervals) > 100:
            raise ValueError("区間は100件以内にしてください。")
        for start, end in self.intervals:
            if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start:
                raise ValueError("開始は0秒以上、終了は開始より後にしてください。")


def media_info(path):
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    result = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-i", str(path)],
                            capture_output=True, text=True, encoding="utf-8", errors="replace",
                            creationflags=flags, timeout=30, check=False)
    match = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", result.stderr)
    if not match:
        raise ValueError("動画の長さを取得できません。MP4が正常か確認してください。")
    h, m, s = map(float, match.groups())
    video = re.search(r'Video:[^\n]*', result.stderr)
    description = video[0] if video else ''
    aspect = re.search(r'DAR (\d+):(\d+)', description) or re.search(r'\b(\d+)x(\d+)\b', description)
    ratio = int(aspect[1]) / int(aspect[2]) if aspect and int(aspect[2]) else 16 / 9
    rotation = re.search(r'rotation of ([-\d.]+) degrees', result.stderr)
    if rotation and round(float(rotation[1])) % 180 == 90 and ratio:
        ratio = 1 / ratio
    return h * 3600 + m * 60 + s, max(1, round(720 * ratio))


def duration_of(path):
    return media_info(path)[0]


def framing(crop_x, effects, start, end):
    filters = []
    source = '[0:v:0]'
    if crop_x is not None:
        filters.append(f'{source}crop=w=min(iw\\,ih*9/16/sar):h=min(ih\\,iw*sar*16/9):'
                       f'x=(iw-ow)*{crop_x}/100:y=(ih-oh)/2,scale=720:1280,setsar=1[portrait]')
        source = '[portrait]'
    periods = []
    for effect in effects:
        if effect['kind'] == 'zoom':
            a = max(start, effect['at']) - start
            b = min(end, effect['at'] + effect['seconds']) - start
            if b > a:
                periods.append(f'gte(t,{a:.6f})*lt(t,{b:.6f})')
    if periods:
        filters.extend([f'{source}split=3[base][detail][ref]',
                        '[detail]crop=iw*0.8:ih*0.8[center]',
                        '[center][ref]scale=rw:rh[enlarged]',
                        f"[base][enlarged]overlay=enable='{'+'.join(periods)}'[zoomed]"])
        source = '[zoomed]'
    return filters, source


def sound_effects(effects, start, end, has_audio):
    # Keep the same audio stream layout across segments, including silent sources.
    filters = []
    inputs = ['[0:a:0]']
    if not has_audio:
        filters.append(f'anullsrc=r=48000:cl=stereo:d={end-start}[silence]')
        inputs = ['[silence]']
    for effect in effects:
        if effect['kind'] == 'chime' and start <= effect['at'] < end:
            delay = round((effect['at']-start)*1000)
            label = f'[tone{len(inputs)}]'
            filters.append('sine=f=1046:r=48000:d=0.32,afade=t=in:d=0.01,'
                           f'afade=t=out:st=0.04:d=0.28,adelay={delay}{label}')
            inputs.append(label)
    if len(inputs) > 1:
        filters.append(''.join(inputs) + f'amix=inputs={len(inputs)}:duration=first:normalize=0[aout]')
        return filters, '[aout]'
    return filters, '0:a:0' if has_audio else '[silence]'


def run_local_clip(request, emit, cancel=None):
    request.validate()
    source = Path(request.url)
    duration, caption_width = media_info(source)
    crop_x = (request.captions or {}).get('cropX')
    if crop_x is not None:
        caption_width = 405
    effects = (request.captions or {}).get('effects', [])
    chimes = any(effect['kind'] == 'chime' for effect in effects)
    intervals = list(request.intervals)
    from clip_downloader.captions import intro_layout, intro_text

    intro = (request.captions or {}).get('intro', {})
    rows = (request.captions or {}).get('rows', [])
    by_id = {row.get('id'): row for row in rows}
    opening = []
    for identifier in intro.get('ids', []):
        if identifier not in by_id:
            raise ValueError('イントロに指定したTLが見つかりません。')
        row = by_id[identifier]
        opening.append((row['start'], row['end']))
    title = intro_text(request.captions, 'title') if request.captions else ''
    title_plan = intro_layout(request.captions, caption_width) if title.strip() else None
    title_index = len(opening) if title.strip() else -1
    if title_index >= 0:
        begin = max(0, intervals[0][0]-4)
        opening.append((begin, min(duration, begin+4)))
    intervals = opening + intervals
    from clip_downloader.outro import DURATION, VOLUME, card, intro_music_path, music_path
    music = intro_music_path()
    ending = bool((request.captions or {}).get('outro', False))
    if ending and not music_path().is_file():
        raise ValueError('アウトロの音源が見つかりません。設定でアウトロ音源を登録してください。')
    if opening and not music.is_file():
        raise ValueError('設定でイントロBGMを登録してください。')
    if not opening and ending:
        music = music_path()
    has_music = (bool(opening) and music.is_file()) or ending
    has_audio = True
    if has_music or chimes:
        probe = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-i', str(source)],
                               capture_output=True, text=True, encoding='utf8', errors='replace',
                               check=False, timeout=30,
                               creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        has_audio = 'Audio:' in probe.stderr
    total = sum(end - start for start, end in intervals) + (DURATION if ending else 0)
    if any(start >= duration or end > duration + 0.05 for start, end in intervals):
        raise ValueError(f"指定範囲が動画の長さ（{duration:.2f}秒）を超えています。")
    root = Path(request.directory)
    if os.name == "nt" and not Path(root.anchor).exists():
        raise ValueError("保存先のドライブが接続されていません。")
    folder = root / (time.strftime("local-%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8])
    folder.mkdir(parents=True)
    emit({"type": "folder", "path": str(folder)})
    label = (f"{request.start:g}-{request.end:g}s" if len(intervals) == 1
             else f"{len(intervals)}-sections")
    output = folder / f"{source.stem[:90]} [{label}].mp4"
    temporary = folder / "rendering.part.mp4"
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

    def render(command, log, offset, scale=1, cwd=None):
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=log, text=True,
                              encoding="utf-8", errors="replace", creationflags=flags, cwd=cwd) as process:
            for line in process.stdout:
                if cancel is not None and cancel.is_set():
                    process.terminate()
                    process.wait(timeout=10)
                    raise ValueError('公開準備を中断しました。')
                if line.startswith("out_time_us="):
                    try:
                        seconds = int(line.strip().split("=", 1)[1]) / 1000000
                    except ValueError:
                        continue
                    emit({"type": "clip_progress",
                          "percent": min(99, (offset + seconds * scale) / total * 100)})
            if process.wait():
                raise RuntimeError("切り出しに失敗しました。保存先のffmpeg.logを確認してください。")

    base = [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-nostdin", "-n"]
    progress = ["-progress", "pipe:1", "-nostats"]
    try:
        with (folder / "ffmpeg.log").open("w", encoding="utf-8") as log, \
                tempfile.TemporaryDirectory(prefix="segments-", dir=folder) as work:
            parts = []
            elapsed = 0
            for index, (start, end) in enumerate(intervals):
                part = temporary if len(intervals) == 1 and not ending else Path(work) / f"part-{index:03d}.mkv"
                command = base + ["-ss", str(start), "-i", str(source), "-t", str(end-start),
                                  "-map", "0:v:0", "-map", "0:a?", "-c:v", "libx264",
                                  "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                                  "-c:a", "aac" if len(intervals) == 1 and not ending else "pcm_s16le"]
                if has_music or chimes:
                    command += ["-ar", "48000", "-ac", "2"]
                title_card = index == title_index
                captions = request.captions
                if index < len(intro.get('ids', [])):
                    captions = dict(request.captions, rows=[by_id[intro['ids'][index]]])
                if title_card:
                    captions = {'mode': 'ja', 'position': 'top', 'size': 44,
                                'titleDescription': intro_text(request.captions, 'description'),
                                'titleLayout': title_plan,
                                'rows': [{'start': start, 'end': end, 'ja': title, 'en': ''}]}

                if index >= len(opening) and request.range_titles:
                    heading = request.range_titles[index-len(opening)].strip()
                    captions = dict(captions or {'mode': 'off', 'position': 'bottom', 'size': 44, 'rows': []},
                                    sectionTitle=heading)
                elif captions:
                    captions = dict(captions, sectionTitle='')

                subs = write_ass(Path(work) / 'captions.ass', captions, start, end,
                                 caption_width, centered=title_card)
                overlay = icon_filter(Path(work), captions, start, end, caption_width)
                body = index >= len(opening)
                filters, video = framing(crop_x, effects if body else [], start, end)
                if subs:
                    filters.append(video + 'ass=captions.ass[captioned]')
                    video = '[captioned]'
                icons = []
                if overlay:
                    overlay_graph, output_video, icons = overlay
                    filters.append(overlay_graph.replace('[0:v:0]', video))
                    video = output_video
                    before_output = command.index('-t')
                    command[before_output:before_output] = [arg for icon in icons for arg in ('-i', icon)]
                if body and chimes:
                    sounds, audio_map = sound_effects(effects, start, end, has_audio)
                    filters.extend(sounds)
                    command[command.index('0:a?')] = audio_map
                elif has_music and (index < len(opening) or not has_audio):
                    audio_index = len(icons)+1
                    before_output = command.index('-t')
                    command[before_output:before_output] = [
                        '-stream_loop', '-1', '-ss', str(elapsed if index < len(opening) else 0),
                        '-i', str(music)]
                    volume = .20 if index < len(opening) else 0
                    remaining = sum(b-a for a, b in opening)-elapsed
                    fade_duration = min(1, sum(b-a for a, b in opening))
                    if index < len(opening):
                        volume *= min(1, remaining/fade_duration)
                        fade = f',afade=t=out:st={max(0, remaining-fade_duration)}:d={min(fade_duration, remaining)}'
                    else:
                        fade = ''
                    audio = f'[{audio_index}:a]volume={volume}{fade}[music]'
                    if has_audio and not title_card:
                        audio += ';[0:a][music]amix=inputs=2:duration=first:normalize=0[aout]'
                    else:
                        audio += ';[music]anull[aout]'
                    filters.append(audio)
                    command[command.index('0:a?')] = '[aout]'
                if filters:
                    (Path(work) / 'overlay.txt').write_text(';'.join(filters), encoding='utf-8')
                    if video != '[0:v:0]':
                        command[command.index('0:v:0')] = video
                    command += ['-filter_complex_script', 'overlay.txt']
                if len(intervals) == 1:
                    command += ["-b:a", "192k", "-movflags", "+faststart"]
                render(command + progress + [str(part)], log, elapsed, cwd=work)
                elapsed += end-start
                parts.append(part)
            if ending:
                video_line = next((line for line in probe.stderr.splitlines() if 'Video:' in line), '')
                dimensions = re.search(r'\b([1-9]\d+)x([1-9]\d+)\b', video_line)
                rate = re.search(r'([\d.]+) fps', video_line)
                if not dimensions:
                    raise ValueError('アウトロ用の動画サイズを取得できません。')
                width, height = map(int, dimensions.groups())
                if crop_x is not None:
                    width, height = 720, 1280
                poster = card(Path(work) / 'outro.png', width, height)
                part = Path(work) / 'outro.mkv'
                render(base + ['-loop', '1', '-framerate', rate[1] if rate else '30', '-i', str(poster),
                               '-stream_loop', '-1', '-i', str(music_path()), '-t', str(DURATION),
                               '-map', '0:v', '-map', '1:a', '-vf', f'fade=t=in:d=0.5,fade=t=out:st={DURATION-1.2}:d=1.2',
                               '-af', f'volume={VOLUME},afade=t=out:st={DURATION-1.2}:d=1.2',
                               '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p',
                               '-c:a', 'pcm_s16le', '-ar', '48000', '-ac', '2'] + progress + [str(part)], log, elapsed)
                parts.append(part)
            if len(parts) > 1:
                manifest = Path(work) / "concat.txt"
                manifest.write_text("".join(f"file '{part.name}'\n" for part in parts), encoding="utf-8")
                render(base + ["-f", "concat", "-safe", "1", "-i", str(manifest),
                               "-map", "0", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                               "-movflags", "+faststart"]
                       + progress + [str(temporary)], log, total, 0)
        if not temporary.is_file() or temporary.stat().st_size == 0:
            raise RuntimeError("出力したMP4を確認できません。")
        temporary.rename(output)
        result = {"version": 1, "kind": "local_clip", "title": request.title or source.stem,
                  "source_url": request.source_url, "source_file": str(source),
                  "requested_range": list(intervals[0]) if len(intervals) == 1 else None,
                  "requested_ranges": [list(pair) for pair in intervals], "output": str(output),
                  "output_size": output.stat().st_size,
                  "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
        if request.range_titles:
            result["range_titles"] = list(request.range_titles)
        if request.captions:
            result["captions"] = request.captions
            result["render_style"] = {"english_outline": 1.5, "body_expansion": .35, "reference_height": 720, "outro_seconds": DURATION if ending else 0}
        (folder / "clip.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return result
    finally:
        temporary.unlink(missing_ok=True)
