"""Transcriber: Utterance audio -> text, with Whisper (faster-whisper).

Owns model loading (GPU with CPU fallback), decoding options, and the filter that
drops text Whisper invents from noise (hallucinations).
"""

from __future__ import annotations

import logging
import time

import numpy as np

from .audio import SAMPLE_RATE
from .config import ModelConfig

log = logging.getLogger(__name__)

# Phrases Whisper is known to produce from silence or noise (lowercased, exact match).
HALLUCINATIONS = frozenset(
    {
        "gracias.",
        "¡gracias!",
        "gracias por ver el video.",
        "¡suscríbete!",
        "subtítulos realizados por la comunidad de amara.org",
        "thank you.",
        "thanks for watching!",
        "you",
        ".",
    }
)
MAX_NO_SPEECH_PROB = 0.6
MIN_AVG_LOGPROB = -1.0


def is_hallucination(text: str) -> bool:
    return text.strip().lower() in HALLUCINATIONS


class Transcriber:
    def __init__(self, cfg: ModelConfig, prompts: dict[str, str]) -> None:
        self.cfg = cfg
        self.prompts = prompts
        self._model = None

    def load(self) -> None:
        from faster_whisper import WhisperModel  # heavy import: only in the Server

        start = time.monotonic()
        try:
            self._model = WhisperModel(self.cfg.name, device=self.cfg.device, compute_type=self.cfg.compute_type)
        except Exception as e:
            if not self.cfg.cpu_fallback:
                raise
            log.warning(
                "could not load %s on %s (%s); using %s on CPU",
                self.cfg.name,
                self.cfg.device,
                e,
                self.cfg.cpu_fallback,
            )
            self._model = WhisperModel(self.cfg.cpu_fallback, device="cpu", compute_type="int8")
        log.info("model loaded in %.1fs", time.monotonic() - start)

    def transcribe(self, audio: np.ndarray, lang: str) -> str:
        """Text of the Utterance, or "" if it was noise."""
        start = time.monotonic()
        segments, _ = self._model.transcribe(
            audio,
            language=lang,
            beam_size=self.cfg.beam_size,
            vad_filter=False,
            initial_prompt=self.prompts.get(lang),
            condition_on_previous_text=False,
            no_speech_threshold=MAX_NO_SPEECH_PROB,
            log_prob_threshold=MIN_AVG_LOGPROB,
        )
        kept = [s for s in segments if s.no_speech_prob < MAX_NO_SPEECH_PROB and s.avg_logprob > MIN_AVG_LOGPROB]
        text = " ".join(s.text.strip() for s in kept).strip()
        log.info("%.1fs audio -> %.2fs: %r", len(audio) / SAMPLE_RATE, time.monotonic() - start, text)
        return "" if is_hallucination(text) else text
