# dictado

**Local** voice dictation for Linux. Press a key, speak, and each sentence types itself into the focused window: terminal, editor, browser, anything. In the spirit of Wispr Flow, but your audio never leaves your machine.

| Phase | Pill |
|---|---|
| Listening for speech | ![Listening](docs/pill-listening.png) |
| You are speaking | ![Hearing you](docs/pill-speaking.png) |
| Whisper is transcribing | ![Transcribing](docs/pill-transcribing.png) |
| Microphone switched (`Shift+Pause`) | ![Microphone](docs/pill-mic_switched.png) |

- **Whisper `large-v3-turbo`** on the GPU (faster-whisper): about 0.4–0.8 s per sentence.
- **Continuous mode**: each pause closes a sentence, which is then typed. The session ends when you switch windows or after 2 minutes of silence.
- **One key per language**: Spanish with `Pause`, English with `Scroll Lock`. Mixing in technical English terms works fine.
- **Floating Pill**: shows listening / hearing you / transcribing, plus the microphone and the language. It never takes focus.
- **Instant microphone switching** with `Shift+Pause`.

## How it works

1. A shortcut runs `dictado es` (or `en`). If no server is running, it starts one, which loads Whisper onto the GPU.
2. The server opens the microphone and measures the room noise for half a second.
3. A voice activity detector (Silero) and the measured noise floor split what you say into sentences: each pause of about 0.7 s closes one.
4. Whisper transcribes each sentence, and `xdotool` types it into the window that had focus when you pressed the key.
5. The session ends when you press the key again, switch windows, or stay silent for 2 minutes. The server keeps the model loaded for 15 minutes, so the next keypress is instant.

Everything runs locally. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the details.

## Requirements

- Linux on **X11**. Wayland is not supported yet.
- PulseAudio or PipeWire (`parec`, `pactl`), `xdotool`, GTK 3 with PyGObject, and [`uv`](https://docs.astral.sh/uv/).
- Recommended: an NVIDIA GPU with about 3 GB of free VRAM. Without one it runs on the CPU with a smaller model.

## Install

```bash
# 1. System packages (Debian/Ubuntu/Mint) and uv
sudo apt install xdotool pulseaudio-utils python3-gi gir1.2-gtk-3.0
curl -LsSf https://astral.sh/uv/install.sh | sh

# 2. Get the code and install
git clone https://github.com/Frank21111/dictation.git
cd dictation
./install.sh                 # or: ./install.sh --no-shortcuts

# 3. Try it: start listening in English, speak, then stop
dictado en
dictado status
dictado stop
```

The first run downloads the Whisper model (about 1.6 GB). Make sure `~/.local/bin` is on your `PATH`.

The installer:
- creates `.venv`, including the CUDA libraries if it finds an NVIDIA GPU;
- copies the config to `~/.config/dictado/config.toml`;
- links `~/.local/bin/dictado`;
- registers the shortcuts on **Cinnamon**.

On other desktops, bind these commands yourself:

| Suggested key | Command |
|---|---|
| `Pause` | `dictado es` |
| `Scroll Lock` | `dictado en` |
| `Shift+Pause` | `dictado mic` |

To uninstall, run `./uninstall.sh`. Add `--all` to also remove the config and the log.

## Usage

Press `Pause` and speak normally. Each sentence is typed after a pause of about 0.7 s. To stop, press the key again or switch windows.

```text
dictado <lang>       start listening (es, en, ...); stop if already listening
dictado mic          rotate the microphone
dictado stop         stop listening
dictado quit         shut the server down and free the GPU
dictado status       server, phase and microphone
dictado mics         list microphones (* = in use)
dictado log          follow the log (sentences, timings)
```

The server stays loaded between uses, so from the second time on it starts listening in under a second. After 15 minutes unused it shuts down and frees the VRAM.

## Configuration

The config lives in `~/.config/dictado/config.toml`. [`config.example.toml`](config.example.toml) documents every key and its default. A misspelled key is an error that suggests the right one; it is never silently ignored. Run `dictado quit` to apply changes.

Most useful settings:

| Key | What it's for |
|---|---|
| `audio.preferred_mic` | Default mic, matched by name (e.g. `"camera"`). |
| `audio.end_pause_ms` | Raise it if you get cut off while thinking. |
| `audio.noise_factor` | Raise it if background noise gets typed. |
| `model.name` | Use `small` or `medium` with little VRAM. |
| `prompts.<lang>` | Vocabulary Whisper should keep: names, jargon. |

## Development

```bash
make dev      # install + pytest/ruff
make check    # lint + tests: no GPU or mic needed, about 1 s
make smoke    # end-to-end with real hardware
```

Start with [AGENTS.md](AGENTS.md), which covers the module map, where to change what, and the invariants. Then read [docs/GLOSSARY.md](docs/GLOSSARY.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Limitations

- **X11 only.** Wayland support would need a new `typist.py` (`ydotool` or `wtype`), a different way to detect focus, and a different overlay.
- **Types sentence by sentence, not word by word.** Live partial text would mean deleting and retyping, which is risky in a terminal.
- **`xdotool type` sends characters one at a time**, so apps with aggressive autocomplete can interfere.

## License

MIT.
