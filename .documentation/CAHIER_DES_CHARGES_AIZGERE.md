# Cahier des Charges & Architecture — Aizgere v2.0.0

## 1. Identité & Charte Graphique
- **Nom du logiciel** : **Aizgere** (anciennement AiVoice)
- **Auteur** : Pinou007 (développé avec l'assistance de l'IA)
- **Logo** : Géométrique plat (flat), forme prismatique/étoile distinctive inspirée de Google Antigravity et Google Gemini, dégradé orange (`#FF8A2B` → `#F97316` → `#EA580C`), fond 100 % transparent.
- **Icônes système** : `icon.ico` & `icon_taskbar.ico` multi-tailles (`16, 24, 32, 48, 64, 128, 256`), `SetCurrentProcessExplicitAppUserModelID("Pinou007.Aizgere.Desktop.2.0")`, icône appliquée sur l'exécutable Windows, la fenêtre principale, la barre des tâches et le tray.
- **Palette persistante** : Noir/charbon profond (`#121214`), surfaces plates (`#1C1C20`, `#26262B`), bordures subtiles (`#2E2E34`), accent orange (`#F97316`), texte net (`#FAFAFA`), icônes discrètes grises (`#A1A1AA`) qui se révèlent au survol (`:hover`) avec contours subtils.

---

## 2. Comportement au Démarrage, Instance Unique & Performance
1. **Démarrage minimisé par défaut** : `general.start_minimized = True`. Au lancement, l'application démarre discrètement dans la zone de notification (tray) sans bloquer le bureau.
2. **Instance unique (Single-Instance IPC)** : Utilisation de `QLocalServer` / `QLocalSocket` (`Aizgere_SingleInstance_v2`). Si l'utilisateur lance Aizgere depuis le menu Démarrer ou double-clique sur l'exécutable alors qu'il tourne déjà, la fenêtre existante est automatiquement restaurée, dés-iconifiée et mise au premier plan.
3. **Optimisation du démarrage & suppression des lags/crashs Paramètres** :
   - Chargement asynchrone non-bloquant des modèles CLI (`list_all_account_model_choices`), des périphériques audio (`pyaudio`) et de l'historique des journaux.
   - Protection de `dispatch_to_main` et des callbacks thread-safe contre les widgets détruits.
   - `SettingsView` pré-construit de manière légère sans lecture synchrone de 40 fichiers `.md` ni scan `PyAudio` bloquant sur le thread UI.

---

## 3. HUD Flottant (MiniVoicePill) — Multi-Écrans & 9 Positions
- **Zéro carré blanc** : Remplacement de `DWMWA_SYSTEMBACKDROP_TYPE (38)` (qui générait des coins blancs carrés sous Qt) par `SetWindowRgn` (`CreateRoundRectRgn`) + `DwmEnableBlurBehindWindow` avec région arrondie exacte, offrant un vrai flou translucide sur le bureau et les applications ouvertes.
- **Sélection dans les Paramètres** :
  - **Écran cible** (`ui.hud_screen`, index ou `"primary"`).
  - **9 positions configurables** (`ui.hud_position`) : `top_left`, `top_center`, `top_right`, `middle_left`, `middle_center`, `middle_right`, `bottom_left`, `bottom_center`, `bottom_right`.

---

## 4. Ergonomie UI, Toggle Switches & Animations
- **Boutons discrets gris au repos / révélés au survol** : Nouvelle discussion, Muter et Paramètres en gris (`text_muted`) au repos, révélés avec couleur d'accent et contour subtil au survol.
- **Animations dédiées** :
  - Vibration horizontale (shake) lors du clic sur **Muter**.
  - Animation visuelle (pulse / fondu doux) lors de **Nouvelle discussion**.
  - Animation d'ouverture / rotation subtile lors du clic sur **Paramètres**.
- **Toggle Switches style Android** : Composant réutilisable `ToggleSwitch` animé remplaçant les cases à cocher dans les Paramètres.

---

## 5. Connexion IA, Pré-Prompt Unique & Quota
- **Fournisseurs actifs** : Google Antigravity (`agy`) et Claude (`claude`). Ollama / LLM Local désactivé temporairement de l'interface (`VISIBLE_BACKENDS = ("antigravity", "claude")`).
- **Pré-prompt corrigé, court et clair** : Instructions concises indiquant à l'IA d'exécuter réellement les outils système/applications et de séparer `[[speak]]` / `[[nospeak]]`.
- **Envoi unique par conversation** : Le pré-prompt et le contexte système ne sont injectés **qu'au premier message d'une conversation** (`_turn_count == 0`), puis les échanges suivants utilisent un langage naturel fluide.
- **Affichage du quota** : Badge de quota affiché pour chaque discussion dans l'interface principale.

---

## 6. Historique des Conversations & Suppression
- Sauvegarde structurée de chaque conversation dans `AizgereData/logs/conversations/*.json` (en plus des logs `.md`).
- **Relance d'une ancienne discussion** depuis l'interface principale (sélecteur/tiroir d'historique pour recharger les bulles et poursuivre la discussion).
- **Suppression sélective ou globale** des anciennes conversations depuis les **Paramètres**.

---

## 7. Internationalisation (i18n) — Zéro Chaîne Hardcodée
- Extension à **28+ langues** majeures.
- Extraction de 100 % des textes UI vers les clés `t(...)` dans `.source/assets/lang/*.json`.
- Test automatisé vérifiant la présence et la traduction de toutes les clés dans toutes les langues.

---

## 8. Packaging, Installateur, RGPD & GitHub Release
- Documentation légale & RGPD complète dans `.documentation/CONDITIONS_UTILISATION_RGPD.md` et `README.md`.
- Build Windows (`dist/windows/Aizgere/Aizgere.exe`) + Installateur GUI Windows (`Aizgere-Setup-2.0.0.exe`) avec choix du dossier (défaut `Program Files\Aizgere`), acceptation des conditions RGPD, option démarrage automatique, et ouverture de `http://l.pinou007.fr/Aizgere` en fin d'installation.
- Build Linux via WSL (`dist/linux/Aizgere/Aizgere`) + archive/installateur Linux (`install_aizgere_linux.sh`).
- Mise à jour GitHub (`Pinou007/Aizgere` / dépôt actuel), description et publication d'une Release avec les exécutables/installateurs.
