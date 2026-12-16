"""Pill: the floating on-screen indicator of the current Status.

Draws itself with cairo (its own opaque background), sits bottom-center of the primary
monitor, and exits as soon as the Status file disappears.

Invariants:
- It must never take keyboard focus: a focus change ends the Session.
- Only one Pill runs at a time (protocol.PILL_LOCK).

Runs with the system Python, which has PyGObject: `/usr/bin/python3 -m dictado.pill`.
"""

from __future__ import annotations

import fcntl
import math
import sys
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango, PangoCairo  # noqa: E402

from . import protocol  # noqa: E402
from .protocol import Phase  # noqa: E402

LOOK = {  # phase -> (accent rgb, label)
    Phase.LOADING: ((0.62, 0.64, 0.70), "Loading model"),
    Phase.LISTENING: ((0.94, 0.27, 0.27), "Listening"),
    Phase.SPEAKING: ((0.20, 0.83, 0.45), "Hearing you"),
    Phase.TRANSCRIBING: ((0.98, 0.65, 0.15), "Transcribing"),
    Phase.MIC_SWITCHED: ((0.38, 0.65, 1.00), "Microphone"),
}
HEIGHT = 52
BOTTOM_MARGIN = 36
FRAME_MS = 33
FONT = "Inter, Ubuntu, Sans"
TEXT = (0.96, 0.96, 0.97, 1)
MUTED = (0.78, 0.79, 0.83, 1)


# ── Drawing helpers ──────────────────────────────────────────────────────────────


