# Glossary

One name per concept. Use these exact words in code, comments, logs, docs and commits.
(The user-facing README may say "sentence" for Utterance; nothing else should.)
If you need a concept that is not here, add it here first.

| Term | Code | Meaning |
|---|---|---|
| **Server** | `server.Server` | Long-lived process that keeps Whisper loaded, listens on the socket and runs Sessions. Exits after `idle_shutdown_s` unused. |
| **CLI** | `cli.py`, `bin/dictado` | What each keypress runs. Short-lived; decides what the keypress means and sends a Command. |
| **Pill** | `pill.py` | The floating on-screen indicator. Shows the Status; hides when there is none. |
| **Session** | `session.run_session` | One listening period: from the language key until stop, focus change, long silence or mic failure. |
| **Utterance** | `segmenter.Utterance` | Audio of speech between two pauses. The unit that is transcribed and typed. |
| **Segmenter** | `segmenter.Segmenter` | Turns audio chunks into Utterances (VAD + calibrated noise floor). |
| **VAD** | `vad.SileroVad` | Voice activity detection: speech probability per chunk (Silero). |
| **Chunk** | `audio.CHUNK_SAMPLES` | 512 samples (32 ms) of 16 kHz mono float32 audio: the unit everything streams in. |
| **Noise floor** | `Segmenter.energy_threshold` | Minimum energy to count as speech: room noise measured at Session start × `noise_factor`. |
| **Preroll** | `segmenter.PREROLL_MS` | Audio kept from just before speech starts, so the first syllable is not lost. |
| **Transcriber** | `transcriber.Transcriber` | Whisper wrapper: loads the model, turns an Utterance into text, drops hallucinations. |
| **Hallucination** | `transcriber.HALLUCINATIONS` | Text Whisper invents from noise ("Thanks for watching!"). Never typed. |
| **Typist** | `typist.Typist` | Types text into the target window with xdotool. |
| **Target window** | `Typist.target` | The window focused when the Session started. Text only ever goes there. |
| **Mic** | `mics.Mic` | An audio input source (PulseAudio/PipeWire): `source` name + short `label`. |
| **Command** | `protocol.Command` | A message CLI → Server: `start <lang>`, `stop`, `mic`, `quit`, `status`. |
| **Request / Reply** | `protocol.Request`, `protocol.Reply` | One Command on the wire, and the Server's answer (always includes the current Phase). |
| **Status** | `protocol.Status` | What the Pill shows: Phase + lang + Mic label. Lives in the status file; no file = idle. |
| **Phase** | `protocol.Phase` | `loading`, `listening`, `speaking`, `transcribing`, `mic_switched`. "idle" is the absence of a Status. |
| **In session** | `Reply.in_session` | Phase is loading/listening/speaking/transcribing. A language key then means *stop*. |
| **End reason** | `session.EndReason` | Why a Session ended: `stopped`, `quit`, `mic_changed`, `focus_lost`, `silence`, `mic_failed`. |
| **Lang** | `lang: str` | Whisper language code (`es`, `en`, …). Each language key starts a Session in one Lang. |
| **Prompt** | `Config.prompts[lang]` | Per-Lang context passed to Whisper so it keeps jargon ("commit", "deploy"). |

## Words we avoid

| Avoid | Use |
|---|---|
| phrase, sentence, segment (for our unit) | Utterance (Whisper's internal "segments" are not ours) |
| indicator, overlay, popup | Pill |
| state (for what the Pill shows) | Status / Phase |
| order, request (for the CLI→Server message type) | Command (Request is the wire envelope) |
| daemon | Server |
| language, idioma | Lang |
