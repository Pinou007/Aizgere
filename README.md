# AiVoice v1.6.0

Assistant vocal IA bureau léger, rapide et 100 % portable pour Windows (et Linux), doté d'une interface PyQt6 moderne à transparence Acrylique native, d'un HUD flottant click-through (**MiniVoicePill**), et d'une intégration multi-fournisseurs avec support des LLM locaux ~8 Go RAM via Ollama.

---

## Fonctionnalités principales

### Interface & Design
- **Barre vocale & texte pleine largeur (`MorphBar`)** : saisie texte fluide sur toute la largeur du tchat, dictée vocale directe avec forme d'onde en temps réel et envoi automatique ou manuel.
- **Bulles de tchat épurées & transparentes** : affichage clair sans cadres superflus ni fonds opaques, badge vocal (`[[speak]]`) / détails techniques (`[[nospeak]]`) propres, bouton de réécoute et coloration syntaxique intégrée.
- **HUD Mini-Mic flottant (`MiniVoicePill`)** : pilule compacte, **100 % click-through** (`WindowTransparentForInput` + `WA_TransparentForMouseEvents`), toujours au-dessus des autres fenêtres (`HWND_TOPMOST`), fond translucide léger (~30 % opacité / ~30 % flou) avec fondu automatique, transcription en direct et aperçu de la réponse IA.
- **Acrylique Windows 11 natif** : transparence réglable (opacité **80 %** et flou **65 %** par défaut), contrôle indépendant de la barre de titre supérieure (`DWMWA_CAPTION_COLOR`), et **12 thèmes** (`Auto`, `Clair`, `Sombre`, `OLED`, `Nord`, `Minuit`, `Sépia`, `Ardoise`, `Forêt`, `Aurore`, `Océan`, `Ivoire`).
- **Interface adaptative (Responsive)** : fenêtre redimensionnable jusqu'à `420×440`, barre latérale des paramètres repliable automatiquement en rail d'icônes sur fenêtre étroite (`< 560 px`), wrapping automatique des formulaires et cases à cocher.
- **Accessibilité & Internationalisation** : détection automatique de la langue système parmi **23 langues**, police `Plus Jakarta Sans` et mode **OpenDyslexic**, lancement automatique au démarrage activé par défaut.

### Fournisseurs IA (Cloud CLI & Local ~8 Go RAM)
- **Google Antigravity CLI (`agy`)** — profil isolé AiVoice + ouverture non-bloquante de la connexion terminal CLI.
- **Claude Code CLI (`claude`)** — profil isolé AiVoice + connexion terminal CLI dédiée.
- **LLM Local ~8 Go RAM (Ollama)** :
  - Vérification / installation et démarrage en arrière-plan du daemon Ollama.
  - Téléchargement en 1 clic des modèles recommandés ~8 Go RAM avec support natif d'appels d'outils :
    - `qwen2.5:7b` (par défaut, ~6 Go RAM)
    - `llama3.1:8b` (~7,5 Go RAM)
    - `qwen3:8b` (~7,5 Go RAM)
    - `mistral:7b` (~6 Go RAM)
  - Exécution d'outils locaux natifs via `/api/chat` (`open_app_or_url`, `run_shell`, `list_files`, `read_text_file`, `write_text_file`) avec confinement sécurisé dans le dossier de travail.

### Audio, Dictée (STT) & Synthèse vocale (TTS)
- **Reconnaissance vocale (STT)** : Google Speech Recognition, Vosk Neural Streaming (local hors ligne), faster-whisper (local), Windows Speech (SAPI5), avec filtre anti-bruit, seuil RMS (Gate) et testeur micro en direct.
- **Synthèse vocale (TTS) fiable multi-requêtes** : 3 moteurs éprouvés compatibles en enchaînement répété :
  - **Microsoft Edge Neural** (voix naturelles classiques en ligne)
  - **Windows SAPI5** (voix système hors ligne)
  - **Google TTS** (synthèse multilingue en ligne)
- **Périphériques Windows par défaut** sélectionnables et résolus dynamiquement, avec rééchantillonnage automatique (16 kHz / 24 kHz / 48 kHz).

### Raccourcis globaux & Portable Data
- Raccourcis multi-périphériques configurables (clavier dont `²+F1..F6`, combinaisons `Ctrl+Alt+...` et boutons souris).
- Toutes les données (`config.toml`, profils isolés, journaux de session et fichiers temporaires) restent stockées localement dans **`AiVoiceData/`**.

---

## Structure du projet

```text
VoiceAgent/
├── README.md
├── build.bat                  # Script de compilation PyInstaller Windows
├── .source/
│   ├── main.py                # Point d'entrée, Watchdog GPU/UI, tray & raccourcis
│   ├── requirements.txt       # Dépendances Python
│   ├── build.spec             # Spécification PyInstaller (icône vectorielle 16..256)
│   ├── assets/                # Icônes, pictogrammes SVG, polices et 23 traductions JSON
│   ├── app/
│   │   ├── backends/          # Backends Antigravity, Claude, Codex & Ollama (/api/chat tools)
│   │   ├── core/              # Config, comptes, CLI auth, STT, TTS, audio, hotkeys, logger, updater
│   │   └── ui/                # Theme/Acrylic DWM, VoicePopup, MiniVoicePill HUD, Onboarding, Settings
│   └── tests/                 # Suite de tests pytest / pytest-qt + vérification visuelle
└── AiVoiceData/               # Données portables locales (config, logs, sessions)
```

---

## Installation & Lancement (Développement)

```powershell
# 1. Créer et activer l'environnement virtuel
python -m venv .source\.venv
.\.source\.venv\Scripts\Activate.ps1

# 2. Installer les dépendances
pip install -r .source\requirements.txt

# 3. Lancer AiVoice
.\.source\.venv\Scripts\python.exe .source\main.py
```

---

## Tests & Vérification

```powershell
.\.source\.venv\Scripts\python.exe -m pytest .source\tests -v
```

---

## Compilation (Exécutable portable)

```powershell
.\build.bat
```

---

## Crédits
Développé par **Pinou007** avec l'assistance de l'IA.
Utilise PyQt6, Plus Jakarta Sans, OpenDyslexic, Boxicons, Edge TTS, Google TTS, Windows SAPI5, faster-whisper, Vosk, SpeechRecognition et Ollama.
