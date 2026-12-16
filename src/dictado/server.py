"""Server: the long-lived process that keeps Whisper loaded and runs Sessions.

Listens on protocol.SOCKET_PATH. A listener thread answers every Request at once with
the current Status and queues all but STATUS into `inbox`; the main thread consumes the
queue, so Commands never race. Exits after `idle_shutdown_s` unused, freeing the GPU.

Started by the CLI: `python -m dictado.server <lang>` (opens a Session once loaded).
"""

from __future__ import annotations

import logging
import queue
import socket
import sys
import threading
import time

from . import config, protocol
from .mics import current_mic
from .protocol import Command, Phase, Reply, Request, Status
from .session import EndReason, run_session
from .transcriber import Transcriber
from .vad import SileroVad

log = logging.getLogger("dictado")


class Server:
    def __init__(self, cfg: config.Config) -> None:
        self.cfg = cfg
        self.inbox: queue.Queue[Request] = queue.Queue()
        self.transcriber = Transcriber(cfg.model, cfg.prompts)
        self.vad: SileroVad | None = None
        self.status: Status | None = None  # None = idle

    def set_status(self, status: Status | None) -> None:
        self.status = status
        protocol.write_status(status)

    # ── Socket ──────────────────────────────────────────────────────────────────
    def _bind(self) -> socket.socket:
        if protocol.send(Request(Command.STATUS), timeout=0.5) is not None:
            sys.exit("another dictado server is already running")
        protocol.SOCKET_PATH.unlink(missing_ok=True)  # stale socket left by a crash
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(str(protocol.SOCKET_PATH))
        sock.listen(8)
        return sock

    def _listen(self, sock: socket.socket) -> None:
        while True:
            conn, _ = sock.accept()
            with conn:
                request = Request.decode(conn.makefile("rb").readline())
                if request is None:
                    conn.sendall(Reply(ok=False, error="unknown command").encode())
                    continue
                s = self.status  # reply with the Status *before* the command is handled
                if request.command is not Command.STATUS:
                    self.inbox.put(request)
                reply = Reply(ok=True, phase=s.phase.value, lang=s.lang, mic=s.mic) if s else Reply(ok=True)
                conn.sendall(reply.encode())

    # ── Lifecycle ───────────────────────────────────────────────────────────────
    def run(self, first_lang: str) -> None:
        sock = self._bind()
        threading.Thread(target=self._listen, args=(sock,), daemon=True).start()
        try:
            mic = current_mic(self.cfg.audio.preferred_mic)
            self.set_status(Status(Phase.LOADING, first_lang, mic.label))
            self.transcriber.load()
            self.vad = SileroVad()
            self._loop(first_lang)
        finally:
            self.set_status(None)
            sock.close()
            protocol.SOCKET_PATH.unlink(missing_ok=True)
            log.info("server stopped")

    def _loop(self, first_lang: str) -> None:
        # Keypresses during loading: STOP cancels the first Session, QUIT exits.
        pending = self._drain()
        if Command.QUIT in pending:
            return
        lang = None if Command.STOP in pending else first_lang
        idle_since = time.monotonic()
        while True:
            if lang:
                reason = self._session(lang)
                if reason is EndReason.QUIT:
                    return
                if reason is not EndReason.MIC_CHANGED:  # MIC_CHANGED: reopen, same lang
                    lang = None
                    self.set_status(None)
                idle_since = time.monotonic()
                continue
            self.set_status(None)
            try:
                request = self.inbox.get(timeout=1.0)
            except queue.Empty:
                if time.monotonic() - idle_since > self.cfg.session.idle_shutdown_s:
                    log.info("idle for %ss; shutting down to free memory", self.cfg.session.idle_shutdown_s)
                    return
                continue
            if request.command is Command.START:
                lang = request.arg or "en"
            elif request.command is Command.QUIT:
                return
            # STOP or MIC while idle: nothing to do (the CLI already rotated the Mic).

    def _drain(self) -> set[Command]:
        seen = set()
        while True:
            try:
                seen.add(self.inbox.get_nowait().command)
            except queue.Empty:
                return seen

    def _session(self, lang: str) -> EndReason:
        mic = current_mic(self.cfg.audio.preferred_mic)
        reopening = self.status is not None and self.status.phase is Phase.MIC_SWITCHED
        # While calibrating (~0.5 s): keep showing the mic notice, or "loading".
        self.set_status(Status(Phase.MIC_SWITCHED if reopening else Phase.LOADING, lang, mic.label))

        def set_phase(phase: Phase) -> None:
            self.set_status(Status(phase, lang, mic.label))

        reason = run_session(lang, mic, self.cfg, self.transcriber, self.vad, self.inbox, set_phase)
        log.info("session ended: %s", reason.value)
        if reason is EndReason.MIC_CHANGED:
            new_mic = current_mic(self.cfg.audio.preferred_mic)
            self.set_status(Status(Phase.MIC_SWITCHED, lang, new_mic.label))
        return reason


def main() -> None:
    protocol.ensure_dirs()
    logging.basicConfig(
        filename=protocol.LOG_FILE, level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    for noisy in ("httpx", "httpx2", "huggingface_hub", "faster_whisper"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    lang = sys.argv[1] if len(sys.argv) > 1 else "en"
    try:
        Server(config.load()).run(lang)
    except Exception:
        log.exception("server crashed")
        raise


if __name__ == "__main__":
    main()
