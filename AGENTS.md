# AGENTS.md

dictado: local voice dictation for Linux/X11. A keypress opens a **Session**; each
**Utterance** (speech between pauses) is transcribed by Whisper and typed into the
window that had focus. Read [docs/GLOSSARY.md](docs/GLOSSARY.md) before naming anything,
and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the flow and the socket protocol.

## Verify your change

```bash
make check    # ruff lint + format check + pytest. Must pass. No GPU or mic needed (~1 s).
make fmt      # auto-fix formatting and lint
make smoke    # manual end-to-end with real hardware (mic + X11); run it when touching
              # server.py, session.py, audio.py, typist.py or pill.py
```

Changed a setting in `config.py`? Run `make config-example` (a test fails otherwise).

## Where to change what

| To change…                                         | Edit                                   |
|----------------------------------------------------|----------------------------------------|
| when an Utterance starts/ends, noise sensitivity   | `segmenter.py` (+ `AudioConfig`)       |
| Whisper model, decoding, hallucination filter      | `transcriber.py` (+ `ModelConfig`)     |
| how/where text is typed (e.g. Wayland support)     | `typist.py`                            |
| Pill look, labels, animation                       | `pill.py`                              |
| mic listing, default choice, rotation              | `mics.py`                              |
| what a keypress does, CLI commands                 | `cli.py`                               |
| a new Command                                      | `protocol.Command` → `cli.py` → `server.py` (and `session.py` if it acts mid-Session) |
| a new Phase shown in the Pill                      | `protocol.Phase` → whoever sets it → `pill.LOOK` |
| a new setting                                      | `config.py` dataclass field with `help`, then `make config-example` |
| Session flow (order of steps, end reasons)         | `session.py`                           |
| Server lifecycle, loading, idle shutdown           | `server.py`                            |
| install, shortcuts                                 | `install.sh` / `uninstall.sh`          |

## Invariants (do not break)

1. **Never type into a different window.** `Typist.type()` checks focus right before
   typing; a focus change ends the Session.
2. **The Pill never takes focus** (GTK `POPUP`, `accept_focus=False`). If it did, it would
   end the Session it is showing.
3. **Keypress paths stay light.** `cli`, `mics`, `protocol`, `config` use only the standard
   library (`tests/test_fast_startup.py` enforces it). Heavy imports go in `server`,
   `session`, `transcriber`, `vad`, `segmenter`, `audio`.
4. **`protocol.py` is the only place** that knows paths, the Status line format and the
   socket messages. Never parse or build them elsewhere (bash included).
5. **`segmenter.py` stays pure**: no I/O, no clock, VAD injected. Test it with arrays.
6. **The Pill runs on the system Python** (`/usr/bin/python3`, which has PyGObject); the
   venv has no GTK. So `pill.py` may import only `protocol` from this package.

## Conventions

- Code, comments, docs and UI text in English. Glossary terms are capitalized in prose
  (Session, Utterance, Phase…) and used verbatim in identifiers.
- Modules are deep: a small public interface, details private (`_name`).
- Log with `logging.getLogger(__name__)`; the Server writes to `~/.local/state/dictado/dictado.log`
  (`dictado log` follows it).
- Prefer adding a test in `tests/` for any pure logic you touch.
