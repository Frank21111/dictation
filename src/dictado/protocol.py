"""The single source of truth for how processes talk to each other.

Three processes cooperate: the CLI (one per keypress), the Server (long-lived, holds
Whisper) and the Pill (on-screen indicator). This module defines every path, message
and file format they share. Nothing else may hard-code a path or parse these formats.

Standard library only: the CLI and the Pill import it and must start fast.
"""

from __future__ import annotations

import json
import os
import socket
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path

# ── Paths ────────────────────────────────────────────────────────────────────────

_RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/dictado-{os.getuid()}")
_STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
_CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")

RUN_DIR = _RUNTIME / "dictado"  # ephemeral: socket, status, locks
STATE_DIR = _STATE / "dictado"  # persistent: chosen mic, log
CONFIG_FILE = _CONFIG / "dictado" / "config.toml"

SOCKET_PATH = RUN_DIR / "server.sock"
STATUS_FILE = RUN_DIR / "status"
PILL_LOCK = RUN_DIR / "pill.lock"
MIC_FILE = STATE_DIR / "mic"
LOG_FILE = STATE_DIR / "dictado.log"


def ensure_dirs() -> None:
    RUN_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    STATE_DIR.mkdir(parents=True, exist_ok=True)


# ── Status: what the Pill shows ──────────────────────────────────────────────────


class Phase(StrEnum):
    LOADING = "loading"  # Server is loading the model
    LISTENING = "listening"  # Session open, waiting for speech
    SPEAKING = "speaking"  # an Utterance is being recorded
    TRANSCRIBING = "transcribing"  # Whisper is working on an Utterance
    MIC_SWITCHED = "mic_switched"  # brief notice after rotating the Mic


ACTIVE_PHASES = {Phase.LOADING, Phase.LISTENING, Phase.SPEAKING, Phase.TRANSCRIBING}


@dataclass(frozen=True)
class Status:
    """One line in STATUS_FILE: `phase|lang|mic|nonce`. No file means idle (Pill hides)."""

    phase: Phase
    lang: str = ""
    mic: str = ""
    nonce: str = ""  # lets a delayed cleanup remove only the notice it wrote

    def to_line(self) -> str:
        return "|".join((self.phase.value, self.lang, self.mic, self.nonce))

    @classmethod
    def from_line(cls, line: str) -> Status | None:
        parts = ([*line.strip().split("|"), "", "", ""])[:4]
        try:
            return cls(Phase(parts[0]), parts[1], parts[2], parts[3])
        except ValueError:
            return None


def write_status(status: Status | None) -> None:
    """Publish `status` for the Pill, or clear it (Pill hides) with None. Atomic."""
    if status is None:
        STATUS_FILE.unlink(missing_ok=True)
        return
    tmp = STATUS_FILE.with_suffix(".tmp")
    tmp.write_text(status.to_line())
    tmp.replace(STATUS_FILE)


def read_status() -> Status | None:
    try:
        return Status.from_line(STATUS_FILE.read_text())
    except FileNotFoundError:
        return None


# ── Commands: CLI -> Server over a Unix socket ───────────────────────────────────


class Command(StrEnum):
    START = "start"  # start <lang>: open a Session
    STOP = "stop"  # close the Session, typing what was already said
    MIC = "mic"  # the Mic was rotated: reopen audio with the new one
    QUIT = "quit"  # shut the Server down and free the GPU
    STATUS = "status"  # ask for the current Status


@dataclass(frozen=True)
class Request:
    command: Command
    arg: str = ""

    def encode(self) -> bytes:
        return f"{self.command.value} {self.arg}".strip().encode() + b"\n"

    @classmethod
    def decode(cls, raw: bytes) -> Request | None:
        name, _, arg = raw.decode(errors="replace").strip().partition(" ")
        try:
            return cls(Command(name), arg.strip())
        except ValueError:
            return None


@dataclass(frozen=True)
class Reply:
    ok: bool
    phase: str = "idle"  # a Phase value, or "idle"
    lang: str = ""
    mic: str = ""
    error: str = ""

    def encode(self) -> bytes:
        return json.dumps(asdict(self)).encode() + b"\n"

    @classmethod
    def decode(cls, raw: bytes) -> Reply:
        return cls(**json.loads(raw))

    @property
    def in_session(self) -> bool:
        return self.phase in {p.value for p in ACTIVE_PHASES}


def send(request: Request, timeout: float = 2.0) -> Reply | None:
    """Send one Request to the Server. None means no Server is running."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(str(SOCKET_PATH))
            s.sendall(request.encode())
            return Reply.decode(s.makefile("rb").readline())
    except (FileNotFoundError, ConnectionRefusedError):
        return None
