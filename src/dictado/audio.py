"""Recorder: raw microphone audio as fixed-size float32 chunks, via `parec`.

Audio format constants live here; every other module imports them from this one.
"""

from __future__ import annotations

import subprocess

import numpy as np

SAMPLE_RATE = 16000
CHUNK_SAMPLES = 512  # what Silero VAD expects at 16 kHz
CHUNK_MS = CHUNK_SAMPLES * 1000 // SAMPLE_RATE  # 32 ms


class Recorder:
    """Context manager: `with Recorder(source) as rec: chunk = rec.read()`."""

    def __init__(self, source: str) -> None:
        self.source = source
        self._proc: subprocess.Popen | None = None

    def __enter__(self) -> Recorder:
        self._proc = subprocess.Popen(
            [
                "parec",
                "--device",
                self.source,
                "--rate",
                str(SAMPLE_RATE),
                "--channels",
                "1",
                "--format",
                "s16le",
                "--latency-msec",
                "30",
            ],
            stdout=subprocess.PIPE,
        )
        return self

    def read(self) -> np.ndarray | None:
        """Next chunk, or None if the device stopped delivering audio."""
        raw = self._proc.stdout.read(CHUNK_SAMPLES * 2)
        if len(raw) < CHUNK_SAMPLES * 2:
            return None
        return np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0

    def __exit__(self, *_exc) -> None:
        if self._proc:
            self._proc.terminate()
            self._proc.wait()
