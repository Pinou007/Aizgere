<p align="center">
  <img src="docs/assets/icon.png" width="92" alt="Aizgere Logo" />
</p>

<h1 align="center">Aizgere</h1>

<p align="center">
  <strong>Voice-first desktop AI assistant for Windows, Linux &amp; macOS.</strong><br/>
  Zero telemetry · 100% local portable storage (<code>AizgereData/</code>) · Real OS execution via Google Antigravity &amp; Claude Code
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-v2.2.0-F97316?style=for-the-badge" alt="Version v2.2.0" />
  <img src="https://img.shields.io/badge/License-Open%20Source%20(Non--Commercial)-18181B?style=for-the-badge" alt="Non-Commercial Open Source" />
  <img src="https://img.shields.io/badge/Languages-44%20Built--in-18181B?style=for-the-badge" alt="44 Languages" />
  <img src="https://img.shields.io/badge/Privacy-GDPR%20Zero%20Telemetry-10B981?style=for-the-badge" alt="GDPR Zero Telemetry" />
</p>

<p align="center">
  <a href="https://github.com/Pinou007/Aizgere/releases/latest">
    <img src="https://img.shields.io/badge/%E2%AC%87%20Download%20Aizgere%20v2.2.0-Setup%20%7C%20Portable%20%7C%20Linux%20%7C%20macOS-F97316?style=for-the-badge" alt="Download Aizgere v2.2.0" />
  </a>
</p>

---

## English

### Preview

<p align="center">
  <img src="docs/assets/preview_chat_dark.png" width="800" alt="Aizgere Transparent Chat" />
</p>

### Key Features
- **Crisp Voice Capture + Pre-Roll VAD:** 0.42s pre-speech ring buffer + vectorized noise reduction + hangover hysteresis across Google Speech, local `faster-whisper`, and Windows SAPI.
- **Real OS Control:** Runs commands, opens applications/URLs, and manages per-conversation `Session_*` folders via **Google Antigravity CLI (`agy`)** and **Claude Code (`claude`)**.
- **Headless Floating HUD (`²+F2`):** Speak from anywhere with a floating waveform pill; double-click it to open the full chat window.
- **20 Themes, Windows Acrylic & 44 Languages:** System / Light / Dark modes, OpenDyslexic support, and zero-telemetry local storage (`AizgereData/`).

<details>
<summary><b>Show more (Download, Build &amp; Architecture)</b></summary>

- **Windows Setup:** Download `Aizgere-Setup-2.2.0.exe` (includes 3-card Repair / Update / Uninstall manager).
- **Windows Portable:** Download `Aizgere-Portable-2.2.0.exe` (single file) or `Aizgere-2.2.0-win64-portable.zip`.
- **Linux:** `bash install_aizgere_linux.sh` | **macOS:** `bash .source/install_aizgere_mac.sh`.
- **Tests:** `.\.source\.venv\Scripts\python.exe -m pytest .source\tests -v`
- **Build All:** Run `build.bat` at the repository root.

</details>

---

## Français

### Fonctionnalités principales
- **Capture vocale précise + VAD pré-parole :** Buffer pré-parole de 0,42 s, réduction de bruit vectorisée et hystérésis pour Google Speech, `faster-whisper` local et Windows SAPI.
- **Contrôle réel du PC :** Exécute vos commandes, ouvre logiciels et sites web, et crée un dossier `Session_*` par conversation via **Google Antigravity CLI (`agy`)** et **Claude Code (`claude`)**.
- **Pilule vocale flottante (`²+F2`) :** Dictez depuis n'importe où ; double-cliquez sur la pilule pour ouvrir la fenêtre complète.
- **20 Thèmes, Acrylique Windows & 44 Langues :** Modes Système / Clair / Sombre, police OpenDyslexic et stockage 100 % local (`AizgereData/`).

<details>
<summary><b>Afficher plus (Téléchargement, Compilation &amp; Licence)</b></summary>

- **Installateur Windows :** `Aizgere-Setup-2.2.0.exe` (avec assistant Réparer / Mettre à jour / Désinstaller en 3 cartes).
- **Version Portable :** `Aizgere-Portable-2.2.0.exe` (exécutable unique) ou `Aizgere-2.2.0-win64-portable.zip`.
- **Linux :** `bash install_aizgere_linux.sh` | **macOS :** `bash .source/install_aizgere_mac.sh`.
- **Licence Open Source (Non Commerciale) :** Gratuite pour tout usage personnel/éducatif avec mention de **Pinou007** (`Aizgere`). Toute utilisation commerciale requiert une autorisation écrite à `contact@pinou007.fr`.
- **Conditions &amp; RGPD :** [CONDITIONS_UTILISATION_RGPD.md](.documentation/CONDITIONS_UTILISATION_RGPD.md)

</details>
