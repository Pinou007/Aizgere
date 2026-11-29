# VoiceAgent — Architecture Documentation

## Overview

VoiceAgent is a cross-platform (Windows/Linux/macOS) AI voice assistant that:
1. Runs persistently in the system tray
2. Activates via a configurable global hotkey
3. Records speech locally using **faster-whisper** (Whisper model)
4. Sends the transcript to a CLI AI backend (Antigravity, Claude, Codex, or Ollama)
5. Reads the response aloud using **edge-tts** or **pyttsx3**
6. Logs all interactions to Markdown session files

---

## Directory Layout

```
VoiceAgent/
├── .agent/                        # Operational reports & AI memory
├── .sauvegard/                    # Backups (pre/post significant changes)
├── .documentation/                # Architecture docs, specs, manuals
│   └── ARCHITECTURE.md            # This file
├── .source/                       # Production source code
│   ├── main.py                    # Entry point
│   ├── requirements.txt           # Python dependencies
│   ├── build.spec                 # PyInstaller packaging config
│   ├── setup.bat / setup.sh       # Quick setup scripts
│   ├── install_startup_*.sh/.ps1  # Startup registration scripts
│   ├── app/
│   │   ├── __init__.py
│   │   ├── core/
│   │   │   ├── config.py          # TOML config manager (singleton)
│   │   │   ├── accounts.py        # Multi-account profile manager
│   │   │   ├── logger.py          # Markdown conversation logger
│   │   │   ├── hotkey.py          # Global hotkey (pynput)
│   │   │   ├── stt.py             # Speech-to-text (faster-whisper)
│   │   │   ├── tts.py             # Text-to-speech (edge-tts/pyttsx3)
│   │   │   └── cli_runner.py      # Async subprocess runner + backend factory
│   │   ├── backends/
│   │   │   ├── base.py            # Abstract backend interface
│   │   │   ├── antigravity.py     # Google Antigravity CLI backend
│   │   │   ├── claude.py          # Anthropic Claude CLI backend
│   │   │   ├── codex.py           # OpenAI Codex CLI backend
│   │   │   └── ollama.py          # Ollama local REST backend
│   │   └── ui/
│   │       ├── styles.qss         # Acrylic dark QSS stylesheet
│   │       ├── tray.py            # System tray icon & menu
│   │       ├── popup.py           # Main voice popup window
│   │       └── settings.py        # Settings dialog
│   ├── assets/                    # Icons, sounds
│   └── tests/                     # Pytest test suite
├── .extra/                        # Portable toolchains (optional)
└── logs/sessions/                 # Conversation session logs (Markdown)
```

---

## System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Qt Main Thread (UI)                      │
│  ┌────────────┐  ┌────────────────┐  ┌──────────────────┐  │
│  │ SystemTray │  │  VoicePopup    │  │  SettingsWindow  │  │
│  │  (tray.py) │  │  (popup.py)    │  │  (settings.py)   │  │
│  └────────────┘  └───────┬────────┘  └──────────────────┘  │
│                          │ pyqtSignal                       │
└──────────────────────────┼──────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│              Background Thread (asyncio loop)               │
│  ┌─────────────────────────────────────────────────────┐    │
│  │                   AIWorker                          │    │
│  │  record_and_transcribe() ──► transcribe()           │    │
│  │                               (faster-whisper)      │    │
│  │  run_query() ──────────────► backend.query()        │    │
│  │                               (stream subprocess)   │    │
│  │  _speak() ─────────────────► tts_player.speak()    │    │
│  │                               (edge-tts / pyttsx3)  │    │
│  └─────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│              pynput Listener Thread (daemon)                │
│  ─── Hotkey detected ──► QTimer.singleShot ──► trigger()   │
└─────────────────────────────────────────────────────────────┘
```

---

## Data Flow: Voice Input → AI Response

```
1. User presses hotkey (Ctrl+Alt+H)
   └─► HotkeyManager fires callback
       └─► popup.trigger_voice() [Qt main thread]
           └─► AIWorker.start_recording()

