# Rapport d'Exécution — Refonte & Audit Aizgere v2.0.0

**Date :** 2026-12-03  
**Périmètre :** Audit complet, correction de bugs/crashs/lags, refonte graphique & rebranding **Aizgere v2.0.0**, conformité RGPD/légale, build Windows + Installateur GUI + scripts Linux, et publication GitHub Release.

---

## 1. Travaux Réalisés

1. **Identité, Logo & Icônes système**
   - Renommage complet `AiVoice` → **`Aizgere`** (`APP_VERSION = "2.0.0"`, `AizgereData/` avec migration automatique depuis `AiVoiceData/`).
   - Création du nouveau logo flat géométrique inspiré d'Antigravity / Gemini (`.source/assets/icon.svg`, `icon.png`, `icon.ico`, `icon_taskbar.ico` au format standard DIB+PNG `16..256`) + `SetCurrentProcessExplicitAppUserModelID("Pinou007.Aizgere.Desktop.2.0")`.

2. **Démarrage Minimisé, Instance Unique & Performance**
   - `general.start_minimized = True` par défaut ; démarrage discret en zone de notification.
   - Serveur IPC `QLocalServer` / `QLocalSocket` (`Aizgere_SingleInstance_v2`) : relancer Aizgere depuis le menu Démarrer ou l'explorateur réveille et dés-minimise l'instance existante.
   - Chargement asynchrone des modèles CLI (`_sig_quick_choices`), suppression du scan synchrone de 40 logs dans `SettingsView.__init__`, démarrage différé des hooks globaux.

3. **HUD Flottant (`MiniVoicePill`) sans carré blanc & Multi-écrans**
   - Remplacement de `DWMWA_SYSTEMBACKDROP_TYPE` par `SetWindowRgn` (`CreateRoundRectRgn`) + `DwmEnableBlurBehindWindow`, supprimant totalement les coins carrés blancs tout en conservant le flou d'arrière-plan.
   - Sélecteur d'écran (`ui.hud_screen`) et **9 positions configurables** (`ui.hud_position`) dans les Paramètres.

4. **Animations, Toggle Switches & Contrôles Discrets**
   - Composant `ToggleSwitch` animé style Android remplaçant les checkboxes dans les Paramètres.
   - Boutons discrets gris au repos (`_HoverIconBtn`) révélés au survol avec contours subtils (`New Chat`, `Mute`, `Settings`, `History`).
   - Animation de vibration sur `Muter`, impulsion/fondu sur `Nouvelle discussion` et `Paramètres`.

5. **Connexion IA, Pré-Prompt Unique, Quota & Historique**
   - Masquage temporaire d'Ollama (`VISIBLE_BACKENDS = ("antigravity", "claude")`).
   - Pré-prompt court, clair et actionnable, injecté **une seule fois** au premier tour (`is_first_turn`) dans `AIWorker` / `build_enriched_prompt`.
   - Badge de quota affiché dans chaque discussion (`_quota_top_lbl`, `_credit_lbl`).
   - Sauvegarde structurée des conversations (`AizgereData/conversations/*.json`), reprise d'anciennes discussions depuis l'interface principale, et suppression unitaire/globale dans les Paramètres.

6. **Internationalisation (35 langues) & Documentation RGPD**
   - Extension de 23 à **35 langues** avec 165 clés vérifiées à 100 % sur chaque fichier JSON.
   - Rédaction complète des Conditions d'Utilisation, Politique RGPD et Clauses de Non-Responsabilité dans `.documentation/CONDITIONS_UTILISATION_RGPD.md` et `README.md`.

---

## 2. Validation & Tests
- **Pytest** : `.\.source\.venv\Scripts\python.exe -m pytest .source\tests -v` → **21 passed** (couvrant config, migrations, pré-prompt unique, historique, 35 langues, TTS multi-boucles, ToggleSwitch, HUD 9 positions, responsive 440×620).
- **Build Windows** : `dist\windows\Aizgere\Aizgere.exe` et installateur GUI `dist\windows\Aizgere-Setup-2.0.0.exe` compilés avec succès.
- **Note Linux** : WSL est actuellement en Mode Sans Échec (`MODE SANS ECHEC ACTIVE` sans `/mnt/c`), `build_linux.sh` et `install_aizgere_linux.sh` ont été mis à jour pour exécution directe sur machine Linux.

---

ExtraPrompte v 1.0.0
AI Model: Gemini 4 Hydrogen
Developed by: Pinou007