def rounded_rect(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def _layout(cr, text, size, bold):
    layout = PangoCairo.create_layout(cr)
    layout.set_font_description(Pango.FontDescription(f"{FONT} {'Bold' if bold else 'Medium'} {size}"))
    layout.set_text(text, -1)
    return layout


def text_width(cr, text, size, bold=False) -> int:
    return _layout(cr, text, size, bold).get_pixel_size()[0]


def draw_text(cr, text, x, center_y, size, rgba, bold=False) -> int:
    """Draw text vertically centered on the cap height, so every text shares a baseline
    regardless of accents, descenders or size. Returns the width."""
    layout = _layout(cr, text, size, bold)
    ink, _ = _layout(cr, "H", size, bold).get_pixel_extents()
    cr.set_source_rgba(*rgba)
    cr.move_to(x, center_y - (ink.y + ink.height / 2))
    PangoCairo.show_layout(cr, layout)
    return layout.get_pixel_size()[0]


def draw_mic_icon(cr, x, center_y, rgb):
    """Vector icon (an emoji would sit off the text baseline)."""
    cr.set_source_rgb(*rgb)
    rounded_rect(cr, x - 2.5, center_y - 7, 5, 9, 2.5)
    cr.fill()
    cr.set_line_width(1.4)
    cr.arc(x, center_y - 0.5, 4.3, 0, math.pi)
    cr.stroke()
    cr.move_to(x, center_y + 3.8)
    cr.line_to(x, center_y + 6.5)
    cr.stroke()
    cr.move_to(x - 2.5, center_y + 6.5)
    cr.line_to(x + 2.5, center_y + 6.5)
    cr.stroke()


def draw_accent(cr, phase, rgb, x, y, t):
    """Animated accent: bars while speaking, spinner while busy, pulsing dot otherwise."""
    r, g, b = rgb
    if phase is Phase.SPEAKING:
        for i in range(4):
            h = 5 + 9 * abs(math.sin(t * 7 + i * 1.3))
            cr.set_source_rgb(r, g, b)
            rounded_rect(cr, x - 11 + i * 6, y - h / 2, 3.5, h, 1.7)
            cr.fill()
    elif phase in (Phase.TRANSCRIBING, Phase.LOADING):
        cr.set_line_width(2.6)
        cr.set_line_cap(1)
        cr.set_source_rgba(r, g, b, 0.25)
        cr.arc(x, y, 8, 0, 2 * math.pi)
        cr.stroke()
        cr.set_source_rgb(r, g, b)
        cr.arc(x, y, 8, t * 6, t * 6 + 1.8)
        cr.stroke()
    else:
        pulse = (math.sin(t * 3) + 1) / 2
        cr.set_source_rgba(r, g, b, 0.18 + 0.2 * pulse)
        cr.arc(x, y, 6 + 5 * pulse, 0, 2 * math.pi)
        cr.fill()
        cr.set_source_rgb(r, g, b)
        cr.arc(x, y, 5, 0, 2 * math.pi)
        cr.fill()


# ── Window ───────────────────────────────────────────────────────────────────────


class Pill:
    def __init__(self) -> None:
        self.status = protocol.read_status() or protocol.Status(Phase.LOADING)
        self.width = 300
        self.started = time.monotonic()

        # POPUP: no decorations and, crucially, never takes focus.
        self.win = Gtk.Window(type=Gtk.WindowType.POPUP)
        self.win.set_keep_above(True)
        self.win.set_accept_focus(False)
        self.win.set_app_paintable(True)
        screen = self.win.get_screen()
        visual = screen.get_rgba_visual()
        self.composited = visual is not None and screen.is_composited()
        if self.composited:
            self.win.set_visual(visual)
        area = Gtk.DrawingArea()
        area.connect("draw", self.draw)
        self.win.add(area)
        self.area = area
        self.win.set_default_size(self.width, HEIGHT)

    def place(self) -> None:
        display = Gdk.Display.get_default()
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        g = monitor.get_workarea()
        self.win.move(g.x + (g.width - self.width) // 2, g.y + g.height - HEIGHT - BOTTOM_MARGIN)

    def fit(self, width: int) -> None:
        if width != self.width:
            self.width = width
            self.win.resize(width, HEIGHT)
            self.place()

    def draw(self, _widget, cr) -> bool:
        s = self.status
        rgb, label = LOOK[s.phase]
        cy = HEIGHT / 2
        cr.set_operator(0)  # CLEAR: transparent corners
        cr.paint()
        cr.set_operator(2)  # OVER
        if not self.composited:
            cr.set_source_rgb(0.08, 0.08, 0.10)
            cr.paint()
        rounded_rect(cr, 1, 1, self.width - 2, HEIGHT - 2, (HEIGHT - 2) / 2)
        cr.set_source_rgba(0.07, 0.07, 0.09, 0.97)
        cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.10)
        cr.set_line_width(1)
        cr.stroke()

        draw_accent(cr, s.phase, rgb, 28, cy, time.monotonic() - self.started)
        draw_text(cr, label, 48, cy, 11, TEXT, bold=True)
        # Fixed label column (widest label), so the Pill doesn't jump between phases.
        x = 48 + max(text_width(cr, lbl, 11, True) for _, lbl in LOOK.values()) + 14
        cr.set_source_rgba(1, 1, 1, 0.14)
        cr.rectangle(x, cy - 10, 1, 20)
        cr.fill()

        notice = s.phase is Phase.MIC_SWITCHED
        draw_mic_icon(cr, x + 17, cy, rgb if notice else MUTED[:3])
        mic = s.mic if len(s.mic) <= 24 else s.mic[:23] + "…"
        end = x + 27 + draw_text(cr, mic, x + 27, cy, 9, (0.88, 0.89, 0.92, 1) if notice else MUTED, bold=notice)

        if s.lang:
            chip = end + 16
            rounded_rect(cr, chip, cy - 11, 34, 22, 7)
            cr.set_source_rgba(1, 1, 1, 0.13)
            cr.fill()
            draw_text(cr, s.lang.upper(), chip + 9, cy, 9, TEXT, bold=True)
            end = chip + 34
        self.fit(int(end + 18))
        return True

    def tick(self) -> bool:
        status = protocol.read_status()
        if status is None:  # Status cleared: the Session is over
            Gtk.main_quit()
            return False
        self.status = status
        self.area.queue_draw()
        return True

    def run(self) -> None:
        self.place()
        self.win.show_all()
        GLib.timeout_add(FRAME_MS, self.tick)
        Gtk.main()


def main() -> None:
    protocol.ensure_dirs()
    with open(protocol.PILL_LOCK, "w") as lock:  # held for the Pill's whole life
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit(0)  # a Pill is already showing
        if protocol.read_status() is not None:
            Pill().run()


if __name__ == "__main__":
    main()
