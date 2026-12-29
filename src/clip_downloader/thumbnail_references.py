"""Source-frame references for thumbnail creation."""
import hashlib
import math
import os
import subprocess
import tempfile
import threading
from functools import lru_cache
from pathlib import Path

import imageio_ffmpeg

from clip_downloader.local_clip import media_info

_DECODERS = threading.BoundedSemaphore(2)


def candidate_frame(source, milliseconds):
    return _frame(source, Path(source).stat().st_mtime_ns, milliseconds)


@lru_cache(maxsize=100)
def _frame(source, modified, milliseconds):
    """Return one small, temporary image without writing a thumbnail to the project."""
    with _DECODERS:
        return subprocess.run([
            imageio_ffmpeg.get_ffmpeg_exe(), '-nostdin', '-v', 'error', '-ss', str(milliseconds / 1000),
            '-i', str(source), '-frames:v', '1', '-vf', 'scale=192:108:force_original_aspect_ratio=decrease',
            '-f', 'image2pipe', '-c:v', 'mjpeg', 'pipe:1',
        ], capture_output=True, timeout=15, check=True,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0).stdout


def reference_folder(source, directory):
    source = Path(source).resolve()
    info = source.stat()
    identity = f'{source}|{info.st_size}|{info.st_mtime_ns}'
    key = hashlib.sha256(identity.encode('utf-8')).hexdigest()[:16]
    return Path(directory) / 'thumbnail-references' / key


def reference_path(source, directory, time):
    if type(time) not in (int, float) or not math.isfinite(time) or not 0 <= time <= 1e9:
        raise ValueError('参考画像の時刻を確認してください。')
    return reference_folder(source, directory) / f'frame-{round(time*100):012d}.png'


def capture_reference(source, directory, time):
    target = reference_path(source, directory, time)
    duration, _ = media_info(source)
    if time >= duration:
        raise ValueError('動画の終了より前の時刻を指定してください。')
    time = round(time, 2)
    if target.is_file():
        return {'time': time, 'path': str(target), 'image': f'thumbnail/{time:.2f}'}
    target.parent.mkdir(parents=True, exist_ok=True)
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    with tempfile.TemporaryDirectory(prefix='capture-', dir=target.parent) as temporary:
        output = Path(temporary) / 'frame.png'
        try:
            result = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-loglevel', 'error',
                                     '-nostdin', '-ss', str(time), '-i', str(source), '-frames:v', '1',
                                     '-vf', r'scale=w=min(1920\,iw):h=-2', str(output)],
                                    capture_output=True, timeout=45, check=False, creationflags=flags)
        except subprocess.TimeoutExpired as error:
            raise ValueError('参考画像の保存が時間切れです。別の時刻で再試行してください。') from error
        if result.returncode or not output.is_file():
            raise ValueError('指定時刻の画像を保存できません。動画の終端付近なら少し前を指定してください。')
        output.replace(target)
    return {'time': time, 'path': str(target), 'image': f'thumbnail/{time:.2f}'}
