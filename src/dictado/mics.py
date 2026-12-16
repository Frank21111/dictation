"""Micrófonos: listar, elegir el actual y rotar.

Liviano a propósito (solo stdlib + pactl) para que cambiar de micrófono sea instantáneo.
CLI: python3 -m dictado.mics rotar|actual|lista
"""
import os, subprocess, sys

from .paths import MIC_FILE, asegurar_dirs

_SUFIJOS = (" Analog Stereo", " Digital Stereo", " Mono", " Audio")


def _etiqueta(desc):
    for s in _SUFIJOS:
        desc = desc.replace(s, "")
    return desc.strip() or "Micrófono"


def mics():
    """[(nombre_pulse, etiqueta)] de entradas reales (sin los monitores de salida)."""
    out = subprocess.run(["pactl", "list", "sources"], capture_output=True, text=True).stdout
    res, nombre = [], None
    for linea in out.splitlines():
        linea = linea.strip()
        if linea.startswith("Name:"):
            nombre = linea.split(":", 1)[1].strip()
        elif linea.startswith("Description:") and nombre and not nombre.endswith(".monitor"):
            res.append((nombre, _etiqueta(linea.split(":", 1)[1].strip())))
            nombre = None
    return res


def _predeterminado():
    r = subprocess.run(["pactl", "get-default-source"], capture_output=True, text=True)
    return r.stdout.strip()


def mic_actual(preferido=""):
    """El guardado; si no, el que contiene `preferido`; si no, el del sistema."""
    lista = mics()
    if not lista:
        return "@DEFAULT_SOURCE@", "Predeterminado"
    try:
        guardado = open(MIC_FILE).read().strip()
    except FileNotFoundError:
        guardado = ""
    candidatos = [guardado]
    if preferido:
        p = preferido.lower()
        candidatos += [n for n, d in lista if p in n.lower() or p in d.lower()]
    candidatos.append(_predeterminado())
    for c in candidatos:
        for n, d in lista:
            if n == c:
                return n, d
    return lista[0]


def rotar(preferido=""):
    lista = mics()
    if not lista:
        return mic_actual(preferido)
    actual = mic_actual(preferido)[0]
    idx = next((i for i, (n, _) in enumerate(lista) if n == actual), -1)
    n, d = lista[(idx + 1) % len(lista)]
    asegurar_dirs()
    with open(MIC_FILE, "w") as f:
        f.write(n)
    return n, d


if __name__ == "__main__":
    pref = os.environ.get("DICTADO_MIC_PREFERIDO", "")
    accion = sys.argv[1] if len(sys.argv) > 1 else "actual"
    if accion == "lista":
        actual = mic_actual(pref)[0]
        for n, d in mics():
            print(("* " if n == actual else "  ") + f"{d}  ({n})")
    else:
        print((rotar(pref) if accion == "rotar" else mic_actual(pref))[1])
