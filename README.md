# Aizgere v2.0.0

**Aizgere** (anciennement *AiVoice*) est un assistant vocal IA bureau léger, rapide, open source et 100 % portable pour **Windows** et **Linux**, doté d'une interface PyQt6 moderne, d'un HUD flottant flouté (**MiniVoicePill**) sans bordure ni carré blanc, et d'une intégration directe avec **Google Antigravity CLI (`agy`)** et **Claude Code CLI (`claude`)**.

Page officielle : **http://l.pinou007.fr/Aizgere**  
Contact : **contact@pinou007.fr**

---

## Nouveautés & Fonctionnalités clés (v2.0.0)

### Interface, Logo & Animations
- **Nouvelle identité & Logo flat** : logo géométrique plat inspiré de Google Antigravity / Google Gemini, icône multi-résolution (`16..256`) appliquée à l'exécutable, aux raccourcis et à la barre des tâches Windows.
- **Démarrage minimisé & Instance unique** : démarre discrètement en barre d'état (`start_minimized = True`) ; relancer Aizgere depuis le menu Démarrer ou l'exécutable réveille et affiche immédiatement la fenêtre existante.
- **Contrôles discrets & animations fluides** : boutons *Nouvelle discussion*, *Muter*, *Paramètres* et *Historique* en gris au repos se révélant au survol avec contours subtils ; animation de vibration sur *Muter*, fondu/impulsion sur *Nouvelle discussion* et *Paramètres*.
- **Toggle Switches style Android** dans les Paramètres, avec chargement optimisé sans lag ni blocage UI.
- **HUD Flottant (`MiniVoicePill`)** : région arrondie floutée sans carré blanc (`SetWindowRgn` + `DwmEnableBlurBehindWindow`), 100 % click-through, sélection de l'**écran** et des **9 positions** (haut/milieu/bas × gauche/centre/droite).

### IA, Pré-prompt unique, Quota & Historique
- **Fournisseurs actifs** : **Google Antigravity (`agy`)** et **Anthropic Claude (`claude`)** (profils isolés dans `AizgereData/`).
- **Pré-prompt optimisé envoyé une seule fois** : injecté uniquement au premier message de la discussion pour garantir l'exécution réelle des outils/applications sans bloquer l'IA, suivi d'échanges naturels.
- **Quota affiché dans chaque discussion** + sauvegarde automatique et **reprise/suppression des anciennes conversations** depuis l'interface et les Paramètres.
- **35 langues** supportées avec détection automatique de la langue système et couverture à 100 % des clés i18n.

---

## Installation & Compilation

### Installateur Windows (`Aizgere-Setup-2.0.0.exe`)
1. Téléchargez `Aizgere-Setup-2.0.0.exe` depuis la page **Releases** GitHub.
2. Lisez et acceptez les Conditions d'Utilisation et la Politique RGPD.
3. Choisissez le dossier d'installation (par défaut `C:\Program Files\Aizgere`) et cochez le lancement au démarrage si souhaité.

### Développement / Tests
```powershell
.\.source\.venv\Scripts\python.exe -m pytest .source\tests -v
```

---

## Conditions d'Utilisation, Licence & Confidentialité (RGPD)

Consultez le texte complet dans [CONDITIONS_UTILISATION_RGPD.md](.documentation/CONDITIONS_UTILISATION_RGPD.md) (également affiché lors de l'installation) :

- **Aucune collecte de données (RGPD)** : Aizgere ne collecte, ne vend et ne transmet aucune donnée personnelle vers des serveurs de l'auteur. Vos réglages et conversations restent stockés localement dans `AizgereData/`. La voix reste traitée en local et n'est transmise qu'aux services STT/TTS/IA tiers que vous sélectionnez.
- **Services tiers (Antigravity, Claude, etc.)** : toutes les actions IA sont gérées par vos comptes tiers. Vous devez respecter leurs conditions d'utilisation. **Pinou007** n'est en aucun cas responsable d'un bannissement, d'une limitation ou d'un usage non conforme.
- **Risques & Non-responsabilité** : l'IA contrôlant votre ordinateur peut modifier/supprimer des fichiers, exposer des informations ou provoquer des bugs/crashs/boucles. Pinou007 n'a aucun accès à votre machine ni à vos fichiers : **ne confiez jamais de documents sensibles ou critiques à l'IA** et conservez des sauvegardes.
- **Open Source & Interdiction de monétisation** : développé par **Pinou007** avec l'assistance de l'IA. L'utilisation gratuite avec attribution obligatoire à **Pinou007 / Aizgere** est autorisée. **Toute monétisation ou utilisation commerciale est strictement interdite sans accord préalable via `contact@pinou007.fr`.** Pinou007 ne perçoit aucune commission sur vos licences Claude, Antigravity ou tierces.
- **Signalement de bugs** : merci de signaler tout bug ou crash sur GitHub ou à `contact@pinou007.fr`.
