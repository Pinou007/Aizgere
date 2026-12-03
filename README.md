<p align="center">
  <img src=".source/assets/icon.png" alt="Aizgere Logo" width="110" />
</p>

<h1 align="center">Aizgere v2.1.0</h1>

<p align="center">
  <strong>Lightweight, modular, open-source AI desktop voice assistant for Windows &amp; Linux</strong><br/>
  Native Windows 11 Acrylic &amp; Blur HUD &bull; Google Antigravity &amp; Claude Code CLIs &bull; 44 Languages &bull; 100% Local Data (GDPR-ready)
</p>

<p align="center">
  <a href="http://l.pinou007.fr/Aizgere">Project Page</a> &bull;
  <a href="https://github.com/Pinou007/Aizgere/releases/latest">Latest Release</a> &bull;
  <a href=".documentation/CONDITIONS_UTILISATION_RGPD.md">Terms &amp; GDPR</a> &bull;
  <a href="https://github.com/Pinou007/Aizgere/issues/new?template=bug_report.md">Report a Bug</a>
</p>

---

## Visual Showcase

| Voice & Text Chat + Live Quota | Appearance & Interactive 3×3 HUD Grid |
| :---: | :---: |
| ![Chat Dark](.documentation/images/preview_chat_dark.png) | ![Appearance & HUD Grid](.documentation/images/preview_appearance_hud.png) |

| Nord Light Paired Theme | Credits, Support & Social Links |
| :---: | :---: |
| ![Nord Light](.documentation/images/preview_nord_light.png) | ![Credits](.documentation/images/preview_credits.png) |

---

## Quick Install (`curl` One-Liners)

### Windows (PowerShell)
Downloads the latest UAC-enabled Windows Setup (`Aizgere-Setup-2.1.0.exe`) from GitHub Releases and launches it:
```powershell
curl.exe -sSL https://raw.githubusercontent.com/Pinou007/Aizgere/main/install_win.ps1 | powershell -ExecutionPolicy Bypass -Command -
```
*Or directly via `curl` + Run:*
```powershell
curl.exe -L -o "$env:TEMP\Aizgere-Setup-2.1.0.exe" https://github.com/Pinou007/Aizgere/releases/latest/download/Aizgere-Setup-2.1.0.exe && Start-Process "$env:TEMP\Aizgere-Setup-2.1.0.exe" -Verb RunAs
```

### Linux (Bash)
```bash
curl -fsSL https://raw.githubusercontent.com/Pinou007/Aizgere/main/install_aizgere_linux.sh | bash
```

---

## Key Features

### Desktop Integration & Performance
- **Minimized-First & Single-Instance IPC**: Boots quietly into the system tray (`start_minimized = True`). Re-launching Aizgere from the Start Menu or Explorer immediately wakes and restores the active window.
- **Native Windows Taskbar Jump List**: Right-click the taskbar icon or tray icon to access your **recent conversations**, **active workspace folder**, **Talk Now**, **New Chat**, **Settings**, **Check Updates**, and **Restart**.
- **Hardware-Gentle Installer & Maintenance Wizard**:
  - UAC-elevated setup with full language switcher (persisted into app settings), automatic GitHub release check (online vs offline package), custom install path (`C:\Program Files\Aizgere`), startup registration, default theme & OpenDyslexic selection, and optional installation of **Google Antigravity CLI** / **Claude Code CLI**.
  - Registered in Windows **Apps & Features** with an integrated **Repair / Update / Uninstall Wizard** (keeps a local setup copy for repair; uninstall supports Keep Data, Delete Data, or also Uninstall Antigravity/Claude, followed by optional consent-based reboot).

