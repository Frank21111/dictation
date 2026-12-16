"""Píldora flotante con el estado del dictado.

Dibujada con cairo (fondo opaco propio), no toma el foco (no corta la sesión) y se cierra
sola cuando desaparece el archivo de estado. Corre con el python del sistema, que es el
que tiene PyGObject: python3 -m dictado.indicador"""
import math, os, time, gi
gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, Gdk, GLib, Pango, PangoCairo

from .paths import STATE

ESTADOS = {  # color del acento (r, g, b), texto
    "cargando": ((0.62, 0.64, 0.70), "Cargando modelo"),
    "escuchando": ((0.94, 0.27, 0.27), "Escuchando"),
    "hablando": ((0.20, 0.83, 0.45), "Te escucho"),
    "transcribiendo": ((0.98, 0.65, 0.15), "Transcribiendo"),
    "microfono": ((0.38, 0.65, 1.00), "Micrófono"),
}
W, H = 440, 52
estado = ["cargando", "es", ""]
t0 = time.monotonic()

win = Gtk.Window(type=Gtk.WindowType.POPUP)
win.set_keep_above(True)
win.set_accept_focus(False)
win.set_app_paintable(True)
win.set_default_size(W, H)
visual = win.get_screen().get_rgba_visual()
compuesto = visual is not None and win.get_screen().is_composited()
if compuesto:
    win.set_visual(visual)


def redondeado(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def texto(cr, s, x, y, size, rgba, bold=False):
    lay = PangoCairo.create_layout(cr)
    lay.set_font_description(Pango.FontDescription(f"Inter, Ubuntu, Sans {'Bold' if bold else 'Medium'} {size}"))
    lay.set_text(s, -1)
    # centrado por la caja de tinta de una referencia fija ("Hx"): todos los textos
    # comparten línea base, sin importar acentos, descendentes o tamaño de fuente
    ref = PangoCairo.create_layout(cr)
    ref.set_font_description(lay.get_font_description())
    ref.set_text("H", -1)
    tinta, _ = ref.get_pixel_extents()
    cr.set_source_rgba(*rgba)
    cr.move_to(x, y - (tinta.y + tinta.height / 2))
    PangoCairo.show_layout(cr, lay)
    return lay.get_pixel_size()[0]


def medir(cr, s, size, bold=False):
    lay = PangoCairo.create_layout(cr)
    lay.set_font_description(Pango.FontDescription(f"Inter, Ubuntu, Sans {'Bold' if bold else 'Medium'} {size}"))
    lay.set_text(s, -1)
    return lay.get_pixel_size()[0]


def icono_mic(cr, x, cy, rgb):
    """Micrófono vectorial: centrado exacto en cy (los emoji desalinean la línea)."""
    cr.set_source_rgb(*rgb)
    redondeado(cr, x - 2.5, cy - 7, 5, 9, 2.5); cr.fill()
    cr.set_line_width(1.4)
    cr.arc(x, cy - 0.5, 4.3, 0, math.pi); cr.stroke()
    cr.move_to(x, cy + 3.8); cr.line_to(x, cy + 6.5); cr.stroke()
    cr.move_to(x - 2.5, cy + 6.5); cr.line_to(x + 2.5, cy + 6.5); cr.stroke()


def dibujar(_, cr):
    st, lang, mic = estado
    (r, g, b), etiqueta = ESTADOS.get(st, ((0.6, 0.6, 0.6), st))
    t = time.monotonic() - t0
    cr.set_operator(0)  # CLEAR: esquinas transparentes
    cr.paint()
    cr.set_operator(2)  # OVER
    if not compuesto:
        cr.set_source_rgb(0.08, 0.08, 0.10); cr.paint()
    # fondo opaco oscuro con borde sutil
    W = ancho_actual[0]
    redondeado(cr, 1, 1, W - 2, H - 2, (H - 2) / 2)
    cr.set_source_rgba(0.07, 0.07, 0.09, 0.97); cr.fill_preserve()
    cr.set_source_rgba(1, 1, 1, 0.10); cr.set_line_width(1); cr.stroke()
    # acento: punto con halo pulsante (o barras si hablás, o spinner si transcribe/carga)
    cx, cy = 28, H / 2
    if st == "hablando":
        for i in range(4):
            a = 5 + 9 * abs(math.sin(t * 7 + i * 1.3))
            cr.set_source_rgb(r, g, b)
            redondeado(cr, cx - 11 + i * 6, cy - a / 2, 3.5, a, 1.7); cr.fill()
    elif st in ("transcribiendo", "cargando"):
        cr.set_line_width(2.6); cr.set_line_cap(1)
        cr.set_source_rgba(r, g, b, 0.25); cr.arc(cx, cy, 8, 0, 2 * math.pi); cr.stroke()
        cr.set_source_rgb(r, g, b); cr.arc(cx, cy, 8, t * 6, t * 6 + 1.8); cr.stroke()
    else:
        halo = (math.sin(t * 3) + 1) / 2
        cr.set_source_rgba(r, g, b, 0.18 + 0.2 * halo); cr.arc(cx, cy, 6 + 5 * halo, 0, 2 * math.pi); cr.fill()
        cr.set_source_rgb(r, g, b); cr.arc(cx, cy, 5, 0, 2 * math.pi); cr.fill()
    texto(cr, etiqueta, 48, cy, 11, (0.96, 0.96, 0.97, 1), bold=True)
    ancho = max(medir(cr, e, 11, True) for _, e in ESTADOS.values())  # ancho estable entre estados
    # micrófono en uso
    x = 48 + ancho + 14
    cr.set_source_rgba(1, 1, 1, 0.14); cr.rectangle(x, cy - 10, 1, 20); cr.fill()
    icono_mic(cr, x + 17, cy, (0.78, 0.79, 0.83) if st != "microfono" else (r, g, b))
    mic_txt = mic if len(mic) <= 24 else mic[:23] + "…"
    fin = x + 27 + texto(cr, mic_txt, x + 27, cy, 9, (0.88, 0.89, 0.92, 1) if st == "microfono" else (0.78, 0.79, 0.83, 1),
          bold=st == "microfono")
    # chip de idioma
    if lang:
        chip_x = fin + 16
        fin = chip_x + 34
        redondeado(cr, chip_x, cy - 11, 34, 22, 7)
        cr.set_source_rgba(1, 1, 1, 0.13); cr.fill()
        texto(cr, lang.upper(), chip_x + 9, cy, 9, (0.96, 0.96, 0.97, 1), bold=True)
    ajustar(int(fin + 18))
    return True


area = Gtk.DrawingArea()
area.connect("draw", dibujar)
win.add(area)


ancho_actual = [W]


def ajustar(w):
    if w != ancho_actual[0]:
        ancho_actual[0] = w
        win.resize(w, H)
        ubicar()


def ubicar():
    W = ancho_actual[0]
    disp = Gdk.Display.get_default()
    mon = disp.get_primary_monitor() or disp.get_monitor(0)
    g = mon.get_workarea()
    win.move(g.x + (g.width - W) // 2, g.y + g.height - H - 36)


def leer():
    try:
        with open(STATE) as f:
            partes = f.read().strip().split("|")
        if len(partes) >= 2:
            estado[:] = (partes + [""])[:3]
    except FileNotFoundError:
        Gtk.main_quit()
        return False
    area.queue_draw()
    return True


ubicar()
win.show_all()
leer()
GLib.timeout_add(33, leer)
Gtk.main()
