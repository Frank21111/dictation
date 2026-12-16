"""Servidor de dictado continuo.

Mantiene Whisper cargado y escucha solo cuando se lo piden. Las órdenes llegan escritas en
paths.CMD seguidas de SIGUSR1 (ver bin/dictado):  start <idioma> | stop | mic | salir.

Durante una sesión: corta frases por pausas (Silero VAD con estado + umbral de energía
calibrado al ruido del ambiente), transcribe cada frase, la pasa opcionalmente por el
corrector y la escribe con xdotool en la ventana que tenía el foco al empezar. La sesión
termina si cambia el foco, tras un silencio largo o con otra pulsación.
"""
import os, signal, subprocess, sys, time

import numpy as np
from faster_whisper import WhisperModel

from . import config, paths
from .corrector import Corrector
from .mics import mic_actual
from .vad import CHUNK, SileroStream

RATE = 16000
CHUNK_MS = CHUNK * 1000 // RATE
PREROLL_MS = 300
ALUCINACIONES = {  # frases que Whisper inventa sobre ruido o silencio
    "gracias.", "¡gracias!", "gracias por ver el video.", "¡suscríbete!",
    "subtítulos realizados por la comunidad de amara.org",
    "thank you.", "thanks for watching!", "you", ".",
}


def log(msg):
    with open(paths.LOG, "a") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")


def ventana_activa():
    r = subprocess.run(["xdotool", "getactivewindow"], capture_output=True, text=True)
    return r.stdout.strip()


