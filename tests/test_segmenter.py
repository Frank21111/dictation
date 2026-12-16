"""Segmenter behavior, driven by synthetic audio and a fake VAD (no model, no mic)."""

import numpy as np

from dictado.audio import CHUNK_MS, CHUNK_SAMPLES
from dictado.config import AudioConfig
from dictado.segmenter import PREROLL_MS, Segmenter, SpeechStarted, Utterance, UtteranceDropped

LOUD = np.full(CHUNK_SAMPLES, 0.1, np.float32)  # speech-level energy
QUIET = np.full(CHUNK_SAMPLES, 0.001, np.float32)  # room noise


def fake_vad(chunk):
    """Speech probability from loudness: lets tests script speech with LOUD/QUIET."""
    return 0.9 if chunk[0] > 0.05 else 0.05


def make(**overrides):
    seg = Segmenter(AudioConfig(**overrides), fake_vad)
    seg.calibrate([QUIET] * 16)
    return seg


def feed(seg, chunks):
    return [e for e in (seg.feed(c) for c in chunks) if e is not None]


def ms(n):
    return -(-n // CHUNK_MS)  # chunks needed to cover n ms


def test_silence_produces_nothing():
    seg = make()
    assert feed(seg, [QUIET] * 100) == []
    assert seg.silence_ms == 100 * CHUNK_MS


def test_pause_closes_an_utterance():
    seg = make(end_pause_ms=700)
    events = feed(seg, [LOUD] * ms(1000) + [QUIET] * ms(700))
    assert isinstance(events[0], SpeechStarted)
    assert isinstance(events[1], Utterance)
    assert events[1].speech_ms >= 1000


def test_short_pause_does_not_split():
    seg = make(end_pause_ms=700)
    events = feed(seg, [LOUD] * ms(500) + [QUIET] * ms(300) + [LOUD] * ms(500) + [QUIET] * ms(700))
    assert [type(e) for e in events] == [SpeechStarted, Utterance]


def test_too_short_is_dropped():
    seg = make(min_speech_ms=250)
    events = feed(seg, [LOUD] * 2 + [QUIET] * ms(700))
    assert [type(e) for e in events] == [SpeechStarted, UtteranceDropped]


def test_max_length_forces_a_cut():
    seg = make(max_utterance_s=1)
    events = feed(seg, [LOUD] * ms(2500))
    assert sum(isinstance(e, Utterance) for e in events) == 2


def test_preroll_keeps_audio_before_speech():
    seg = make(end_pause_ms=700)
    events = feed(seg, [QUIET] * 50 + [LOUD] * ms(500) + [QUIET] * ms(700))
    utterance = events[1]
    voiced_and_pause = (ms(500) + ms(700)) * CHUNK_SAMPLES
    assert len(utterance.audio) == voiced_and_pause + (PREROLL_MS // CHUNK_MS) * CHUNK_SAMPLES


def test_noise_below_energy_threshold_is_ignored_even_if_vad_fires():
    seg = Segmenter(AudioConfig(), lambda chunk: 0.99)  # a VAD that always says "speech"
    seg.calibrate([QUIET] * 16)
    assert feed(seg, [QUIET] * 50) == []


def test_flush_on_stop_returns_pending_speech():
    seg = make()
    feed(seg, [LOUD] * ms(600))
    assert isinstance(seg.flush(), Utterance)
    assert seg.flush() is None