2. AudioRecorder captures microphone
   └─► sounddevice InputStream (16kHz, mono, float32)
       └─► WebRTC VAD detects silence
           └─► Recording stops automatically

3. STT: transcribe(audio_array)
   └─► faster-whisper model inference
       └─► Returns cleaned transcript text

4. transcript_ready signal ──► popup UI shows transcript
   └─► AIWorker.submit_text(transcript)

5. Backend query:
   └─► get_backend("antigravity") → AntigravityBackend
       └─► stream_process(["agy", "--prompt", text, "--stream"])
           └─► tokens streamed back via AsyncIterator
               └─► token_received signal ──► popup updates bubble

6. TTS: tts_player.speak(full_response)
   └─► edge-tts.Communicate.stream() → audio bytes
       └─► sounddevice playback (100ms interruptible chunks)

7. ConversationLogger.log("USER"|"ASSISTANT", text)
   └─► Appended to logs/sessions/YYYY-MM-DD_HH-MM-SS_session.md
```

---

## Multi-Account Architecture

Each account profile is stored as a JSON entry in `~/.config/VoiceAgent/profiles_index.json`.

API keys/tokens are stored in the **OS keychain** (never in config files):
- Windows: Windows Credential Manager
- macOS: Keychain
- Linux: Secret Service / GNOME Keyring

Each profile gets an isolated config directory:
```
~/.config/VoiceAgent/profiles/<backend>/<profile_uuid>/
```

The CLI is invoked with this directory set via backend-specific env vars:
| Backend | Config Dir Env Var | Token Env Var |
|---|---|---|
| Antigravity | `AGY_CONFIG_DIR` | `GOOGLE_API_KEY` |
| Claude | `CLAUDE_CONFIG_DIR` | `ANTHROPIC_API_KEY` |
| Codex | `OPENAI_CONFIG_DIR` | `OPENAI_API_KEY` |
| Ollama | — (local) | — |

**Auto-switch on credit exhaustion**: When enabled, `AccountManager.next_active()` returns the next profile in priority order, and the app automatically retries the query with the new account.

---

## Configuration File

Path: `%APPDATA%/VoiceAgent/Pinou007/VoiceAgent/config.toml` (Windows)

Key sections:
```toml
[general]
launch_at_startup = false

[hotkey]
combo = "ctrl+alt+h"

[stt]
model = "medium"
language = "fr"
vad_enabled = true
silence_timeout_ms = 1500

[tts]
engine = "edge"
voice = "fr-FR-DeniseNeural"
rate = "+20%"

[backend]
active = "antigravity"
active_account = "<uuid>"
auto_switch_on_credit_exhaustion = false
streaming = true

[prompt]
pre_prompt = "..."

[logging]
enabled = true
log_dir = "..."
```

---

## Security Posture

| Control | Implementation |
|---|---|
| Secret storage | OS keychain via `keyring` — never plaintext |
| Config files | No secrets in TOML — only profile UUIDs |
| Subprocess injection | `shell=False` + list args in `stream_process()` |
| Input validation | Transcript text sanitized before subprocess args |
| TLS | edge-tts uses HTTPS; CLI tools manage their own TLS |
| Data minimization | No data sent anywhere except the chosen CLI backend |
| Offline operation | STT fully local; Ollama backend fully local |
| Logging | Only conversation text logged; no credentials or tokens |

---

## Packaging

```bash
# Build single-directory bundle
cd .source
pyinstaller build.spec

# Output: .source/dist/VoiceAgent/VoiceAgent.exe (Windows)
```

For distribution, zip the `dist/VoiceAgent/` directory.

---

## Development Setup

```bash
# Windows
.source\setup.bat

# Linux/macOS
bash .source/setup.sh

# Run in debug mode (shows console)
set VOICEAGENT_DEBUG=1  # Windows
export VOICEAGENT_DEBUG=1  # Linux/macOS
python main.py

# Run tests
cd .source
pytest tests/ -v
```

---

*ExtraPrompte v 1.0.0 — AI Model: Claude Sonnet 4.6 (Thinking) — Developed by: Pinou007*
