"""Configuración: valores por defecto, sobrescritos por ~/.config/dictado/config.toml."""
import copy, tomllib

from .paths import CONFIG_FILE

DEFAULTS = {
    "modelo": {
        "nombre": "large-v3-turbo",     # cualquier modelo de faster-whisper
        "dispositivo": "cuda",          # cuda | cpu
        "precision": "float16",
        "fallback_cpu": "small",        # si falla CUDA; "" para no usar fallback
        "beam_size": 5,
    },
    "audio": {
        "mic_preferido": "",            # texto a buscar en el nombre; "" = el del sistema
        "fin_pausa_ms": 700,            # silencio que cierra una frase
        "min_voz_ms": 250,
        "max_frase_s": 20,
        "umbral_voz": 0.6,              # Silero: probabilidad para empezar a contar voz
        "umbral_fin": 0.35,             # Silero: probabilidad para seguir contando voz
        "factor_ruido": 2.5,            # energía mínima = ruido calibrado x factor
    },
    "sesion": {
        "silencio_max_s": 120,          # deja de escuchar tras este silencio
        "inactivo_max_s": 900,          # el servidor sale (y libera la VRAM) tras esto sin uso
        "cortar_al_cambiar_foco": True,
    },
    "prompts": {                        # contexto para Whisper: términos que debe respetar
        "es": "Hacé un commit en la branch, abrí el PR y hacé el deploy.",
        "en": "Commit to the branch, open the PR and deploy.",
    },
    "corrector": {
        "activo": False,
        "url": "http://127.0.0.1:11434",
        "modelo": "qwen2.5:7b",         # 3b: más liviano pero comete más errores
        "timeout_ms": 800,
        "similitud_min": 0.75,          # por debajo, se descarta la corrección
    },
}


def _fusionar(base, extra):
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _fusionar(base[k], v)
        else:
            base[k] = v
    return base


def cargar(ruta=CONFIG_FILE):
    cfg = copy.deepcopy(DEFAULTS)
    try:
        with open(ruta, "rb") as f:
            _fusionar(cfg, tomllib.load(f))
    except FileNotFoundError:
        pass
    return cfg
