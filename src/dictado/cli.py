"""CLI: what every keypress runs (`bin/dictado` is a thin shim over this module).

Decides what a keypress means (start, stop, rotate the Mic), starts the Server and the
Pill when needed, and talks to the Server only through `protocol`.

Standard library only, so a keypress responds in ~50 ms. A test enforces that this
module never imports faster_whisper or numpy.
"""

from __future__ import annotations

import glob
import os
import subprocess
import sys
import time
from pathlib import Path

from . import config, protocol
from .mics import current_mic, list_mics, rotate_mic
from .protocol import Command, Phase, Request, Status

SRC_DIR = Path(__file__).resolve().parent.parent  # contains the `dictado` package
SYSTEM_PYTHON = "/usr/bin/python3"  # has PyGObject (GTK) for the Pill; the venv does not
MIC_NOTICE_S = 2.0


def _detach(cmd: list[str], env: dict | None = None) -> None:
    protocol.ensure_dirs()
    with open(protocol.LOG_FILE, "a") as log:
        subprocess.Popen(cmd, env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)


def _with_pythonpath() -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(SRC_DIR), env.get("PYTHONPATH")]))
    return env


def start_server(lang: str) -> None:
    env = _with_pythonpath()
    # CUDA libraries installed as pip wheels (nvidia-cublas/cudnn) live inside the venv.
    libs = glob.glob(os.path.join(sys.prefix, "lib", "python3*", "site-packages", "nvidia", "*", "lib"))
    env["LD_LIBRARY_PATH"] = os.pathsep.join(filter(None, [*libs, env.get("LD_LIBRARY_PATH")]))
    _detach([sys.executable, "-m", "dictado.server", lang], env)


def show_pill() -> None:
    """Start the Pill unless one is running (it holds protocol.PILL_LOCK)."""
    _detach([SYSTEM_PYTHON, "-m", "dictado.pill"], _with_pythonpath())


# ── Commands ─────────────────────────────────────────────────────────────────────


def toggle(lang: str) -> None:
    """The language key: start a Session, or stop the one in progress."""
    reply = protocol.send(Request(Command.STATUS))
    if reply is None:
        start_server(lang)
    elif reply.in_session:
        protocol.send(Request(Command.STOP))
        return
    else:
        protocol.send(Request(Command.START, lang))
    _wait_for_status()
    show_pill()


def switch_mic() -> None:
    """Rotate the Mic. In a Session the Server reopens audio; otherwise show a notice."""
    mic = rotate_mic(config.load().audio.preferred_mic)
    reply = protocol.send(Request(Command.STATUS))
    if reply is not None and reply.in_session:
        protocol.send(Request(Command.MIC))
        return
    nonce = str(time.time_ns())
    protocol.write_status(Status(Phase.MIC_SWITCHED, "", mic.label, nonce))
    show_pill()
    _detach([sys.executable, "-m", "dictado.cli", "_expire-notice", nonce], _with_pythonpath())


def expire_notice(nonce: str) -> None:
    """Hide the Mic notice after MIC_NOTICE_S, unless something newer replaced it."""
    time.sleep(MIC_NOTICE_S)
    status = protocol.read_status()
    if status and status.nonce == nonce:
        protocol.write_status(None)


def print_status() -> None:
    reply = protocol.send(Request(Command.STATUS))
    print("server:", "running" if reply else "stopped")
    if reply:
        print("phase: ", reply.phase + (f" ({reply.lang})" if reply.lang else ""))
    print("mic:   ", current_mic(config.load().audio.preferred_mic).label)


def print_mics() -> None:
    current = current_mic(config.load().audio.preferred_mic)
    for m in list_mics():
        print(("* " if m == current else "  ") + f"{m.label}  ({m.source})")


def _wait_for_status(timeout: float = 1.0) -> None:
    """Give the Server a moment to publish its Status, so the Pill has something to draw."""
    end = time.monotonic() + timeout
    while protocol.read_status() is None and time.monotonic() < end:
        time.sleep(0.05)


USAGE = """usage: dictado <lang> | <command>

  <lang>           start listening in that language (es, en, ...); stop if already listening
  mic              rotate the microphone
  stop             stop listening
  quit             shut the server down and free the GPU
  status           show server, phase and microphone
  mics             list microphones (* = in use)
  log              follow the log
  config-example   print the default configuration
"""

COMMANDS = {
    "mic": switch_mic,
    "stop": lambda: protocol.send(Request(Command.STOP)),
    "quit": lambda: protocol.send(Request(Command.QUIT)),
    "status": print_status,
    "mics": print_mics,
    "log": lambda: os.execvp("tail", ["tail", "-n", "30", "-f", str(protocol.LOG_FILE)]),
    "config-example": lambda: print(config.render_example(), end=""),
}


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] in ("-h", "--help", "help"):
        print(USAGE, end="")
        return
    if args[0] == "_expire-notice":  # internal: spawned by switch_mic
        expire_notice(args[1])
        return
    if args[0] != "config-example":
        try:
            config.load()  # fail fast with a clear message on a bad config file
        except config.ConfigError as e:
            sys.exit(f"dictado: {protocol.CONFIG_FILE}: {e}")
    if args[0] in COMMANDS:
        COMMANDS[args[0]]()
    elif args[0].isalpha() and len(args[0]) <= 3:
        toggle(args[0])
    else:
        sys.exit(f"dictado: unknown command '{args[0]}'\n\n{USAGE}")


if __name__ == "__main__":
    main()