class Servidor:
    def __init__(self, cfg):
        self.cfg = cfg
        self.orden = None
        self.mic_label = mic_actual(cfg["audio"]["mic_preferido"])[1]
        self.model = None
        self.vad = None
        self.corrector = Corrector(cfg["corrector"], log) if cfg["corrector"]["activo"] else None

    # ── órdenes ────────────────────────────────────────────────────────────────
    def _senal(self, num, _):
        if num in (signal.SIGTERM, signal.SIGINT):
            self.orden = "salir"
            return
        try:
            with open(paths.CMD) as f:
                self.orden = f.read().strip() or None
            os.remove(paths.CMD)
        except FileNotFoundError:
            pass

    def estado(self, st=None, lang=""):
        paths.escribir_estado(st, lang, self.mic_label)

    # ── modelo ─────────────────────────────────────────────────────────────────
    def cargar(self, lang):
        m = self.cfg["modelo"]
        self.estado("cargando", lang)
        t = time.time()
        try:
            self.model = WhisperModel(m["nombre"], device=m["dispositivo"], compute_type=m["precision"])
        except Exception as e:
            if not m["fallback_cpu"]:
                raise
            log(f"no se pudo cargar {m['nombre']} en {m['dispositivo']} ({e}); uso {m['fallback_cpu']} en CPU")
            self.model = WhisperModel(m["fallback_cpu"], device="cpu", compute_type="int8")
        self.vad = SileroStream()
        log(f"modelo cargado en {time.time() - t:.1f}s")
        if self.corrector:
            self.corrector.precalentar()

    def transcribir(self, audio, lang):
        t = time.time()
        segs, _ = self.model.transcribe(
            audio, language=lang, beam_size=self.cfg["modelo"]["beam_size"], vad_filter=False,
            initial_prompt=self.cfg["prompts"].get(lang), condition_on_previous_text=False,
            no_speech_threshold=0.6, log_prob_threshold=-1.0)
        segs = [s for s in segs if s.no_speech_prob < 0.6 and s.avg_logprob > -1.0]
        texto = " ".join(s.text.strip() for s in segs).strip()
        log(f"{len(audio) / RATE:.1f}s audio -> {time.time() - t:.2f}s: {texto!r}")
        if texto.lower() in ALUCINACIONES:
            return ""
        if self.corrector and texto:
            texto = self.corrector.corregir(texto, lang)
        return texto

    # ── sesión ─────────────────────────────────────────────────────────────────
    def sesion(self, lang):
        a, s = self.cfg["audio"], self.cfg["sesion"]
        objetivo = ventana_activa()
        mic, self.mic_label = mic_actual(a["mic_preferido"])
        rec = subprocess.Popen(["parec", "--device", mic, "--rate", str(RATE), "--channels", "1",
                                "--format", "s16le", "--latency-msec", "30"], stdout=subprocess.PIPE)

        def leer():
            return np.frombuffer(rec.stdout.read(CHUNK * 2), np.int16).astype(np.float32) / 32768.0

        # calibración: 0,5 s de ambiente para el umbral de energía (y para asentar el VAD)
        self.vad.reset()
        calib = np.concatenate([leer() for _ in range(16)])
        for i in range(0, len(calib) - CHUNK + 1, CHUNK):
            self.vad(calib[i:i + CHUNK])
        ruido = float(np.sqrt((calib ** 2).mean())) if len(calib) else 0.0
        umbral = max(ruido * a["factor_ruido"], 0.004)
        log(f"sesión {lang} [{self.mic_label}]: ruido rms={ruido:.4f}, umbral={umbral:.4f}")
        self.estado("escuchando", lang)

        preroll, frase = [], []
        voz_ms = sil_ms = 0
        hablando, primera = False, True
        ultima_voz, ultimo_foco = time.monotonic(), 0.0

        def cerrar():
            """Transcribe y escribe la frase acumulada. False = hay que terminar la sesión."""
            nonlocal frase, voz_ms, sil_ms, hablando, primera
            audio = np.concatenate(frase) if frase else None
            voz = voz_ms
            frase, voz_ms, sil_ms, hablando = [], 0, 0, False
            if audio is None or voz < a["min_voz_ms"]:
                self.estado("escuchando", lang)
                return True
            self.estado("transcribiendo", lang)
            texto = self.transcribir(audio, lang)
            if texto:
                if s["cortar_al_cambiar_foco"] and ventana_activa() != objetivo:
                    log("el foco cambió antes de escribir; se descarta la frase")
                    return False
                subprocess.run(["xdotool", "type", "--clearmodifiers", "--delay", "1", "--",
                                ("" if primera else " ") + texto])
                primera = False
            self.estado("escuchando", lang)
            return True

        try:
            while self.orden is None:
                x = leer()
                if len(x) < CHUNK:
                    log(f"el micrófono dejó de entregar audio (parec rc={rec.poll()}); fin de sesión")
                    break
                ahora = time.monotonic()
                if s["cortar_al_cambiar_foco"] and ahora - ultimo_foco > 0.25:
                    ultimo_foco = ahora
                    if ventana_activa() != objetivo:
                        log("el foco cambió; fin de sesión")
                        break
                p = self.vad(x)
                fuerte = float(np.sqrt((x ** 2).mean())) > umbral
                if fuerte and p > (a["umbral_fin"] if hablando else a["umbral_voz"]):
                    if not hablando:
                        hablando, frase = True, list(preroll)
                        self.estado("hablando", lang)
                    frase.append(x)
                    voz_ms += CHUNK_MS
                    sil_ms = 0
                    ultima_voz = ahora
                elif hablando:
                    frase.append(x)
                    sil_ms += CHUNK_MS
                    if sil_ms >= a["fin_pausa_ms"] and not cerrar():
                        break
                else:
                    preroll = (preroll + [x])[-(PREROLL_MS // CHUNK_MS):]
                    if ahora - ultima_voz > s["silencio_max_s"]:
                        log("silencio prolongado; fin de sesión")
                        break
                if hablando and len(frase) * CHUNK >= a["max_frase_s"] * RATE and not cerrar():
                    break
            if self.orden in ("stop", "mic") and hablando:
                cerrar()  # lo último dicho antes de la orden
        finally:
            rec.terminate()
            rec.wait()
        if self.orden == "mic":  # bin/dictado ya rotó: seguir con el micrófono nuevo
            self.mic_label = mic_actual(a["mic_preferido"])[1]
            self.estado("microfono", lang)
            self.orden = f"start {lang}"
        else:
            if self.orden == "stop":
                self.orden = None
            self.estado()

    # ── bucle principal ────────────────────────────────────────────────────────
    def run(self, lang):
        for sig in (signal.SIGUSR1, signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, self._senal)
        self.cargar(lang)
        if self.orden in (None, "mic"):  # un cambio de micrófono durante la carga no cancela
            self.orden = f"start {lang}"
        inactivo_desde = time.monotonic()
        while True:
            orden, self.orden = self.orden, None
            if orden and orden.startswith("start "):
                self.sesion(orden.split(" ", 1)[1])
                inactivo_desde = time.monotonic()
            elif orden == "salir":
                break
            elif orden == "mic":
                pass  # sin sesión: bin/dictado ya rotó y mostró el aviso
            elif orden == "stop":
                self.estado()  # p. ej. cortado mientras cargaba: no dejar el estado colgado
            elif time.monotonic() - inactivo_desde > self.cfg["sesion"]["inactivo_max_s"]:
                log("inactivo; el servidor sale y libera la memoria")
                break
            else:
                time.sleep(0.1)
        self.estado()
        log("servidor terminado")


def main():
    paths.asegurar_dirs()
    lang = sys.argv[1] if len(sys.argv) > 1 else "es"
    try:
        Servidor(config.cargar()).run(lang)
    finally:
        paths.escribir_estado(None)
        try:
            os.remove(paths.PID)
        except FileNotFoundError:
            pass


if __name__ == "__main__":
    main()
