"""Silero VAD en streaming (el modelo ONNX que trae faster-whisper).

El wrapper de faster-whisper reinicia el estado en cada llamada; acá se conserva el estado
LSTM y los 64 samples de contexto entre bloques, que es lo que necesita el modo en vivo."""
import numpy as np
from faster_whisper.vad import get_vad_model

CHUNK = 512        # samples por bloque a 16 kHz (32 ms)
_CTX = 64


class SileroStream:
    def __init__(self):
        self.sess = get_vad_model().session
        self.reset()

    def reset(self):
        self.h = np.zeros((1, 1, 128), np.float32)
        self.c = np.zeros((1, 1, 128), np.float32)
        self.ctx = np.zeros(_CTX, np.float32)

    def __call__(self, x):
        """Probabilidad de voz (0..1) de un bloque float32 de CHUNK samples."""
        inp = np.concatenate([self.ctx, x])[None, :]
        out, self.h, self.c = self.sess.run(None, {"input": inp, "h": self.h, "c": self.c})
        self.ctx = x[-_CTX:]
        return float(out.ravel()[0])
