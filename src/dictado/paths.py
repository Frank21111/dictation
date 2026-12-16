"""Rutas compartidas. Sin dependencias: lo usan el servidor, los micrófonos y el indicador."""
import os

_runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/dictado-{os.getuid()}"
_state = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
_config = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")

RUN_DIR = os.path.join(_runtime, "dictado")       # efímero: estado, pid, órdenes
STATE_DIR = os.path.join(_state, "dictado")       # persistente: micrófono elegido, log
CONFIG_FILE = os.path.join(_config, "dictado", "config.toml")

STATE = os.path.join(RUN_DIR, "state")            # "estado|idioma|micrófono" para la píldora
PID = os.path.join(RUN_DIR, "server.pid")
CMD = os.path.join(RUN_DIR, "cmd")                # orden pendiente para el servidor
MIC_FILE = os.path.join(STATE_DIR, "mic")
LOG = os.path.join(STATE_DIR, "dictado.log")


def asegurar_dirs():
    os.makedirs(RUN_DIR, mode=0o700, exist_ok=True)
    os.makedirs(STATE_DIR, exist_ok=True)


def escribir_estado(st=None, lang="", mic=""):
    """Escribe (o con st=None borra) el estado que dibuja la píldora."""
    if st is None:
        try:
            os.remove(STATE)
        except FileNotFoundError:
            pass
        return
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        f.write(f"{st}|{lang}|{mic}")
    os.replace(tmp, STATE)  # atómico: la píldora nunca lee un archivo a medio escribir
