# Rapport complet de révision & optimisation — Aizgere v2.2.0

## 1. Corrections critiques & Optimisation
- **Détection d'installation & Désinstallateur en 3 cartes** (`installer_win.py`, `installer.spec`) :
  - Correction de `_detect_existing_install()` (vérifie strictement la clé de désinstallation Windows + la présence réelle de `Aizgere.exe`).
  - Refonte du menu de maintenance en **3 cartes cliquables avec pictogrammes SVG** (*Réparer*, *Mettre à jour*, *Désinstaller*), suppression lente et complète (`time.sleep(0.08)` par élément) nettoyant raccourcis, registre (`HKCU`/`HKLM`/`WOW6432Node`) et dossiers.
  - Démarrage instantané de l'installateur (`upx=False`, vérification GitHub différée de 200 ms).
- **Installation CLI Antigravity & Claude** (`cli_auth.py`) :
  - Suppression du blocage de pipe `stdout=PIPE` dans `start_silent_installer` (passage à `DEVNULL` + `--silent` pour `winget`, `--no-audit --no-fund` pour `npm`).
- **Reconnaissance vocale (STT) & Exécution IA** (`stt.py`, `antigravity.py`, `config.py`) :
  - Ajout d'un padding silence de `0.25s` autour de l'audio avant transcription Google Speech et mapping complet des langues.
  - Remplacement du modèle obsolète `gemini-3.8-flash-low` par `gemini-4-hydrogen-low`, `--mode auto --dangerously-skip-permissions --add-dir`, et récupération automatique sur `invalid model selection`.
- **Thèmes Clair/Sombre** (`theme.py`) :
  - Styles explicites `QTabWidget::pane`, `QTabBar::tab`, `QTextBrowser` et `QPlainTextEdit` pilotés par `get_palette()` pour éliminer toute fuite sombre en thème clair.
- **Version portable fichier unique & `build.bat`** (`portable.spec`, `build.bat`) :
  - Production de `Aizgere-Portable-2.2.0.exe` (exécutable unique), `Aizgere-2.2.0-win64-portable.zip`, `Aizgere-Setup-2.2.0.exe` et `dist/linux/` (scripts Linux).

## 2. Site Web (`docs/` & racine `CNAME`) & Documentation
- `CNAME` conservé uniquement à la racine (`aizgere.pinou007.fr`).
- Zéro émoji : pictogrammes SVG uniformes, captures anglaises Claires & Sombres dynamiques, bouton thème cyclique (`Système → Sombre → Clair`) et `docs/i18n.js` embarqué pour les 44 langues même hors-ligne (`file://`).
- Navbar sticky avec menu burger mobile, bandeau desktop-only affiché uniquement sur `download.html`, documentation complète avec guide développeur dans `docs.html`, CGU/RGPD complètes sur `privacy.html`, confettis sur `thanks.html`, et animation de secousse sur `goodbye.html`.
- `README.md` bilingue EN/FR avec boutons de téléchargement, licences et sections dépliables.

## 3. Validation
- `pytest .source\tests -v` : **24 passed** en 15.77 s.
- `build.bat all --no-pause` : compilation réussie (`exit 0`).

---
ExtraPrompte v 1.0.0  
AI Model: Gemini 4 Hydrogen  
Developed by: Pinou007
