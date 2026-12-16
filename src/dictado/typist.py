"""Typist: types text into the target window (the one focused when the Session began).

Invariant: never type into a different window. If focus moved, `type()` refuses and
the Session ends. X11 only (xdotool); Wayland support would replace this module.
"""

from __future__ import annotations

import subprocess
import time

FOCUS_CHECK_INTERVAL_S = 0.25


def active_window() -> str:
    return subprocess.run(["xdotool", "getactivewindow"], capture_output=True, text=True).stdout.strip()


class Typist:
    def __init__(self, guard_focus: bool = True) -> None:
        self.guard_focus = guard_focus
        self.target = active_window()
        self._typed_any = False
        self._last_check = 0.0
        self._focus_lost = False

    def focus_lost(self) -> bool:
        """Whether focus left the target window. Cheap to call often (rate-limited)."""
        if not self.guard_focus or self._focus_lost:
            return self._focus_lost
        now = time.monotonic()
        if now - self._last_check >= FOCUS_CHECK_INTERVAL_S:
            self._last_check = now
            self._focus_lost = active_window() != self.target
        return self._focus_lost

    def type(self, text: str) -> bool:
        """Type `text` (space-separated from earlier text). False if focus was lost."""
        if self.guard_focus and active_window() != self.target:
            self._focus_lost = True
            return False
        if not text:
            return True
        subprocess.run(
            ["xdotool", "type", "--clearmodifiers", "--delay", "1", "--", (" " if self._typed_any else "") + text]
        )
        self._typed_any = True
        return True
