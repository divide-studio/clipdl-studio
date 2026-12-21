"""Decode bounded windows of source audio for the subtitle timeline."""
import os
import subprocess
from array import array
from pathlib import Path
from threading import BoundedSemaphore

import imageio_ffmpeg

WINDOW_SECONDS = 20
PEAKS_PER_SECOND = 100
SAMPLE_RATE = 8000
_DECODERS = BoundedSemaphore(2)


def waveform(path: Path, index: int) -> list[int]:
    """Each peak is the absolute amplitude of 10 ms of mono PCM."""
    command = [
        imageio_ffmpeg.get_ffmpeg_exe(), '-nostdin', '-v', 'error',
        '-ss', str(index * WINDOW_SECONDS), '-i', str(path),
        '-t', str(WINDOW_SECONDS), '-map', '0:a:0', '-ac', '1',
        '-af', f'aresample={SAMPLE_RATE}:async=1:first_pts=0',
        '-f', 's16le', 'pipe:1',
    ]
    with _DECODERS:
        result = subprocess.run(command, capture_output=True, check=True, timeout=20,
                                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    samples = array('h', result.stdout)
    stride = SAMPLE_RATE // PEAKS_PER_SECOND
    return [max(map(abs, samples[i:i + stride])) for i in range(0, len(samples), stride)]
