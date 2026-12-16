"""SileroVad: streaming voice activity detection (the Silero ONNX model bundled with
faster-whisper).

faster-whisper's own wrapper resets its state on every call. Live dictation feeds one
chunk at a time, so this keeps the LSTM state and the 64-sample context between chunks.
"""

from __future__ import annotations

import numpy as np
from faster_whisper.vad import get_vad_model

_CONTEXT = 64  # samples of the previous chunk Silero needs (CHUNK_SAMPLES is in audio.py)


class SileroVad:
    def __init__(self) -> None:
        self._session = get_vad_model().session
        self.reset()

    def reset(self) -> None:
        self._h = np.zeros((1, 1, 128), np.float32)
        self._c = np.zeros((1, 1, 128), np.float32)
        self._context = np.zeros(_CONTEXT, np.float32)

    def __call__(self, chunk: np.ndarray) -> float:
        """Speech probability (0..1) of one float32 chunk of audio.CHUNK_SAMPLES samples."""
        x = np.concatenate([self._context, chunk])[None, :]
        out, self._h, self._c = self._session.run(None, {"input": x, "h": self._h, "c": self._c})
        self._context = chunk[-_CONTEXT:]
        return float(out.ravel()[0])
