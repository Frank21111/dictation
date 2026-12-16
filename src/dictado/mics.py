"""Mics: list PulseAudio/PipeWire input sources, pick the current one, rotate.

The chosen Mic persists in protocol.MIC_FILE. Standard library only, so that rotating
the Mic (a keypress) is instant.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass

from .protocol import MIC_FILE, ensure_dirs

_NOISE_WORDS = (" Analog Stereo", " Digital Stereo", " Mono", " Audio")


@dataclass(frozen=True)
class Mic:
    source: str  # PulseAudio source name, passed to `parec --device`
    label: str  # short human name shown in the Pill


def parse_sources(pactl_output: str) -> list[Mic]:
    """Parse `pactl list sources`, skipping `.monitor` sources (they capture output)."""
    mics, source = [], None
    for line in pactl_output.splitlines():
        line = line.strip()
        if line.startswith("Name:"):
            source = line.split(":", 1)[1].strip()
        elif line.startswith("Description:") and source and not source.endswith(".monitor"):
            label = line.split(":", 1)[1].strip()
            for word in _NOISE_WORDS:
                label = label.replace(word, "")
            mics.append(Mic(source, label.strip() or "Microphone"))
            source = None
    return mics


def _pactl(*args: str) -> str:
    return subprocess.run(["pactl", *args], capture_output=True, text=True).stdout


def list_mics() -> list[Mic]:
    return parse_sources(_pactl("list", "sources"))


def choose(mics: list[Mic], saved: str, preferred: str, system_default: str) -> Mic:
    """Pick the saved Mic, else the first matching `preferred`, else the system default."""
    if not mics:
        return Mic("@DEFAULT_SOURCE@", "Default")
    by_source = {m.source: m for m in mics}
    if saved in by_source:
        return by_source[saved]
    if preferred:
        p = preferred.lower()
        for m in mics:
            if p in m.source.lower() or p in m.label.lower():
                return m
    return by_source.get(system_default, mics[0])


def _saved() -> str:
    try:
        return MIC_FILE.read_text().strip()
    except FileNotFoundError:
        return ""


def current_mic(preferred: str = "") -> Mic:
    return choose(list_mics(), _saved(), preferred, _pactl("get-default-source").strip())


def rotate_mic(preferred: str = "") -> Mic:
    """Switch to the next Mic and persist the choice."""
    mics = list_mics()
    if not mics:
        return current_mic(preferred)
    current = choose(mics, _saved(), preferred, _pactl("get-default-source").strip())
    nxt = mics[(mics.index(current) + 1) % len(mics)] if current in mics else mics[0]
    ensure_dirs()
    MIC_FILE.write_text(nxt.source)
    return nxt
