# VoiceAgent — Final Delivery Report

**Date:** 2026-11-29  
**Status:** ✅ COMPLETE — All 32 files written, 22/22 Python files pass syntax check

---

## Project Overview

**VoiceAgent** is a cross-platform (Windows / Linux / macOS) always-on AI voice assistant that:
- Lives in the **system tray** and starts with the OS
- Opens a **floating Acrylic-style popup** via a configurable global hotkey (default `Ctrl+Alt+H`)
- Transcribes speech locally with **Whisper / faster-whisper** (VAD-triggered)
- Routes the query to any configured **AI CLI backend** (Antigravity, Claude, Codex, Ollama)
- Reads the response aloud with **edge-tts** (Microsoft Neural voices) or **pyttsx3** as fallback
- Logs all conversations to **Markdown files** with full action traces

---

## File Manifest

### Project Root: `.source/`

| File | Purpose |
|------|---------|
| `main.py` | Entry point — Qt app, tray, hotkey, Whisper preload |
| `requirements.txt` | All Python dependencies |
| `build.spec` | PyInstaller build specification |
| `setup.bat` | Windows venv + pip install |
| `setup.sh` | Linux/macOS venv + pip install |
| `install_startup_windows.ps1` | Register HKCU Run key |
| `install_startup_linux.sh` | systemd user service |
| `install_startup_macos.sh` | LaunchAgent plist |

### `app/core/`

| File | Purpose |
|------|---------|
| `config.py` | TOML config manager, defaults, pre-prompt |
| `accounts.py` | Multi-account profile manager (keyring) |
| `logger.py` | Markdown session & action logging |
| `cli_runner.py` | Async subprocess streaming + backend factory |
| `stt.py` | Local Whisper STT with sounddevice + VAD |
| `tts.py` | edge-tts / pyttsx3 interruptible TTS |
| `hotkey.py` | Cross-platform global hotkey (pynput) |

### `app/backends/`

| File | Purpose |
|------|---------|
| `base.py` | Abstract backend interface + BackendInfo |
| `antigravity.py` | Google Antigravity (`agy`) adapter |
| `claude.py` | Anthropic Claude CLI adapter |
| `codex.py` | OpenAI Codex CLI adapter |
| `ollama.py` | Ollama local model adapter |

### `app/ui/`

| File | Purpose |
|------|---------|
| `styles.qss` | Windows 11 Fluent / Acrylic dark theme |
| `tray.py` | System tray icon, menu, notifications |
| `popup.py` | Floating voice popup, waveform, chat bubbles |
| `settings.py` | Full settings dialog (6-panel sidebar) |

### `tests/`

| File | Purpose |
|------|---------|
| `test_config.py` | Unit tests for config, accounts, backends |

---

## Architecture

```
main.py
├── TrayManager (system tray + notifications)
│   └── → show/hide VoicePopup on request
├── VoicePopup (floating UI)
│   ├── WaveformWidget (live audio visualizer)
│   ├── Chat bubble stream
│   └── AIWorker (background thread)
│       ├── STTEngine → faster-whisper (local)
│       ├── BackendFactory → get_backend(name)
│       │   ├── AntigravityBackend
│       │   ├── ClaudeBackend
│       │   ├── CodexBackend
│       │   └── OllamaBackend
│       └── TTSPlayer → edge-tts / pyttsx3
├── HotkeyManager (pynput daemon thread)
├── AccountManager (profiles + keyring)
├── Config (TOML, ~/.config/voiceagent/)
└── ConversationLogger (Markdown .md files)
```

---

## Security Audit

| Check | Status |
|-------|--------|
| No hardcoded secrets | ✅ All credentials via `keyring` |
| No shell injection | ✅ All subprocess calls use arg lists (`shell=False`) |
| TOML config has no sensitive defaults | ✅ Verified by `test_config_no_secrets_in_defaults` |
| API keys stored in OS keychain | ✅ `keyring.set_password()` |
| Console hidden on Windows GUI | ✅ `ctypes.windll.kernel32.FreeConsole()` |

---

## Quick Start (Windows)

```bat
cd C:\Users\Pinou\.gemini\antigravity\scratch\VoiceAgent\.source
setup.bat
.venv\Scripts\python.exe main.py
```

## Debug Mode

```bat
set VOICEAGENT_DEBUG=1
.venv\Scripts\python.exe main.py
```

## Build Executable

```bat
pip install pyinstaller
pyinstaller build.spec
# Output: dist/VoiceAgent/VoiceAgent.exe
```

## Add to Windows Startup

```powershell
powershell -ExecutionPolicy Bypass -File install_startup_windows.ps1
```

---

## Settings Dialog — Sections

1. **Général** — Global hotkey recorder, launch at startup toggle
2. **Backend IA** — CLI tool selector, install status, model picker, multi-account CRUD
3. **Voix (STT)** — Whisper model size, language, VAD toggle, silence timeout
4. **Synthèse (TTS)** — engine, voice (Neural), speech rate
5. **Pré-prompt** — Editable system prompt with reset button
6. **Journaux** — Enable/disable logging, log directory picker

---

## Validation Results

```
Python syntax check: 22/22 files ✅
Files on disk:       32/32 ✅
Security flags:      5/5 ✅
```

---

ExtraPrompte v 1.0.0  
AI Model: Gemini 2.5 Pro  
Developed by: Pinou007
