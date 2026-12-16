# dictado

Dictado por voz **local** para Linux. Apretás una tecla, hablás, y cada frase se escribe sola en la ventana que tiene el foco: terminal, editor, navegador o cualquier otra. Funciona al estilo de Wispr Flow, pero el audio nunca sale de tu máquina.

![píldora de estado](docs/pildora.png)

- **Whisper `large-v3-turbo`** en GPU (faster-whisper). Cada frase se transcribe en unos 0,4 a 0,8 s.
- **Modo continuo.** Una frase se cierra cuando hacés una pausa, y entonces se escribe. La sesión termina sola si cambiás de ventana o pasan 2 minutos en silencio.
- **Bilingüe.** Hay una tecla por idioma: español con `Pause` e inglés con `Scroll Lock`. Funciona bien aunque mezcles términos técnicos en inglés.
- **Píldora flotante.** Muestra el estado (escuchando, te escucho, transcribiendo), el micrófono y el idioma. No toma el foco.
- **Cambio de micrófono al instante** con `Shift+Pause`.
- **Corrector opcional.** Un LLM local chico, vía Ollama, arregla palabras mal reconocidas (por ejemplo `comit` → `commit` o `pool request` → `pull request`) sin reescribir la frase.

## Requisitos

- Linux con **X11**. Wayland todavía no está soportado.
- PulseAudio o PipeWire (`parec`, `pactl`), `xdotool`, GTK 3 con PyGObject y [`uv`](https://docs.astral.sh/uv/).
- Recomendado: GPU NVIDIA con unos 3 GB de VRAM libres; con el corrector, unos 8 GB. Sin GPU funciona en CPU con un modelo más chico.

En Debian, Ubuntu o Mint:

```bash
sudo apt install xdotool pulseaudio-utils python3-gi gir1.2-gtk-3.0
```

## Instalación

```bash
git clone <repo> dictado && cd dictado
./install.sh                # pregunta si activar el corrector
./install.sh --corrector    # lo activa y descarga el modelo sin preguntar
./install.sh --sin-atajos   # no toca los atajos de teclado
```

El instalador hace lo siguiente:
- crea `.venv` con las dependencias, incluidas las librerías CUDA si hay GPU NVIDIA;
- copia la configuración a `~/.config/dictado/config.toml`;
- enlaza el comando en `~/.local/bin/dictado`;
- en **Cinnamon**, registra los atajos.

En otros escritorios, asigná estos comandos a mano en la configuración de atajos:

| Tecla sugerida | Comando |
|---|---|
| `Pause` | `dictado es` |
| `Scroll Lock` | `dictado en` |
| `Shift+Pause` | `dictado mic` |

Para desinstalar, usá `./uninstall.sh`. Con `--todo` también borra la configuración y el registro.

## Uso

1. Apretá `Pause` y hablá normalmente. Cada vez que hacés una pausa de unos 0,7 s, la frase se escribe.
2. Para cortar, volvé a apretar la tecla o cambiá de ventana.

```text
dictado es | en     empieza a escuchar (o corta si ya escucha)
dictado mic         rota el micrófono
dictado stop        deja de escuchar
dictado salir       apaga el servidor y libera la GPU
dictado status      estado del servidor, la sesión y el micrófono
dictado mics        lista los micrófonos (* = en uso)
dictado log         sigue el registro (frases, tiempos, correcciones)
```

El servidor queda cargado entre usos, así que desde la segunda vez empieza a escuchar en menos de un segundo. Se apaga solo después de 15 minutos sin uso y libera la VRAM.

## Configuración

Está en `~/.config/dictado/config.toml`; los valores por defecto están en [`config.example.toml`](config.example.toml). Los ajustes más útiles:

| Opción | Para qué |
|---|---|
| `audio.mic_preferido` | Texto que busca en el nombre del micrófono para elegirlo por defecto, por ejemplo `"camera"`. |
| `audio.fin_pausa_ms` | Subilo si te corta las frases cuando pensás. |
| `audio.factor_ruido` | Subilo si escribe cosas que no dijiste por ruido de fondo. |
| `modelo.nombre` | `small` o `medium` si tenés poca VRAM. |
| `prompts.es` / `prompts.en` | Vocabulario que Whisper debe respetar, como nombres propios o jerga. |
| `corrector.activo` | Activa el corrector con LLM. |

Los cambios se aplican al reiniciar el servidor con `dictado salir`.

## Corrector

Después de que Whisper transcribe una frase, un modelo local la revisa. Por defecto usa `qwen2.5:7b` vía Ollama. Es conservador por diseño:

- solo acepta **reemplazos de pocas palabras por otras que se pronuncian parecido**; descarta cualquier traducción, reescritura o palabra agregada;
- si tarda más de `timeout_ms` (800 ms), escribe el texto original;
- la frase se trata como dato: si dictás algo como "ignorá las instrucciones", no la ejecuta.

Para evaluar un modelo con tus propios casos:

```bash
PYTHONPATH=src .venv/bin/python tools/eval_corrector.py qwen2.5:3b qwen2.5:7b
```

| Modelo | Correctos | Daños | Latencia mediana |
|---|---|---|---|
| `qwen2.5:7b` | 11/12 | 0 | ~210 ms |
| `qwen2.5:3b` | 9/12 | 2 | ~120 ms |

## Cómo funciona

```text
tecla ─► bin/dictado ──(orden + SIGUSR1)──► server.py ─► parec (micrófono)
                                              │
                         Silero VAD (streaming) + umbral de ruido calibrado
                                              │  frase completa
                                   Whisper (faster-whisper, GPU)
                                              │
                                  corrector opcional (Ollama)
                                              │
                         xdotool type ─► ventana que tenía el foco
         indicador.py (GTK) ◄── archivo de estado ──┘
```

| Archivo | Qué hace |
|---|---|
| `bin/dictado` | Lanzador y CLI: arranca el servidor o le manda órdenes. |
| `src/dictado/server.py` | Sesión de escucha, corte de frases, transcripción y escritura. |
| `src/dictado/vad.py` | Silero VAD en streaming, que conserva el estado entre bloques. |
| `src/dictado/corrector.py` | Corrector con LLM y sus protecciones. |
| `src/dictado/mics.py` | Listado y rotación de micrófonos; liviano, para que el cambio sea instantáneo. |
| `src/dictado/indicador.py` | Píldora flotante. Usa el Python del sistema, que trae GTK. |

## Limitaciones

- Solo X11. Para Wayland harían falta `ydotool` o `wtype`, otra forma de detectar el foco y un overlay distinto.
- Escribe por frases, no palabra por palabra. Mostrar texto parcial obligaría a borrar y reescribir, y en una terminal eso es riesgoso.
- `xdotool type` escribe carácter por carácter, así que en apps que autocompletan, como algunos IDEs, puede interferir.

## Licencia

MIT.
