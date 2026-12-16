# Architecture

Terms in capitals are defined in [GLOSSARY.md](GLOSSARY.md).

## Processes

```text
 keypress ─► CLI (bin/dictado → cli.py)          short-lived, stdlib only (~50–90 ms)
               │  Request over Unix socket            │ spawns if needed
               ▼                                       ▼
            Server (server.py)  ── writes Status ──►  Pill (pill.py, system Python + GTK)
               │ runs
               ▼
            Session (session.py)
               Recorder ─► Segmenter ─► Transcriber ─► Typist ─► target window
               (parec)     (VAD+noise)   (Whisper)      (xdotool)
```

- **CLI**: one process per keypress. Asks the Server for its Phase, then decides: start a
  Session, stop it, or rotate the Mic. Starts the Server and the Pill when they are not running.
- **Server**: holds Whisper (≈3 GB VRAM) between Sessions so the next keypress is instant.
  Shuts down after `idle_shutdown_s`.
- **Pill**: polls the status file every 33 ms; exits when it disappears.

## Files (all paths come from `protocol.py`)

| Path | Written by | Read by |
|---|---|---|
| `$XDG_RUNTIME_DIR/dictado/server.sock` | Server (binds) | CLI |
| `$XDG_RUNTIME_DIR/dictado/status` | Server; CLI for the idle Mic notice | Pill |
| `$XDG_RUNTIME_DIR/dictado/pill.lock` | Pill (flock: one Pill at a time) | Pill |
| `~/.local/state/dictado/mic` | CLI (`rotate_mic`) | CLI, Server |
| `~/.local/state/dictado/dictado.log` | Server, Pill/Server stderr | you (`dictado log`) |
| `~/.config/dictado/config.toml` | you | CLI, Server |

## Socket protocol

One connection per Request. The client sends one line, the Server answers one JSON line.

```text
→ start es\n | stop\n | mic\n | quit\n | status\n
← {"ok": true, "phase": "listening", "lang": "es", "mic": "REDRAGON Live Camera", "error": ""}\n
```

- The reply always carries the Phase **before** the Command is handled; `phase` is
  `"idle"` when there is no Status.
- A listener thread answers immediately and puts every Command except `status` into a
  queue. The main thread consumes it, so Commands are handled in order, one at a time.
- No Server = connection refused/missing socket → `protocol.send()` returns `None`.

## What a keypress does (`cli.toggle`)

| Server | Phase | Language key does |
|---|---|---|
| not running | — | start the Server with that Lang (it opens a Session after loading) + Pill |
| running | idle / `mic_switched` notice | `start <lang>` + Pill |
| running | in session (incl. `loading`) | `stop` |

`Shift+Pause` (`cli.switch_mic`) rotates the Mic first (instant, no Server needed), then:
in session → `mic` Command (the Session ends with `mic_changed` and the Server reopens it
with the new Mic); otherwise → a 2 s `mic_switched` Status, renewed on each press via a nonce.

## Session loop (`session.run_session`)

1. Open the Recorder, read ~0.5 s of room noise, calibrate the Segmenter's noise floor.
2. Per Chunk: handle a pending Command (`stop`/`quit`/`mic` → type what was already said
   and end), end on focus loss, feed the Segmenter.
3. Segmenter events: `SpeechStarted` → Phase `speaking`; `Utterance` → `transcribing`,
   Transcriber, Typist, back to `listening`; `UtteranceDropped` (too short) → `listening`.
4. End after `max_silence_s` without speech, or if the device stops delivering audio.

## Commands during loading

Keypresses while the model loads are queued. After loading the Server drains the queue:
`quit` exits, `stop` cancels the first Session, `mic` is ignored (the Session opens with the
already-rotated Mic).
