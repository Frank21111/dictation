"""run_session: one Session, from keypress to stop.

Wires Recorder -> Segmenter -> Transcriber -> Typist and reports Status. Pending
Commands arrive through `inbox`; the Session checks it once per audio chunk.
"""

from __future__ import annotations

import logging
import queue
from collections.abc import Callable
from enum import StrEnum

from .audio import Recorder
from .config import Config
from .mics import Mic
from .protocol import Command, Phase, Request
from .segmenter import CALIBRATION_CHUNKS, Segmenter, SpeechStarted, Utterance, UtteranceDropped
from .transcriber import Transcriber
from .typist import Typist

log = logging.getLogger(__name__)


class EndReason(StrEnum):
    STOPPED = "stopped"  # STOP command
    QUIT = "quit"  # QUIT command
    MIC_CHANGED = "mic_changed"  # MIC command: the caller reopens with the new Mic
    FOCUS_LOST = "focus_lost"
    SILENCE = "silence"  # max_silence_s without speech
    MIC_FAILED = "mic_failed"  # the device stopped delivering audio


_COMMAND_ENDS = {Command.STOP: EndReason.STOPPED, Command.QUIT: EndReason.QUIT, Command.MIC: EndReason.MIC_CHANGED}


def run_session(
    lang: str,
    mic: Mic,
    cfg: Config,
    transcriber: Transcriber,
    vad: Callable,
    inbox: queue.Queue[Request],
    set_phase: Callable[[Phase], None],
) -> EndReason:
    vad.reset()
    segmenter = Segmenter(cfg.audio, vad)
    typist = Typist(guard_focus=cfg.session.stop_on_focus_change)

    def deliver(utterance: Utterance | None) -> bool:
        """Transcribe and type. False if focus was lost (the Session must end)."""
        if utterance is None:
            return True
        set_phase(Phase.TRANSCRIBING)
        ok = typist.type(transcriber.transcribe(utterance.audio, lang))
        set_phase(Phase.LISTENING)
        return ok

    with Recorder(mic.source) as rec:
        calibration = [c for c in (rec.read() for _ in range(CALIBRATION_CHUNKS)) if c is not None]
        noise = segmenter.calibrate(calibration)
        log.info("session %s [%s]: noise rms=%.4f threshold=%.4f", lang, mic.label, noise, segmenter.energy_threshold)
        set_phase(Phase.LISTENING)

        while True:
            try:
                request = inbox.get_nowait()
            except queue.Empty:
                request = None
            if request and request.command in _COMMAND_ENDS:
                deliver(segmenter.flush())  # type what was said right before the keypress
                return _COMMAND_ENDS[request.command]

            chunk = rec.read()
            if chunk is None:
                log.warning("the mic stopped delivering audio")
                return EndReason.MIC_FAILED
            if typist.focus_lost():
                return EndReason.FOCUS_LOST

            event = segmenter.feed(chunk)
            if isinstance(event, SpeechStarted):
                set_phase(Phase.SPEAKING)
            elif isinstance(event, UtteranceDropped):
                set_phase(Phase.LISTENING)
            elif isinstance(event, Utterance) and not deliver(event):
                return EndReason.FOCUS_LOST
            if segmenter.silence_ms >= cfg.session.max_silence_s * 1000:
                return EndReason.SILENCE
