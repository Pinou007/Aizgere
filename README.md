<div align="center">
  <img src=".source/assets/logo.svg" alt="AiVoice Logo" width="110" height="110" />
  <h1>AiVoice v1.6.0</h1>
  <p>
    <strong>Assistant vocal IA sobre, rapide, transparent et portable (Windows &amp; Linux)</strong><br />
    Interface épurée inspirée d'Ollama (chat transparent sur Acrylique Windows natif, 12 thèmes, accent Orange <code>#F97316</code>),<br />
    23 langues auto-détectées, reconnaissance &amp; synthèse vocale locale/cloud avec rééchantillonnage automatique,<br />
    et contrôle réel de votre PC via <strong>Google Antigravity (<code>agy</code>)</strong> et <strong>Claude Code (<code>claude</code>)</strong>.
  </p>
</div>

---

## Fonctionnalités principales

### Interface & Design Acrylique
- **Chat transparent sans cadre** : Aucune boîte ni contour agressif sur les messages utilisateur ou IA — le verre **Acrylique Windows 11/10** reste visible sur toute la fenêtre.
- **Acrylique & Flou réglables (`0 %` – `100 %`)** : Opacité par défaut à **25 %** avec curseur de flou progressif (verre clair sans flou via opacité DWM, Mica, Mica Alt et Acrylic complet).
- **12 thèmes légers intégrés** : `Auto`, `Clair`, `Sombre`, `OLED`, `Nord`, `Bleu Nuit`, `Sépia`, `Ardoise`, `Forêt`, `Aurore`, `Océan` et `Ivoire`.
- **Barre de dossier discrète** : Affiche le dossier de session actif en gris italique en bas à gauche avec ouverture rapide au survol sans décalage d'interface.
- **Accessibilité & Ergonomie** : 23 langues majeures auto-détectées, police OpenDyslexic en option, barre centrale adaptative texte / onde vocale, pièces jointes d'images (glisser-déposer ou clic) et mode **Mini-Mic** (`²+F2`).

### Audio, Reconnaissance Vocale (STT) & Synthèse Vocale (TTS)
- **Périphérique Windows par défaut + Sélection matérielle** : Utilise par défaut le micro et le casque/haut-parleur Windows actifs tout en listant tous les périphériques matériels détectés.
- **Rééchantillonnage matériel automatique** : Probing PortAudio multi-fréquences (`16 / 22.05 / 24 / 44.1 / 48 kHz`, mono/stéréo) éliminant les erreurs `Invalid sample rate (PaErrorCode -9997)` sur périphériques WASAPI, USB et Voicemeeter.
- **4 moteurs STT** :
  - **Google Speech** (recommandé par défaut, avec débruitage + Voice Gate)
  - **Vosk Neural Streaming** (local rapide hors ligne)
  - **Whisper local** (`faster-whisper`)
  - **Windows Speech** (hors ligne)
- **6 moteurs TTS** :
  - **Kokoro ONNX** (voix humaine IA 100 % locale)
  - **Microsoft Edge Neural** (voix HD multilingues)
  - **Piper Neural AI** (local hors ligne)
  - **Windows SAPI5** (`pyttsx3`) & **Windows System.Speech**
  - **Google TTS**
- **Balises vocales intelligentes** : Lecture uniquement de la partie utile entre `[[speak]]...[[/speak]]`, masquage vocal automatique des blocs techniques `[[nospeak]]...[[/nospeak]]` et des blocs de code ```` ```...``` ````.

### Backends IA natifs (Compte unique) & Exécution réelle
- **Google Antigravity (`agy`)** et **Anthropic Claude Code (`claude`)** en **mode compte unique natif** (aucune duplication de profils ni gestion manuelle de clés API).
- **Connexion CLI en 1 clic** : Bouton *Ouvrir la connexion CLI* pour authentifier votre session une seule fois + vérification réelle via `agy models` / `claude auth status`.
- **Actions système concrètes** : Exécution directe des outils shell (`run_command`, `PowerShell`, `Bash`), ouverture durable d'applications Windows/UWP (`calc`, `notepad`, navigateur, dossiers) et pré-prompt système personnalisable.

---

## Raccourcis par défaut

| Raccourci | Action |
| :--- | :--- |
| `² + F1` | Parler dans la discussion active (micro) |
| `² + F2` | Activer le Mini-Mic flottant discret |
| `² + F3` | Démarrer une nouvelle discussion |
| `² + F4` | Activer la saisie texte |
| `² + F5` | Arrêter la dictée / la lecture vocale |
| `² + F6` | Couper / réactiver le son de l'IA |
| `Ctrl + Alt + W` | Afficher / masquer la fenêtre |
| `Ctrl + Alt + P` | Ouvrir les paramètres |
| `Ctrl + L` | Réinitialiser la conversation |

> Tous les raccourcis sont personnalisables (clavier **et** boutons latéraux/molette de souris) dans **Paramètres → Raccourcis**.

---

## Installation (Développement)

### Windows
```bat
cd .source
setup.bat
.venv\Scripts\python.exe main.py
```

### Linux / macOS
```bash
cd .source
chmod +x setup.sh
./setup.sh
source .venv/bin/activate
python main.py
```

### Tests automatisés
```bat
.source\.venv\Scripts\python.exe -m pytest .source\tests -v
```

> Définissez `AIVOICE_DEBUG=1` avant le lancement pour conserver la console et afficher les traces détaillées.

---

## Compilation en exécutables (Windows &amp; Linux)

### Depuis Windows
```bat
:: Compiler Windows (.exe) ET Linux (via WSL)
build.bat

:: Compiler uniquement Windows (.exe)
build.bat win
```

### Depuis Linux (natif)
```bash
sudo apt update
sudo apt install -y python3-venv python3-dev portaudio19-dev build-essential libxcb-cursor0
chmod +x build_linux.sh
./build_linux.sh
```

**Sorties compilées :**
- Windows : `dist/windows/AiVoice/AiVoice.exe`
- Linux : `dist/linux/AiVoice/AiVoice`

---

## Architecture & Données portables

```text
VoiceAgent/
├── build.bat                 # Script de build Windows (.exe) + Linux (WSL)
├── build_linux.sh            # Script de build natif Linux
├── README.md                 # Documentation du projet
├── AiVoiceData/              # Dossier portable généré au lancement (hors Git)
│   ├── config/config.toml    # Préférences utilisateur
│   ├── models/               # Modèles locaux (Kokoro ONNX, Piper, Vosk, Whisper)
│   ├── logs/                 # Journal actions.log, crash logs et sessions Markdown
│   └── workspace/            # Dossiers de travail créés par session
├── .documentation/
│   └── ARCHITECTURE.md       # Schémas et architecture technique détaillée
└── .source/
    ├── main.py               # Point d'entrée PyQt6 (AppUserModelID, watchdog anti-crash)
    ├── build.spec            # Configuration PyInstaller (avec hooks TTS/STT)
    ├── requirements.txt      # Dépendances Python
    ├── app/
    │   ├── backends/         # Connecteurs Antigravity (agy) et Claude Code (claude)
    │   ├── core/             # Config, i18n (23 langues), Audio/STT/TTS, Hotkey, Auth CLI
    │   └── ui/               # Thèmes (12 palettes), Acrylique Windows, Chat transparent, Paramètres
    ├── assets/               # Logo SVG vectoriel sans fond, icônes .ico/.png, 23 langues JSON
    └── tests/                # Suite de tests pytest / pytest-qt
```

Consultez [`.documentation/ARCHITECTURE.md`](.documentation/ARCHITECTURE.md) pour plus de détails techniques.
