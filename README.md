<p align="center">
  <img src="docs/assets/icon.png" width="88" alt="Aizgere Logo" />
</p>

<h1 align="center">Aizgere</h1>

<p align="center">
  <strong>Fast, private, voice-first desktop AI assistant for Windows, Linux &amp; macOS.</strong><br/>
  Zero telemetry · 100% local data (<code>AizgereData/</code>) · Google Antigravity &amp; Claude Code
</p>

<p align="center">
  <a href="https://github.com/Pinou007/Aizgere/releases/latest">
    <img src="https://img.shields.io/badge/Download-v2.2.0-F97316?style=for-the-badge" alt="Download v2.2.0" />
  </a>
  <img src="https://img.shields.io/badge/Platforms-Windows%20%7C%20Linux%20%7C%20macOS-18181B?style=for-the-badge" alt="Platforms" />
  <img src="https://img.shields.io/badge/Languages-44-18181B?style=for-the-badge" alt="44 Languages" />
  <img src="https://img.shields.io/badge/License-Non--Commercial%20Open%20Source-10B981?style=for-the-badge" alt="License" />
</p>

<p align="center">
  <a href="https://aizgere.pinou007.fr">Website</a> ·
  <a href="https://github.com/Pinou007/Aizgere/releases/latest">Download</a> ·
  <a href="https://aizgere.pinou007.fr/docs/docs.html">Documentation</a> ·
  <a href=".documentation/CONDITIONS_UTILISATION_RGPD.md">Privacy &amp; GDPR</a>
</p>

---

<p align="center">
  <img src="docs/assets/preview_chat_dark.png" width="780" alt="Aizgere Chat Interface" />
</p>

---

## English

- **Voice &amp; Pre-Roll VAD:** 0.42s pre-speech ring buffer, vectorized noise reduction, and hangover hysteresis across Google Speech, local `faster-whisper`, and Windows SAPI.
- **Autonomous OS Control:** Runs commands, launches apps/websites, and creates per-conversation `Session_*` folders via **Google Antigravity CLI (`agy`)** and **Claude Code (`claude`)**.
- **Floating Voice HUD (`²+F2`):** Dictate from any app with a sleek waveform pill — double-click to open the full chat window.
- **20 Themes, Acrylic &amp; 44 Languages:** System / Light / Dark swatches, native Windows Acrylic, OpenDyslexic support, and zero-telemetry local storage.

<details>
<summary><b>Show more — Installation, Development &amp; License</b></summary>

### Download &amp; Install
- **Windows Installer:** `Aizgere-Setup-2.2.0.exe` (guided setup + 3-card Repair / Update / Uninstall manager)
- **Windows Portable:** `Aizgere-Portable-2.2.0.exe` (single file) or `Aizgere-2.2.0-win64-portable.zip`
- **Linux:** `bash install_aizgere_linux.sh`
- **macOS:** `bash .source/install_aizgere_mac.sh`

### Development &amp; Tests
```powershell
.\.source\.venv\Scripts\python.exe -m pytest .source\tests -v
```

### License
Free for **non-commercial** personal, educational, or research use with attribution to **Pinou007** (`Aizgere`). Commercial use requires prior written permission (`contact@pinou007.fr`).

</details>

---

## Français

- **Voix claire &amp; VAD pré-parole :** Buffer pré-parole de 0,42 s, réduction de bruit vectorisée et hystérésis pour Google Speech, `faster-whisper` local et Windows SAPI.
- **Contrôle réel du PC :** Exécute vos commandes, ouvre logiciels et sites web, et crée un dossier `Session_*` par conversation via **Google Antigravity CLI (`agy`)** et **Claude Code (`claude`)**.
- **Pilule vocale flottante (`²+F2`) :** Dictez depuis n'importe où et double-cliquez sur la pilule pour ouvrir l'interface complète.
- **20 Thèmes, Acrylique &amp; 44 Langues :** Modes Système / Clair / Sombre, police OpenDyslexic et stockage 100 % local sans télémétrie.

<details>
<summary><b>Afficher plus — Installation, Tests &amp; Licence</b></summary>

### Téléchargement &amp; Installation
- **Installateur Windows :** `Aizgere-Setup-2.2.0.exe` (avec assistant Réparer / Mettre à jour / Désinstaller en 3 cartes)
- **Version Portable :** `Aizgere-Portable-2.2.0.exe` (fichier unique) ou `Aizgere-2.2.0-win64-portable.zip`
- **Linux :** `bash install_aizgere_linux.sh`
- **macOS :** `bash .source/install_aizgere_mac.sh`

### Licence &amp; RGPD
Utilisation gratuite à titre **strictement non commercial** avec mention de **Pinou007** (`Aizgere`). Toute exploitation commerciale requiert une autorisation écrite à `contact@pinou007.fr`. Voir [CONDITIONS_UTILISATION_RGPD.md](.documentation/CONDITIONS_UTILISATION_RGPD.md).

</details>