### Modern UI, Paired Themes & Floating HUD
- **Rounded Blurred Mini-HUD (`MiniVoicePill`)**: Clipped via `SetWindowRgn` + `DwmEnableBlurBehindWindow` for genuine frosted transparency over desktop/apps with zero white corner artifacts, click-through behavior, multi-monitor targeting, and an interactive **3×3 miniature screen grid** in Settings → Appearance.
- **Paired Light & Dark Themes**: Paired variants for **Nord**, **Aurora**, **Ocean**, **Sepia**, **Slate**, **Forest**, **Lavender**, plus **System Auto**, **Ultra Light**, **Ultra Dark (OLED)**, **Ivory**, and **Midnight**.
- **Android-Style Toggle Switches & Hover Polish**: Animated toggle switches, muted gray controls that reveal accent colors and subtle borders on hover, vibration feedback on Mute, and smooth fade/pulse animations.
- **44 Built-In Languages** with 100% key parity across UI views and automatic OS locale detection.

### AI Backends, Quota & Conversations
- **Supported AI CLI Providers**: **Google Antigravity (`agy`)** and **Anthropic Claude (`claude`)** with Onboarding validation guards if no CLI is installed or no account is connected.
- **Single-Turn Pre-Prompt**: Concise system prompt sent once at conversation start (`is_first_turn`), followed by natural-language turns.
- **Live Quota %**: Displays real remaining account quota percentage (e.g. `Quota: 86% (7j) • 64% (5h)`) beside the discrete model selector.
- **Conversation History**: Full JSON session saving (`AizgereData/conversations/`), instant reload from the main window or Jump List, and selective/bulk deletion in Settings → Log.

---

## Building from Source

Use the interactive colored build studio script on Windows:
```powershell
.\build.bat          # Interactive menu (Windows App / Setup / Linux / All / Clean)
.\build.bat all      # Build Windows App + Setup .exe + trigger WSL Linux build
```
On Linux:
```bash
chmod +x build_linux.sh
./build_linux.sh
```
Run the automated verification suite:
```powershell
.\.source\.venv\Scripts\python.exe -m pytest .source\tests -v
```

---

## Repository Structure
```text
Aizgere/
├── .agent/              # Operational execution, security & architecture reports
├── .documentation/      # Specifications, showcase images & full GDPR/Terms document
├── .extra/              # Portable helper utilities
├── .github/             # Issue templates & GitHub workflows/docs
├── .source/             # Full PyQt6 application, installer/uninstaller, assets & tests
├── build.bat            # Colored Windows multi-target build studio
├── build_linux.sh       # Standalone Linux PyInstaller packager
├── install_win.ps1      # Windows curl/PowerShell installer bootstrapper
├── install_aizgere_linux.sh # Linux curl installer
└── version.json         # Release auto-update manifest
```

---

## Terms of Use, Open Source License & GDPR Compliance

Read the complete legal document in [`.documentation/CONDITIONS_UTILISATION_RGPD.md`](.documentation/CONDITIONS_UTILISATION_RGPD.md) (also integrated in Settings → Terms & Privacy and the Installer):

- **Zero Data Collection (GDPR)**: Aizgere collects, sells, or transmits **zero** personal data or telemetry to the author. All configurations, profiles, and conversation histories are stored strictly locally in `AizgereData/`. Voice is processed locally in RAM and forwarded only to the third-party STT/TTS/AI services chosen by the user.
- **Third-Party AI Accounts & Bans**: AI behavior is governed by third-party providers (Google Antigravity, Anthropic Claude, etc.). You must accept and abide by their Terms of Service. **Pinou007** bears zero responsibility for account restrictions, quota exhaustion, or bans.
- **Automation Risk Disclaimer**: Because connected AI tools can execute shell commands and create/modify/delete local files or read system information, unexpected actions, bugs, infinite loops, or crashes may occur. Pinou007 has zero access to your computer or data: **never expose confidential files, credentials, or critical unbacked data to the AI**. Report bugs via GitHub Issues or `contact@pinou007.fr`.
- **Attribution & Non-Commercial Restriction**: Developed by **Pinou007** with AI assistance. Free, open-source use is allowed provided you visibly credit **Pinou007 / Aizgere**. **Any monetization, resale, or commercial use is strictly prohibited without prior written permission via `contact@pinou007.fr`.** Pinou007 receives no affiliate revenue from Claude, Antigravity, or third-party licenses.
