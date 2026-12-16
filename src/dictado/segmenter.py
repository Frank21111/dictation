"""Segmenter: turns a stream of audio chunks into Utterances.

An Utterance is the speech between two pauses. Speech is detected with a VAD
probability (hysteresis: `speech_threshold` to start, `release_threshold` to continue)
AND an energy floor calibrated to the room noise, so background noise never counts.

Pure logic: no I/O, no clock (time is counted in chunks). The VAD is injected, which
lets tests drive it with scripted probabilities.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from .audio import CHUNK_MS
from .config import AudioConfig

PREROLL_MS = 300  # audio kept from just before speech starts, so first syllables survive
MIN_ENERGY = 0.004  # energy floor even in a perfectly silent room
CALIBRATION_CHUNKS = 16  # ~0.5 s


@dataclass(frozen=True)
class SpeechStarted:
    """Emitted on the first chunk of an Utterance (the Pill switches to `speaking`)."""


@dataclass(frozen=True)
class Utterance:
    audio: np.ndarray  # float32 mono at audio.SAMPLE_RATE
    speech_ms: int  # voiced duration, excluding trailing silence and preroll


@dataclass(frozen=True)
class UtteranceDropped:
    """An Utterance closed but was too short to be speech (a cough, a click)."""


Event = SpeechStarted | Utterance | UtteranceDropped | None


def rms(chunk: np.ndarray) -> float:
    return float(np.sqrt(np.mean(chunk**2))) if len(chunk) else 0.0


class Segmenter:
    def __init__(self, cfg: AudioConfig, vad: Callable[[np.ndarray], float]) -> None:
        self.cfg = cfg
        self.vad = vad
        self.energy_threshold = MIN_ENERGY
        self.silence_ms = 0  # since the last speech, while not inside an Utterance
        self._preroll: deque[np.ndarray] = deque(maxlen=PREROLL_MS // CHUNK_MS)
        self._chunks: list[np.ndarray] = []
        self._speech_ms = 0
        self._trailing_ms = 0

    @property
    def in_utterance(self) -> bool:
        return bool(self._chunks)

    def calibrate(self, chunks: list[np.ndarray]) -> float:
        """Measure room noise from speech-free chunks; also warms up the VAD state."""
        for c in chunks:
            self.vad(c)
        noise = rms(np.concatenate(chunks)) if chunks else 0.0
        self.energy_threshold = max(noise * self.cfg.noise_factor, MIN_ENERGY)
        return noise

    def feed(self, chunk: np.ndarray) -> Event:
        threshold = self.cfg.release_threshold if self.in_utterance else self.cfg.speech_threshold
        is_speech = rms(chunk) > self.energy_threshold and self.vad(chunk) > threshold

        if not self.in_utterance:
            if not is_speech:
                self._preroll.append(chunk)
                self.silence_ms += CHUNK_MS
                return None
            self._chunks = [*self._preroll, chunk]
            self._preroll.clear()
            self._speech_ms, self._trailing_ms, self.silence_ms = CHUNK_MS, 0, 0
            return SpeechStarted()

        self._chunks.append(chunk)
        if is_speech:
            self._speech_ms += CHUNK_MS
            self._trailing_ms = 0
        else:
            self._trailing_ms += CHUNK_MS
        too_long = len(self._chunks) * CHUNK_MS >= self.cfg.max_utterance_s * 1000
        if self._trailing_ms >= self.cfg.end_pause_ms or too_long:
            return self.flush() or UtteranceDropped()
        return None

    def flush(self) -> Utterance | None:
        """Close the current Utterance now (e.g. on stop). None if it is too short."""
        if not self.in_utterance:
            return None
        audio, speech_ms = np.concatenate(self._chunks), self._speech_ms
        self._chunks, self._speech_ms, self._trailing_ms = [], 0, 0
        if speech_ms < self.cfg.min_speech_ms:
            return None
        return Utterance(audio, speech_ms)
