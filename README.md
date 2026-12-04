<p align="center">
  <img src="docs/assets/icon.png" width="84" alt="Aizgere Logo" />
</p>

<h1 align="center">Aizgere</h1>

<p align="center">
  <strong>Fast, portable, voice-first desktop AI assistant for Windows &amp; Linux.</strong><br/>
  Zero telemetry · 100% local data (`AizgereData/`) · Google Antigravity &amp; Anthropic Claude
</p>

---

## Why Aizgere?

- **Clean Ollama-inspired UI with native Windows Acrylic** — Borderless transparent chat, smooth AI text reveal, and a discrete floating voice HUD pill (`²+F2`) that works without opening the main window.
- **Crisp Speech-to-Text &amp; Natural TTS** — Pre-speech ring buffer + hangover VAD hysteresis + vectorized noise reduction so words are never clipped. Supports Google Speech Recognition, local `faster-whisper`, Windows Speech, Microsoft Edge Neural TTS, Windows SAPI5, and Google TTS.
- **Isolated Multi-Account AI Backends** — Connect Google Antigravity CLI (`agy`) and Anthropic Claude Code CLI (`claude`) in portable isolated profiles, complete with a compact **5-hour quota ring** (and 7-day / 5-hour hover breakdown).
- **Per-Conversation Session Workspaces** — Every New Chat creates its own `Session_YYYY-MM-DD_HH-MM-SS` folder, saved and restored with your conversation history.
- **Universal Attach (`+`), Drag &amp; Drop, and `Ctrl+V` Paste** — Drop or paste files, documents, clipboard images, or text directly into the chat bar.
- **44 Languages &amp; Accessibility** — Automatic OS language detection, script-aware font fallbacks, System / Light / Dark modes with 20 circular color swatches, and reliable **OpenDyslexic** toggle.
- **Self-Healing Portable Config** — If `config.toml` or `AizgereData/` directories are missing, Aizgere silently recreates clean defaults on launch.

---

## Windows Installation

1. Download **`Aizgere-Setup-2.2.0.exe`** (recommended) or **`Aizgere-2.2.0-win64-portable.zip`** from the [Releases](https://github.com/Pinou007/Aizgere/releases/latest) page.
2. Run the setup wizard (4 simple steps: Language, Install Path &amp; Startup, Terms &amp; GDPR, Install).
3. Manage repairs, CLI reinstalls, updates, or clean uninstalls anytime from Windows *Programs &amp; Features* or `Aizgere-Uninstall.exe`.

<a id="linux"></a>
## Linux Installation

```bash
git clone https://github.com/Pinou007/Aizgere.git
cd Aizgere
bash .source/install_aizgere_linux.sh
```

Or build from source on Linux using `.source/build_linux.sh` (Python 3.11+, PyQt6, PortAudio).

---

## Run from Source (Development)

```powershell
cd .source
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py --show
```

Run tests:

```powershell
.\.source\.venv\Scripts\python.exe -m pytest .source\tests -v
```

---

## License &amp; Privacy (GDPR)

- **Open Source (Non-Commercial):** Free to use, study, modify, and share non-commercially with attribution to **Pinou007** (`Aizgere`). Commercial use requires prior written permission (`contact@pinou007.fr`).
- **Zero Telemetry:** All settings, logs, and conversations remain locally in `AizgereData/`. See [CONDITIONS_UTILISATION_RGPD.md](.documentation/CONDITIONS_UTILISATION_RGPD.md).
