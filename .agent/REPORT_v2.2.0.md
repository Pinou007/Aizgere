# Rapport d'exécution — Aizgere v2.2.0

## Résumé des modifications
1. **Logo & Identité visuelle** :
   - Étoile à 4 branches unifiée en un seul tracé continu et un unique dégradé orange (`#FFB35C` → `#F97316` → `#DC4A0A`) dans `.source/assets/icon.svg`, régénérée sur `icon.png`, `icon_taskbar.png`, `icon_tray.png`, `icon.ico` et `icon_taskbar.ico` (tailles `16..256`).
2. **Résilience de configuration & pré-prompt** :
   - `config.py` (`APP_VERSION = "2.2.0"`) recrée silencieusement `AizgereData/` et `config.toml` par défaut en cas d'absence ou de corruption, avec un `DEFAULT_PRE_PROMPT` simplifié.
3. **Reconnaissance vocale (STT) & VAD** :
   - `stt.py` : filtrage passe-haut vectorisé NumPy (sans boucle Python), normalisation ciblée RMS (gain max `5.0`) et buffer pré-parole (`PRE_ROLL_FRAMES = 14`, ~420 ms) + hystérésis (`HANGOVER_FRAMES = 6`, ~180 ms) dans `AudioRecorder`.
4. **Thèmes, Accessibilité & Checkboxes** :
   - `theme.py` : règles explicites `QCheckBox::indicator` et `QRadioButton::indicator` (bordure visible + coche blanche sur fond orange), pile de polices adaptée par langue et réapplication propre de `OpenDyslexic` sur toutes les fenêtres.
5. **Interface Chat, Historique, Quota & Paramètres** :
   - `widgets.py` : `QuotaRingWidget` (anneau 5h + infobulle 7j/5h), `ThemePickerWidget` (Système / Clair / Sombre + 20 pastilles circulaires), `MorphBar` avec bouton `+` universel, glisser-déposer et `Ctrl+V` (fichiers, images presse-papiers, texte), et révélation progressive du texte IA dans `ChatBubble`.
   - `popup.py` : `HistoryPopup` stylisé, sous-dossier `Session_YYYY-MM-DD_HH-MM-SS` créé à chaque nouveau chat et restauré au chargement d'une conversation (`logger.py`).
   - `settings.py` : onglet Log responsive avec bouton secondaire « Signaler un bug » pré-remplissant `actions.log`, onglet Conditions à deux onglets (`QTabWidget` Markdown local + GitHub en ligne), et onglet Crédits mis en valeur.
6. **Installateur & Maintenance Windows** :
   - `installer_win.py` & `.documentation/CONDITIONS_UTILISATION_RGPD.md` : installateur simplifié en 4 étapes avec texte juridique/RGPD complet citant le droit français et européen, et assistant 3 modes (Réparer, Mettre à jour, Désinstaller).
7. **Site GitHub Pages & Documentation** :
   - Création du site statique dans `docs/` (`index.html`, `styles.css`, `app.js`, `i18n.json` pour 44 langues, `404.html`, `CNAME` → `aizgere.pinou007.fr`) et réécriture de `README.md` en anglais.

## Validation
- `pytest .source\tests -v` : **23 passed** (0 échec).
- Compilation PyInstaller réussie (`Aizgere`, `Aizgere-Setup-2.2.0.exe`, `Aizgere-2.2.0-win64-portable.zip`).

---
ExtraPrompte v 1.0.0  
AI Model: Gemini 4 Hydrogen  
Developed by: Pinou007
