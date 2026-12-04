<p align="center">
  <img src="docs/assets/icon.png" width="92" alt="Aizgere Logo" />
</p>

<h1 align="center">Aizgere</h1>

<p align="center">
  <strong>Voice-first, ultra-fast desktop AI assistant for Windows &amp; Linux.</strong><br/>
  Zero telemetry · 100% local portable storage (<code>AizgereData/</code>) · Real OS execution via Google Antigravity &amp; Anthropic Claude
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-v2.2.0-F97316?style=for-the-badge" alt="Version v2.2.0" />
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20Linux-18181B?style=for-the-badge" alt="Windows and Linux" />
  <img src="https://img.shields.io/badge/Languages-44%20Built--in-18181B?style=for-the-badge" alt="44 Languages" />
  <img src="https://img.shields.io/badge/Privacy-Zero%20Telemetry%20(GDPR)-10B981?style=for-the-badge" alt="Zero Telemetry GDPR" />
</p>

<p align="center">
  <a href="https://github.com/Pinou007/Aizgere/releases/latest">
    <img src="https://img.shields.io/badge/%E2%AC%87%20Download%20Aizgere%20v2.2.0-Windows%20Setup%20%26%20Portable-F97316?style=for-the-badge" alt="Download Aizgere v2.2.0" />
  </a>
</p>

---

## Preview

<p align="center">
  <img src=".documentation/images/preview_chat_dark.png" width="820" alt="Aizgere Transparent Acrylic Chat" />
</p>

<p align="center">
  <img src=".documentation/images/preview_appearance_hud.png" width="820" alt="Aizgere Settings, Themes & Floating HUD" />
</p>

---

## Why Choose Aizgere?

| | Feature | What You Get |
|---|---|---|
| 🎙️ | **Crystal-Clear Voice + Pre-Roll VAD** | `0.42s` pre-speech ring buffer + hangover hysteresis + vectorized noise reduction so no word is ever clipped. Supports Google Speech, local `faster-whisper`, and Windows SAPI. |
| ⚡ | **Real Autonomous OS Control** | Executes real PowerShell/Bash commands, launches desktop apps, edits files, and browses via **Google Antigravity CLI (`agy`)** and **Anthropic Claude Code (`claude`)** with full autonomous permissions. |
| 🫧 | **Headless Floating Voice Pill (`²+F2`)** | Speak from anywhere without opening the main window — live waveform, quick AI reply, auto-dismiss, and **double-click** to jump straight into the full chat window. |
| 🔊 | **Natural Neural & Offline TTS** | Microsoft Edge Neural voices, Google TTS, and offline Windows SAPI5 with smart Markdown/URL sanitization and smooth fade-in/out audio playback. |
| 🟢 | **Live Quota Ring & Session Folders** | Compact 5-hour progress ring (with 7-day / 5-hour hover tooltip) + automatic per-conversation `Session_YYYY-MM-DD_HH-MM-SS` workspace folders. |
| 📎 | **Universal `+` Attach, Drag & Drop & `Ctrl+V`** | Drop or paste files, documents, clipboard images, or text directly into the chat bar. |
| 🎨 | **20 Circular Themes + Windows Acrylic** | System / Light / Dark modes, 20 color swatches, true native Windows 11 Acrylic & blur sliders, 44 languages, and reliable **OpenDyslexic** toggle. |
| 🛡️ | **100% Portable & GDPR-Ready** | Self-healing `AizgereData/` folder (config, logs, sessions). Zero telemetry, zero tracking, zero ads. |

---

## Download & Install

### Windows
1. Click **[Download Aizgere v2.2.0](https://github.com/Pinou007/Aizgere/releases/latest)** and run **`Aizgere-Setup-2.2.0.exe`** (or extract **`Aizgere-2.2.0-win64-portable.zip`**).
2. Complete the 4-step wizard (Language, Install Path &amp; Startup, Multilingual Markdown Terms &amp; GDPR, Install).
3. Need to repair, update, reinstall CLI tools, or uninstall? Run `Aizgere-Uninstall.exe` or open Windows *Programs &amp; Features*.

<a id="linux"></a>
### Linux

```bash
git clone https://github.com/Pinou007/Aizgere.git
cd Aizgere
bash .source/install_aizgere_linux.sh
```

---

## Run from Source &amp; Tests

```powershell
cd .source
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py --show
```

Run the test suite:

```powershell
.\.source\.venv\Scripts\python.exe -m pytest .source\tests -v
```

---

## License &amp; Privacy (GDPR)

- **Open Source (Non-Commercial):** Free to use, study, modify, and share non-commercially with attribution to **Pinou007** (`Aizgere`). Commercial use requires prior written permission (`contact@pinou007.fr`).
- **Zero Telemetry:** All data stays locally in `AizgereData/`. Full legal &amp; GDPR terms: [CONDITIONS_UTILISATION_RGPD.md](.documentation/CONDITIONS_UTILISATION_RGPD.md).
