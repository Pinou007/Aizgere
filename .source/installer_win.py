"""
Aizgere v2.1.0 — Full Multilingual GUI Installer, Updater, Repair & Uninstaller Wizard

Features:
- Splash Welcome Page (large flat logo, app name, prominent Install button)
- Multi-language selector dynamically translating the entire installer + persisting app default language
- Automatic GitHub release version check (defaults to online download if newer exists, else embedded offline archive)
- Custom install path (default C:\\Program Files\\Aizgere), Startup launch, Default Theme, OpenDyslexic (preserving onboarding!)
- Optional side-by-side install of Google Antigravity CLI and/or Claude Code CLI
- Full Terms & GDPR acceptance, low-CPU/RAM/bandwidth gentle extraction, Windows Programs & Features registration
- Maintenance / Repair / Uninstall mode (--uninstall / --repair / Aizgere-Uninstall.exe) with:
  * Repair/Reinstall using cached installer copy
  * Update from GitHub
  * Uninstall program only (keep data) / + Delete data / + Uninstall Antigravity & Claude
  * Opens http://l.pinou007.fr/Aizgere & asks consent to reboot PC cleanly
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser
import winreg
import zipfile
from pathlib import Path

try:
    import tomllib
except ImportError:
    import tomli as tomllib  # type: ignore[no-redef]

import tomli_w
from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QStackedWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

APP_NAME = "Aizgere"
APP_VERSION = "2.2.0"
GITHUB_REPO = "Pinou007/Aizgere"
FINISH_URL = "https://aizgere.pinou007.fr/thanks"
THANKS_URL = "https://aizgere.pinou007.fr/thanks"
GOODBYE_URL = "https://aizgere.pinou007.fr/goodbye"
BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
UNINSTALL_REG_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_NAME}"

_LOCALE_TAG_MAP = {
    "fr": ("Français (France)", "fr-FR"),
    "en": ("English (United States)", "en-US"),
    "es": ("Español (España)", "es-ES"),
    "de": ("Deutsch (Deutschland)", "de-DE"),
    "it": ("Italiano (Italia)", "it-IT"),
    "pt": ("Português (Brasil)", "pt-BR"),
    "nl": ("Nederlands (Nederland)", "nl-NL"),
    "pl": ("Polski (Polska)", "pl-PL"),
    "ru": ("Русский (Россия)", "ru-RU"),
    "uk": ("Українська (Україна)", "uk-UA"),
    "ja": ("日本語 (日本)", "ja-JP"),
    "ko": ("한국어 (대한민국)", "ko-KR"),
    "zh": ("中文 (简体)", "zh-CN"),
    "ar": ("العربية (السعودية)", "ar-SA"),
    "tr": ("Türkçe (Türkiye)", "tr-TR"),
    "hi": ("हिन्दी (भारत)", "hi-IN"),
    "sv": ("Svenska (Sverige)", "sv-SE"),
    "da": ("Dansk (Danmark)", "da-DK"),
    "fi": ("Suomi (Suomi)", "fi-FI"),
    "no": ("Norsk (Norge)", "nb-NO"),
    "cs": ("Čeština (Česko)", "cs-CZ"),
    "ro": ("Română (România)", "ro-RO"),
    "hu": ("Magyar (Magyarország)", "hu-HU"),
    "el": ("Ελληνικά (Ελλάδα)", "el-GR"),
    "he": ("עברית (ישראל)", "he-IL"),
    "th": ("ไทย (ไทย)", "th-TH"),
    "vi": ("Tiếng Việt (Việt Nam)", "vi-VN"),
    "id": ("Bahasa Indonesia", "id-ID"),
    "ms": ("Bahasa Melayu", "ms-MY"),
    "bn": ("বাংলা (বাংলাদেশ)", "bn-BD"),
    "ur": ("اردو (پاکستان)", "ur-PK"),
    "fa": ("فارسی (ایران)", "fa-IR"),
    "bg": ("Български (България)", "bg-BG"),
    "sk": ("Slovenčina (Slovensko)", "sk-SK"),
    "hr": ("Hrvatski (Hrvatska)", "hr-HR"),
    "sr": ("Српски (Србија)", "sr-RS"),
    "ca": ("Català (Espanya)", "ca-ES"),
    "lt": ("Lietuvių (Lietuva)", "lt-LT"),
    "lv": ("Latviešu (Latvija)", "lv-LV"),
    "sl": ("Slovenščina (Slovenija)", "sl-SI"),
    "sw": ("Kiswahili (Kenya)", "sw-KE"),
    "mr": ("मराठी (भारत)", "mr-IN"),
    "te": ("తెలుగు (భారతదేశం)", "te-IN"),
    "ta": ("தமிழ் (இந்தியா)", "ta-IN"),
}


class _AndroidToggle(QWidget):
    """Android-style sliding pill toggle switch with label."""

    toggled = pyqtSignal(bool)

    def __init__(self, text: str = "", checked: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._checked = bool(checked)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 2, 0, 2)
        row.setSpacing(10)

        self._btn = QPushButton()
        self._btn.setCheckable(True)
        self._btn.setChecked(self._checked)
        self._btn.setFixedSize(42, 22)
        self._btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn.clicked.connect(self._on_click)
        row.addWidget(self._btn)

        self._lbl = QLabel(text)
        self._lbl.setCursor(Qt.CursorShape.PointingHandCursor)
        row.addWidget(self._lbl, 1)
        self._refresh()

    def _on_click(self) -> None:
        self._checked = self._btn.isChecked()
        self._refresh()
        self.toggled.emit(self._checked)

    def mousePressEvent(self, event) -> None:
        self._btn.click()

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, v: bool) -> None:
        self._checked = bool(v)
        self._btn.setChecked(self._checked)
        self._refresh()

    def setText(self, text: str) -> None:
        self._lbl.setText(text)

    def _refresh(self) -> None:
        if self._checked:
            self._btn.setStyleSheet(
                "QPushButton { background-color: #F97316; border: none; border-radius: 11px; text-align: right; padding: 2px 3px; color: #FFFFFF; font-size: 13px; }"
            )
            self._btn.setText("●")
        else:
            self._btn.setStyleSheet(
                "QPushButton { background-color: #2E2E36; border: 1px solid #42424E; border-radius: 11px; text-align: left; padding: 2px 3px; color: #A1A1AA; font-size: 13px; }"
            )
            self._btn.setText("●")


def _parse_ver(v: str) -> tuple[int, ...]:
    nums = []
    for part in str(v).lstrip("vV").split("."):
        try:
            nums.append(int("".join(c for c in part if c.isdigit()) or 0))
        except ValueError:
            nums.append(0)
    return tuple(nums)


# Built-in Installer Localization Dictionary (FR / EN + auto-mapped fallback for all 44 languages)
_I18N: dict[str, dict[str, str]] = {
    "fr": {
        "win_title": f"Installation de {APP_NAME} v{APP_VERSION}",
        "maint_title": f"Maintenance & Désinstallation — {APP_NAME} v{APP_VERSION}",
        "tagline": "Assistant vocal IA bureau — léger, moderne et open source.",
        "btn_install": "Installer",
        "btn_next": "Suivant",
        "btn_back": "Retour",
        "btn_browse": "Parcourir...",
        "btn_finish": "Terminer",
        "btn_cancel": "Annuler",
        "choose_lang": "Choisissez la langue d'installation et de l'application :",
        "source_title": "Source d'installation & Dossier",
        "checking_gh": "Vérification de la dernière version sur GitHub...",
        "gh_newer": "Nouvelle version disponible sur GitHub : v{ver} (recommandée)",
        "gh_same": "Votre installateur (v{ver}) est déjà à jour.",
        "gh_offline": "Hors ligne ou dépôt privé — pack hors-ligne local sélectionné.",
        "src_offline": "Utiliser l'archive locale intégrée (v{ver})",
        "src_online": "Télécharger et installer depuis GitHub ({ver})",
        "dest_label": "Dossier d'installation :",
        "chk_startup": "Lancer Aizgere automatiquement au démarrage de Windows",
        "chk_desktop": "Créer un raccourci sur le Bureau",
        "custom_title": "Apparence initiale & Accessibilité",
        "custom_note": "Ces préférences seront enregistrées pour l'assistant de bienvenue au premier lancement.",
        "theme_label": "Thème par défaut :",
        "chk_dyslexic": "Activer la police OpenDyslexic (accessibilité lecture)",
        "extras_title": "Fournisseurs IA & Conditions (RGPD)",
        "install_cli_hint": "Installer automatiquement les outils IA CLI manquants (optionnel) :",
        "chk_agy": "Installer Google Antigravity CLI (winget)",
        "chk_claude": "Installer Claude Code CLI (npm)",
        "accept_terms": "J'ai lu et j'accepte les Conditions d'Utilisation, l'interdiction commerciale et la Politique RGPD",
        "installing": "Installation en cours (faible impact CPU/RAM)...",
        "done_msg": "Aizgere a été installé avec succès !",
        "chk_launch": "Lancer Aizgere maintenant (avec l'assistant de bienvenue)",
        "maint_header": "Assistant de Réparation, Mise à jour & Désinstallation",
        "maint_desc": "Choisissez l'opération à effectuer sur votre installation Aizgere :",
        "opt_repair": "Réparer / Réinstaller Aizgere (conserve vos données et profils)",
        "opt_update": "Mettre à jour Aizgere vers la dernière version GitHub",
        "opt_uninst_keep": "Désinstaller uniquement le programme (conserver AizgereData)",
        "opt_uninst_data": "Désinstaller le programme ET supprimer vos données (AizgereData)",
        "opt_uninst_all": "Désinstaller tout + supprimer données + supprimer les CLI IA sélectionnées :",
        "chk_rm_agy": "Désinstaller aussi Google Antigravity CLI",
        "chk_rm_claude": "Désinstaller aussi Claude Code CLI",
        "btn_execute": "Exécuter",
        "uninst_done": "Opération terminée. La page d'information va s'ouvrir.",
        "reboot_title": "Redémarrage recommandé",
        "reboot_ask": "Voulez-vous redémarrer votre ordinateur maintenant pour finaliser le nettoyage ?",
    },
    "en": {
        "win_title": f"{APP_NAME} v{APP_VERSION} Setup",
        "maint_title": f"{APP_NAME} v{APP_VERSION} — Repair & Uninstall",
        "tagline": "Lightweight, modern, open-source desktop AI voice assistant.",
        "btn_install": "Install",
        "btn_next": "Next",
        "btn_back": "Back",
        "btn_browse": "Browse...",
        "btn_finish": "Finish",
        "btn_cancel": "Cancel",
        "choose_lang": "Choose the installer and default application language:",
        "source_title": "Installation Source & Folder",
        "checking_gh": "Checking latest release on GitHub...",
        "gh_newer": "Newer version found on GitHub: v{ver} (recommended)",
        "gh_same": "Your installer package (v{ver}) is already up to date.",
        "gh_offline": "Offline or private repo — bundled offline package selected.",
        "src_offline": "Use bundled offline package (v{ver})",
        "src_online": "Download & install latest from GitHub ({ver})",
        "dest_label": "Install directory:",
        "chk_startup": "Launch Aizgere automatically at Windows startup",
        "chk_desktop": "Create a Desktop shortcut",
        "custom_title": "Default Appearance & Accessibility",
        "custom_note": "Saved as default presets for the first-run onboarding wizard.",
        "theme_label": "Default theme:",
        "chk_dyslexic": "Enable OpenDyslexic reading font",
        "extras_title": "Optional AI CLIs & Terms (GDPR)",
        "install_cli_hint": "Optionally install missing AI CLI providers alongside Aizgere:",
        "chk_agy": "Install Google Antigravity CLI (winget)",
        "chk_claude": "Install Claude Code CLI (npm)",
        "accept_terms": "I have read and accept the Terms of Use, non-commercial license and GDPR Privacy Policy",
        "installing": "Installing gently (low CPU/RAM usage)...",
        "done_msg": "Aizgere has been installed cleanly!",
        "chk_launch": "Launch Aizgere now (with welcome wizard)",
        "maint_header": "Repair, Update & Uninstall Assistant",
        "maint_desc": "Choose an action for your Aizgere installation:",
        "opt_repair": "Repair / Reinstall Aizgere (keeps user data & profiles)",
        "opt_update": "Update Aizgere to the latest GitHub release",
        "opt_uninst_keep": "Uninstall program only (keep AizgereData)",
        "opt_uninst_data": "Uninstall program AND delete user data (AizgereData)",
        "opt_uninst_all": "Uninstall everything + delete data + uninstall selected AI CLIs:",
        "chk_rm_agy": "Also uninstall Google Antigravity CLI",
        "chk_rm_claude": "Also uninstall Claude Code CLI",
        "btn_execute": "Run Action",
        "uninst_done": "Completed cleanly. Opening project page.",
        "reboot_title": "Restart System",
        "reboot_ask": "Would you like to restart your computer now to finalize cleanup?",
    },
}

_LANG_CHOICES = [
    ("fr", "Français (fr)"),
    ("en", "English (en)"),
    ("es", "Español (es)"),
    ("de", "Deutsch (de)"),
    ("it", "Italiano (it)"),
    ("pt", "Português (pt)"),
    ("nl", "Nederlands (nl)"),
    ("pl", "Polski (pl)"),
    ("ru", "Русский (ru)"),
    ("uk", "Українська (uk)"),
    ("ja", "日本語 (ja)"),
    ("ko", "한국어 (ko)"),
    ("zh", "中文 (zh)"),
    ("ar", "العربية (ar)"),
    ("tr", "Türkçe (tr)"),
    ("hi", "हिन्दी (hi)"),
]

_THEME_OPTIONS = [
    ("auto", "Automatique (Système) / System"),
    ("dark", "Sombre / Dark"),
    ("light", "Clair / Light"),
    ("ultra_dark", "Très Sombre / Ultra Dark (OLED)"),
    ("ultra_light", "Très Clair / Ultra Light"),
    ("nord_dark", "Nord Dark"),
    ("nord_light", "Nord Light"),
    ("aurora_dark", "Aurora Dark"),
    ("aurora_light", "Aurora Light"),
    ("ocean_dark", "Ocean Dark"),
    ("ocean_light", "Ocean Light"),
    ("sepia_light", "Sepia Light"),
    ("sepia_dark", "Sepia Dark"),
]


def _load_all_lang_choices() -> list[tuple[str, str]]:
    for lang_dir in (BASE_DIR / "assets" / "lang", Path(__file__).resolve().parent / "assets" / "lang"):
        if lang_dir.is_dir():
            items: list[tuple[str, str]] = []
            for fp in sorted(lang_dir.glob("*.json")):
                try:
                    data = json.loads(fp.read_text(encoding="utf-8", errors="ignore"))
                    code = str(data.get("code") or fp.stem)
                    native = str(data.get("native_name") or code.upper())
                    loc_name, loc_tag = _LOCALE_TAG_MAP.get(code, (native, code))
                    items.append((code, f"{loc_name} ({loc_tag})"))
                except Exception:
                    continue
            if items:
                items.sort(key=lambda x: (0 if x[0] == "fr" else (1 if x[0] == "en" else 2), x[1]))
                return items
    return [(c, f"{_LOCALE_TAG_MAP.get(c, (lbl, c))[0]} ({_LOCALE_TAG_MAP.get(c, (lbl, c))[1]})") for c, lbl in _LANG_CHOICES]


def _load_terms_text(lang: str = "fr") -> str:
    for tp in (BASE_DIR / "assets" / "terms_i18n.json", Path(__file__).resolve().parent / "assets" / "terms_i18n.json"):
        if tp.exists():
            try:
                data = json.loads(tp.read_text(encoding="utf-8", errors="ignore"))
                if lang in data:
                    return str(data[lang])
                if "en" in data:
                    return str(data["en"])
            except Exception:
                pass
    for candidate in (
        BASE_DIR / "CONDITIONS_UTILISATION_RGPD.md",
        Path(__file__).resolve().parents[1] / ".documentation" / "CONDITIONS_UTILISATION_RGPD.md",
    ):
        if candidate.exists():
            return candidate.read_text(encoding="utf-8", errors="replace")
    return (
        f"Aizgere v{APP_VERSION} — Pinou007 (contact@pinou007.fr)\n"
        "Open Source, zero data collection (GDPR). Commercial monetization prohibited without permission."
    )


def _create_shortcut(lnk_path: Path, target_exe: Path, icon_path: Path, work_dir: Path, args: str = "") -> None:
    lnk_path.parent.mkdir(parents=True, exist_ok=True)
    sq = lambda s: str(s).replace("'", "''")
    ps = (
        f"$s=(New-Object -COM WScript.Shell).CreateShortcut('{sq(lnk_path)}');"
        f"$s.TargetPath='{sq(target_exe)}';"
        f"$s.Arguments='{sq(args)}';"
        f"$s.WorkingDirectory='{sq(work_dir)}';"
        f"$s.IconLocation='{sq(icon_path)},0';"
        "$s.Save()"
    )
    flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=flags, check=False)


def _write_initial_config(dest_dir: Path, lang: str, theme: str, startup: bool, dyslexic: bool) -> None:
    cfg_dir = dest_dir / "AizgereData" / "config"
    cfg_file = cfg_dir / "config.toml"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    data: dict = {}
    if cfg_file.exists():
        try:
            with open(cfg_file, "rb") as fh:
                data = tomllib.load(fh)
        except Exception:
            data = {}
    gen = data.setdefault("general", {})
    gen["language"] = lang
    gen["theme"] = theme
    gen["launch_at_startup"] = bool(startup)
    gen["open_dyslexic"] = bool(dyslexic)
    gen["first_run_completed"] = False  # Always show Onboarding on fresh install!
    with open(cfg_file, "wb") as fh:
        tomli_w.dump(data, fh)


def _register_uninstall_entry(dest_dir: Path, uninst_exe: Path, size_kb: int) -> None:
    for root_hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.CreateKey(root_hive, UNINSTALL_REG_KEY) as k:
                winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
                winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
                winreg.SetValueEx(k, "Publisher", 0, winreg.REG_SZ, "Pinou007")
                winreg.SetValueEx(k, "InstallLocation", 0, winreg.REG_SZ, str(dest_dir))
                winreg.SetValueEx(k, "DisplayIcon", 0, winreg.REG_SZ, str(dest_dir / f"{APP_NAME}.exe"))
                winreg.SetValueEx(k, "UninstallString", 0, winreg.REG_SZ, f'"{uninst_exe}" --uninstall')
                winreg.SetValueEx(k, "ModifyPath", 0, winreg.REG_SZ, f'"{uninst_exe}" --repair')
                winreg.SetValueEx(k, "URLInfoAbout", 0, winreg.REG_SZ, FINISH_URL)
                winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, max(1024, int(size_kb)))
                winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 0)
                winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 0)
            return
        except PermissionError:
            continue


class _GitHubReleaseChecker(QThread):
    checked = pyqtSignal(bool, str, str)  # (newer_found, latest_ver, asset_url)

    def run(self) -> None:
        try:
            req = urllib.request.Request(
                f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
                headers={"User-Agent": f"{APP_NAME}-Setup/{APP_VERSION}"},
            )
            with urllib.request.urlopen(req, timeout=4.5) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
            tag = str(data.get("tag_name") or "").lstrip("vV")
            asset_url = ""
            for a in data.get("assets", []):
                name = str(a.get("name", "")).lower()
                if "portable" in name and name.endswith(".zip"):
                    asset_url = str(a.get("browser_download_url", ""))
                    break
            if tag and asset_url and _parse_ver(tag) > _parse_ver(APP_VERSION):
                self.checked.emit(True, tag, asset_url)
            else:
                self.checked.emit(False, tag or APP_VERSION, asset_url)
        except Exception:
            self.checked.emit(False, "", "")


class _InstallWorker(QThread):
    progress = pyqtSignal(int, str)
    finished_ok = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(
        self,
        dest_dir: Path,
        source_mode: str,
        online_url: str,
        lang: str,
        theme: str,
        startup: bool,
        dyslexic: bool,
        desktop_shortcut: bool,
        install_agy: bool,
        install_claude: bool,
    ) -> None:
        super().__init__()
        self.dest_dir = dest_dir
        self.source_mode = source_mode
        self.online_url = online_url
        self.lang = lang
        self.theme = theme
        self.startup = startup
        self.dyslexic = dyslexic
        self.desktop_shortcut = desktop_shortcut
        self.install_agy = install_agy
        self.install_claude = install_claude

    def run(self) -> None:
        try:
            # Lower worker process/thread CPU impact cleanly during install
            try:
                import ctypes
                ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00004000)
            except Exception:
                pass

            self.progress.emit(5, "Préparation du dossier cible...")
            self.dest_dir.mkdir(parents=True, exist_ok=True)
            payload = BASE_DIR / "Aizgere_payload.zip"

            if self.source_mode == "online" and self.online_url:
                dl_zip = self.dest_dir / "_download_pkg.zip"
                self.progress.emit(12, "Téléchargement depuis GitHub (faible bande passante)...")
                req = urllib.request.Request(self.online_url, headers={"User-Agent": f"{APP_NAME}-Setup"})
                with urllib.request.urlopen(req, timeout=30) as resp, open(dl_zip, "wb") as out_f:
                    total_b = int(resp.headers.get("Content-Length") or 0)
                    done_b = 0
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        out_f.write(chunk)
                        done_b += len(chunk)
                        if total_b > 0:
                            pct = 12 + int(28 * done_b / total_b)
                            self.progress.emit(pct, f"Téléchargement {done_b // 1048576} / {total_b // 1048576} Mo...")
                        time.sleep(0.004)  # Throttle gently so PC never lags
                payload = dl_zip

            if not payload.exists():
                raise FileNotFoundError(f"Archive d'installation introuvable : {payload}")

            self.progress.emit(42, "Extraction douce des composants Aizgere...")
            total_size_kb = 0
            with zipfile.ZipFile(payload, "r") as zf:
                members = zf.infolist()
                total = max(1, len(members))
                for idx, m in enumerate(members, 1):
                    zf.extract(m, self.dest_dir)
                    total_size_kb += max(1, m.file_size // 1024)
                    # Deliberate gentle throttle (8ms) so low-spec PCs never freeze or spike CPU/disk
                    time.sleep(0.008)
                    if idx % 10 == 0 or idx == total:
                        self.progress.emit(42 + int(36 * idx / total), f"Extraction ({idx}/{total})...")

            if self.source_mode == "online" and (self.dest_dir / "_download_pkg.zip").exists():
                (self.dest_dir / "_download_pkg.zip").unlink(missing_ok=True)

            self.progress.emit(80, "Écriture des paramètres & conservation de l'assistant de réparation...")
            _write_initial_config(self.dest_dir, self.lang, self.theme, self.startup, self.dyslexic)

            # Save a local copy of this Setup/Uninstaller inside the installed program for Repair/Uninstall
            uninst_exe = self.dest_dir / "Aizgere-Uninstall.exe"
            if getattr(sys, "frozen", False):
                self_exe = Path(sys.executable).resolve()
                if self_exe != uninst_exe:
                    shutil.copy2(self_exe, uninst_exe)
            elif not uninst_exe.exists():
                uninst_exe = self.dest_dir / f"{APP_NAME}.exe"

            flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
            if self.install_agy and not shutil.which("agy"):
                self.progress.emit(85, "Installation de Google Antigravity CLI...")
                subprocess.run(
                    ["winget", "install", "--id", "Google.Antigravity", "-e", "--accept-source-agreements", "--accept-package-agreements"],
                    creationflags=flags,
                    check=False,
                )
            if self.install_claude and not shutil.which("claude") and shutil.which("npm"):
                self.progress.emit(89, "Installation de Claude Code CLI...")
                subprocess.run(["npm", "install", "-g", "@anthropic-ai/claude-code"], creationflags=flags, shell=True, check=False)

            exe_path = self.dest_dir / f"{APP_NAME}.exe"
            icon_path = self.dest_dir / "_internal" / "assets" / "icon.ico"
            if not icon_path.exists():
                icon_path = exe_path

            self.progress.emit(93, "Création des raccourcis & enregistrement Windows...")
            start_menu = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
            if not os.access(start_menu, os.W_OK):
                start_menu = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
            _create_shortcut(start_menu / f"{APP_NAME}.lnk", exe_path, icon_path, self.dest_dir)
            _create_shortcut(start_menu / f"Désinstaller {APP_NAME}.lnk", uninst_exe, icon_path, self.dest_dir, args="--uninstall")

            if self.desktop_shortcut:
                _create_shortcut(Path.home() / "Desktop" / f"{APP_NAME}.lnk", exe_path, icon_path, self.dest_dir)

            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as k:
                    if self.startup:
                        winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, f'"{exe_path}"')
                    else:
                        try:
                            winreg.DeleteValue(k, APP_NAME)
                        except FileNotFoundError:
                            pass
            except Exception:
                pass

            _register_uninstall_entry(self.dest_dir, uninst_exe, total_size_kb)

            self.progress.emit(100, "Installation terminée !")
            self.finished_ok.emit(str(exe_path))
        except Exception as exc:
            self.failed.emit(str(exc))


class _MaintWorker(QThread):
    progress = pyqtSignal(int, str)
    done = pyqtSignal(bool, str)  # (was_uninstall, message)

    def __init__(
        self,
        install_dir: Path,
        mode: str,
        remove_agy: bool = False,
        remove_claude: bool = False,
    ) -> None:
        super().__init__()
        self.install_dir = install_dir
        self.mode = mode
        self.remove_agy = remove_agy
        self.remove_claude = remove_claude

    def run(self) -> None:
        try:
            flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
            # Stop running Aizgere instance cleanly first
            subprocess.run(["taskkill", "/F", "/IM", "Aizgere.exe"], creationflags=flags, check=False)
            time.sleep(0.5)

            if self.mode == "repair_wipe":
                payload = BASE_DIR / "Aizgere_payload.zip"
                if not payload.exists():
                    raise FileNotFoundError("Archive de réparation introuvable dans cette copie.")
                self.progress.emit(20, "Suppression des données locales (AizgereData)...")
                data_dir = self.install_dir / "AizgereData"
                if data_dir.exists():
                    shutil.rmtree(data_dir, ignore_errors=True)
                self.progress.emit(40, "Réinstallation complète des fichiers Aizgere...")
                with zipfile.ZipFile(payload, "r") as zf:
                    members = zf.infolist()
                    total = max(1, len(members))
                    for idx, m in enumerate(members, 1):
                        zf.extract(m, self.install_dir)
                        if idx % 20 == 0 or idx == total:
                            self.progress.emit(40 + int(55 * idx / total), f"Réinstallation ({idx}/{total})...")
                            time.sleep(0.002)
                self.progress.emit(100, "Réparation terminée.")
                self.done.emit(False, "Aizgere a été réinstallé proprement (données réinitialisées).")
                return

            if self.mode == "wipe_data":
                self.progress.emit(50, "Suppression de toutes les données locales (AizgereData)...")
                data_dir = self.install_dir / "AizgereData"
                if data_dir.exists():
                    shutil.rmtree(data_dir, ignore_errors=True)
                self.progress.emit(100, "Données supprimées.")
                self.done.emit(False, "Toutes les données locales d'Aizgere ont été supprimées.")
                return

            if self.mode == "reinstall_agy":
                self.progress.emit(25, "Suppression des données Antigravity et réinstallation...")
                agy_data = self.install_dir / "AizgereData" / "cli_tools" / "antigravity"
                if agy_data.exists():
                    shutil.rmtree(agy_data, ignore_errors=True)
                subprocess.run(["winget", "uninstall", "--id", "Google.Antigravity", "-e"], creationflags=flags, check=False)
                self.progress.emit(65, "Réinstallation de Google Antigravity CLI...")
                subprocess.run(["winget", "install", "--id", "Google.Antigravity", "-e", "--accept-source-agreements", "--accept-package-agreements"], creationflags=flags, check=False)
                self.progress.emit(100, "Antigravity réinstallé.")
                self.done.emit(False, "Google Antigravity CLI a été réinstallé proprement.")
                return

            if self.mode == "reinstall_claude":
                self.progress.emit(25, "Suppression des données Claude et réinstallation...")
                cl_data = self.install_dir / "AizgereData" / "cli_tools" / "claude"
                if cl_data.exists():
                    shutil.rmtree(cl_data, ignore_errors=True)
                if shutil.which("npm"):
                    subprocess.run(["npm", "uninstall", "-g", "@anthropic-ai/claude-code"], creationflags=flags, shell=True, check=False)
                    self.progress.emit(65, "Réinstallation de Claude Code CLI...")
                    subprocess.run(["npm", "install", "-g", "@anthropic-ai/claude-code"], creationflags=flags, shell=True, check=False)
                self.progress.emit(100, "Claude réinstallé.")
                self.done.emit(False, "Claude Code CLI a été réinstallé proprement.")
                return

            if self.mode == "update":
                req = urllib.request.Request(
                    f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
                    headers={"User-Agent": f"{APP_NAME}-Updater"},
                )
                self.progress.emit(20, "Recherche de mise à jour sur GitHub...")
                with urllib.request.urlopen(req, timeout=8) as r:
                    rel = json.loads(r.read().decode("utf-8", errors="ignore"))
                url = ""
                for a in rel.get("assets", []):
                    if "portable" in str(a.get("name", "")).lower() and str(a.get("name", "")).endswith(".zip"):
                        url = str(a["browser_download_url"])
                        break
                if not url:
                    self.done.emit(False, "Aucune mise à jour portable trouvée.")
                    return
                dl_zip = self.install_dir / "_update_pkg.zip"
                with urllib.request.urlopen(url, timeout=30) as resp, open(dl_zip, "wb") as out_f:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        out_f.write(chunk)
                        time.sleep(0.004)
                with zipfile.ZipFile(dl_zip, "r") as zf:
                    zf.extractall(self.install_dir)
                dl_zip.unlink(missing_ok=True)
                self.progress.emit(100, "Mise à jour terminée.")
                self.done.emit(False, "Aizgere a été mis à jour avec succès.")
                return

            # Uninstall modes: keep / delete_data / delete_all
            self.progress.emit(20, "Suppression des raccourcis et clés registre...")
            for sm in (
                Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
                Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
            ):
                for lnk in (sm / f"{APP_NAME}.lnk", sm / f"Désinstaller {APP_NAME}.lnk"):
                    if lnk.exists():
                        lnk.unlink(missing_ok=True)
            (Path.home() / "Desktop" / f"{APP_NAME}.lnk").unlink(missing_ok=True)

            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as k:
                    winreg.DeleteValue(k, APP_NAME)
            except Exception:
                pass
            for root_hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                for key_p in (UNINSTALL_REG_KEY, rf"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\{APP_NAME}"):
                    try:
                        winreg.DeleteKey(root_hive, key_p)
                    except Exception:
                        pass
            time.sleep(0.15)

            if self.mode == "uninst_all":
                if self.remove_agy:
                    self.progress.emit(45, "Désinstallation de Google Antigravity CLI...")
                    subprocess.run(["winget", "uninstall", "--id", "Google.Antigravity", "-e", "--silent"], creationflags=flags, check=False)
                if self.remove_claude and shutil.which("npm"):
                    self.progress.emit(60, "Désinstallation de Claude Code CLI...")
                    subprocess.run(["npm", "uninstall", "-g", "@anthropic-ai/claude-code"], creationflags=flags, shell=True, check=False)

            self.progress.emit(70, "Nettoyage complet des fichiers du programme...")
            delete_data = self.mode in ("uninst_data", "uninst_all")
            target_dirs = {self.install_dir}
            pf_dir = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / APP_NAME
            la_dir = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / APP_NAME
            for d in (pf_dir, la_dir):
                if d.exists():
                    target_dirs.add(d)
            for tdir in target_dirs:
                if not tdir.exists():
                    continue
                items = list(tdir.iterdir())
                total_it = max(1, len(items))
                for idx, item in enumerate(items, 1):
                    if item.name == "AizgereData" and not delete_data:
                        continue
                    if item.name == "Aizgere-Uninstall.exe":
                        continue
                    try:
                        if item.is_dir():
                            shutil.rmtree(item, ignore_errors=True)
                        else:
                            item.unlink(missing_ok=True)
                    except Exception:
                        pass
                    time.sleep(0.08)
                    self.progress.emit(70 + int(27 * idx / total_it), f"Suppression ({idx}/{total_it})...")
                self_exe = tdir / "Aizgere-Uninstall.exe"
                if self_exe.exists():
                    cmd = f'ping 127.0.0.1 -n 3 >nul & del /f /q "{self_exe}"'
                    if delete_data:
                        cmd += f' & rmdir /s /q "{tdir}"'
                    subprocess.Popen(["cmd", "/c", cmd], creationflags=flags)

            self.progress.emit(100, "Désinstallation terminée.")
            self.done.emit(True, "Aizgere a été désinstallé.")
        except Exception as exc:
            self.done.emit(False, f"Erreur : {exc}")


class InstallerWindow(QWidget):
    def __init__(self, maint_mode: str = "") -> None:
        super().__init__()
        self._lang = "fr"
        self._maint_mode = maint_mode
        self._online_url = ""
        self._online_ver = ""
        self._installed_exe = ""
        self.setFixedSize(740, 590)

        icon_p = BASE_DIR / "assets" / "icon.ico"
        if not icon_p.exists():
            icon_p = Path(__file__).resolve().parent / "assets" / "icon.ico"
        self._icon_path = icon_p if icon_p.exists() else None
        if self._icon_path:
            self.setWindowIcon(QIcon(str(self._icon_path)))

        self.setStyleSheet(
            """
            QWidget { background-color: #0F0F12; color: #FAFAFA; font-family: "Segoe UI", sans-serif; font-size: 13px; }
            QFrame#card { background-color: #18181D; border: 1px solid #2A2A34; border-radius: 12px; }
            QTextBrowser, QPlainTextEdit, QLineEdit, QComboBox {
                background-color: #141418; color: #FAFAFA; border: 1px solid #2C2C36; border-radius: 8px; padding: 8px 12px;
            }
            QScrollBar:vertical { background: #141418; width: 8px; border-radius: 4px; }
            QScrollBar::handle:vertical { background: #363642; border-radius: 4px; min-height: 24px; }
            QScrollBar::handle:vertical:hover { background: #F97316; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
            QCheckBox, QRadioButton { spacing: 9px; color: #FAFAFA; background: transparent; }
            QCheckBox::indicator { width: 17px; height: 17px; border-radius: 5px; border: 1.5px solid #A1A1AA; background-color: #18181D; }
            QCheckBox::indicator:hover { border-color: #F97316; }
            QCheckBox::indicator:checked { border: 1.5px solid #F97316; background-color: #F97316; }
            QRadioButton::indicator { width: 17px; height: 17px; border-radius: 8px; border: 1.5px solid #A1A1AA; background-color: #18181D; }
            QRadioButton::indicator:hover { border-color: #F97316; }
            QRadioButton::indicator:checked { border: 4px solid #F97316; background-color: #FFFFFF; }
            QPushButton { background-color: #222229; color: #FAFAFA; border: 1px solid #32323C; border-radius: 8px; padding: 9px 18px; font-weight: 600; }
            QPushButton:hover { border-color: #F97316; background-color: #282830; }
            QPushButton#primary { background-color: #F97316; border-color: #F97316; color: #FFFFFF; font-size: 14px; }
            QPushButton#primary:hover { background-color: #EA580C; }
            QPushButton:disabled { opacity: 0.45; }
            QProgressBar { background-color: #18181D; border: 1px solid #2A2A34; border-radius: 7px; height: 14px; text-align: center; }
            QProgressBar::chunk { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F97316, stop:1 #FB923C); border-radius: 6px; }
            """
        )

        self.stack = QStackedWidget()
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 22)
        root.addWidget(self.stack)

        if self._maint_mode:
            self._build_maintenance_ui()
        else:
            self._build_installer_ui()
            self._retranslate()
            QTimer.singleShot(200, self._start_gh_check_async)

    def _start_gh_check_async(self) -> None:
        self._gh_checker = _GitHubReleaseChecker()
        self._gh_checker.checked.connect(self._on_gh_checked)
        self._gh_checker.start()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._icon_path and sys.platform == "win32":
            try:
                import ctypes
                hwnd = int(self.winId())
                h_big = ctypes.windll.user32.LoadImageW(0, str(self._icon_path), 1, 32, 32, 0x0010)
                h_sm = ctypes.windll.user32.LoadImageW(0, str(self._icon_path), 1, 16, 16, 0x0010)
                if h_big:
                    ctypes.windll.user32.SendMessageW(hwnd, 0x0080, 1, h_big)
                if h_sm:
                    ctypes.windll.user32.SendMessageW(hwnd, 0x0080, 0, h_sm)
            except Exception:
                pass

    def _tr(self, key: str, **kw) -> str:
        d = _I18N.get(self._lang, _I18N["en"])
        txt = d.get(key, _I18N["en"].get(key, key))
        return txt.format(**kw) if kw else txt

    def _build_installer_ui(self) -> None:
        logo_p = BASE_DIR / "assets" / "icon.png"
        if not logo_p.exists():
            logo_p = Path(__file__).resolve().parent / "assets" / "icon.png"

        # Page 0: Splash Welcome (Big Logo + Name + Install Button)
        p0 = QWidget()
        l0 = QVBoxLayout(p0)
        l0.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l0.setSpacing(14)
        big_logo = QLabel()
        big_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if logo_p.exists():
            big_logo.setPixmap(QPixmap(str(logo_p)).scaled(112, 112, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        l0.addWidget(big_logo)
        self.lbl_splash_title = QLabel(f"<b style='font-size:28px;'>{APP_NAME}</b> <span style='color:#F97316;'>v{APP_VERSION}</span>")
        self.lbl_splash_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l0.addWidget(self.lbl_splash_title)
        self.lbl_splash_tag = QLabel()
        self.lbl_splash_tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_splash_tag.setStyleSheet("color:#A1A1AA; font-size: 14px;")
        l0.addWidget(self.lbl_splash_tag)
        l0.addSpacing(12)
        self.btn_splash_install = QPushButton()
        self.btn_splash_install.setObjectName("primary")
        self.btn_splash_install.setFixedWidth(220)
        self.btn_splash_install.clicked.connect(lambda: self.stack.setCurrentIndex(1))
        l0.addWidget(self.btn_splash_install, alignment=Qt.AlignmentFlag.AlignCenter)
        self.stack.addWidget(p0)

        # Page 1: Language Choice
        p1 = QWidget()
        l1 = QVBoxLayout(p1)
        l1.addStretch()
        self.lbl_lang_hdr = QLabel()
        self.lbl_lang_hdr.setStyleSheet("font-size:16px; font-weight:700;")
        self.lbl_lang_hdr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l1.addWidget(self.lbl_lang_hdr)
        self.cmb_lang = QComboBox()
        self.cmb_lang.setFixedWidth(340)
        for code, lbl in _load_all_lang_choices():
            self.cmb_lang.addItem(lbl, code)
        self.cmb_lang.currentIndexChanged.connect(self._on_lang_changed)
        l1.addWidget(self.cmb_lang, alignment=Qt.AlignmentFlag.AlignCenter)
        l1.addStretch()
        r1 = QHBoxLayout()
        self.btn_back_1 = QPushButton()
        self.btn_back_1.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        r1.addWidget(self.btn_back_1)
        r1.addStretch()
        self.btn_next_1 = QPushButton()
        self.btn_next_1.setObjectName("primary")
        self.btn_next_1.clicked.connect(lambda: self.stack.setCurrentIndex(2))
        r1.addWidget(self.btn_next_1)
        l1.addLayout(r1)
        self.stack.addWidget(p1)

        # Page 2: Path + Startup + Discreet Source
        p2 = QWidget()
        l2 = QVBoxLayout(p2)
        l2.setSpacing(12)
        self.lbl_src_title = QLabel()
        self.lbl_src_title.setStyleSheet("font-size:16px; font-weight:700;")
        l2.addWidget(self.lbl_src_title)

        self.lbl_dest = QLabel()
        l2.addWidget(self.lbl_dest)
        prow = QHBoxLayout()
        default_dir = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / APP_NAME
        self.txt_dir = QLineEdit(str(default_dir))
        prow.addWidget(self.txt_dir, 1)
        self.btn_browse = QPushButton()
        self.btn_browse.clicked.connect(self._browse)
        prow.addWidget(self.btn_browse)
        l2.addLayout(prow)

        self.chk_startup = _AndroidToggle("", checked=True)
        l2.addWidget(self.chk_startup)
        self.chk_desktop = _AndroidToggle("", checked=True)
        l2.addWidget(self.chk_desktop)

        # Discreet installation source card
        src_card = QFrame()
        src_card.setObjectName("card")
        sc_l = QVBoxLayout(src_card)
        sc_l.setContentsMargins(12, 8, 12, 8)
        sc_l.setSpacing(4)
        self.lbl_gh_status = QLabel()
        self.lbl_gh_status.setStyleSheet("color:#A1A1AA; font-size:11px;")
        sc_l.addWidget(self.lbl_gh_status)
        srow = QHBoxLayout()
        self.rad_offline = QRadioButton()
        self.rad_online = QRadioButton()
        self.rad_offline.setStyleSheet("font-size:11px; color:#A1A1AA;")
        self.rad_online.setStyleSheet("font-size:11px; color:#A1A1AA;")
        self.rad_offline.setChecked(True)
        self.rad_online.setEnabled(False)
        srow.addWidget(self.rad_offline)
        srow.addWidget(self.rad_online)
        srow.addStretch()
        sc_l.addLayout(srow)
        l2.addWidget(src_card)
        l2.addStretch()
        r2 = QHBoxLayout()
        self.btn_back_2 = QPushButton()
        self.btn_back_2.clicked.connect(lambda: self.stack.setCurrentIndex(1))
        r2.addWidget(self.btn_back_2)
        r2.addStretch()
        self.btn_next_2 = QPushButton()
        self.btn_next_2.setObjectName("primary")
        self.btn_next_2.clicked.connect(lambda: self.stack.setCurrentIndex(3))
        r2.addWidget(self.btn_next_2)
        l2.addLayout(r2)
        self.stack.addWidget(p2)

        # Page 3: Formal French Legal & GDPR Terms
        p3 = QWidget()
        l3 = QVBoxLayout(p3)
        l3.setSpacing(10)
        self.lbl_extras = QLabel()
        self.lbl_extras.setStyleSheet("font-size:16px; font-weight:700;")
        l3.addWidget(self.lbl_extras)

        self.terms_browser = QTextBrowser()
        self.terms_browser.setOpenExternalLinks(True)
        self.terms_browser.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
            | Qt.TextInteractionFlag.LinksAccessibleByMouse
        )
        self.terms_browser.setMarkdown(_load_terms_text(self._lang))
        l3.addWidget(self.terms_browser, 1)

        self.chk_accept = QCheckBox()
        l3.addWidget(self.chk_accept)
        r3 = QHBoxLayout()
        self.btn_back_3 = QPushButton()
        self.btn_back_3.clicked.connect(lambda: self.stack.setCurrentIndex(2))
        r3.addWidget(self.btn_back_3)
        r3.addStretch()
        self.btn_go_install = QPushButton()
        self.btn_go_install.setObjectName("primary")
        self.btn_go_install.setEnabled(False)
        self.btn_go_install.setCursor(Qt.CursorShape.ForbiddenCursor)
        self.btn_go_install.clicked.connect(self._start_install)
        self.chk_accept.toggled.connect(
            lambda v: (
                self.btn_go_install.setEnabled(v),
                self.btn_go_install.setCursor(
                    Qt.CursorShape.PointingHandCursor if v else Qt.CursorShape.ForbiddenCursor
                ),
            )
        )
        r3.addWidget(self.btn_go_install)
        l3.addLayout(r3)
        self.stack.addWidget(p3)

        # Page 4: Fluid Download / Extract Animation
        p4 = QWidget()
        l4 = QVBoxLayout(p4)
        l4.addStretch()
        self.lbl_inst_status = QLabel()
        l4.addWidget(self.lbl_inst_status)
        self.prog = QProgressBar()
        l4.addWidget(self.prog)
        self.chk_launch = QCheckBox()
        self.chk_launch.setChecked(True)
        self.chk_launch.hide()
        l4.addWidget(self.chk_launch)
        l4.addStretch()
        r4 = QHBoxLayout()
        r4.addStretch()
        self.btn_finish = QPushButton()
        self.btn_finish.setObjectName("primary")
        self.btn_finish.hide()
        self.btn_finish.clicked.connect(self._finish)
        r4.addWidget(self.btn_finish)
        l4.addLayout(r4)
        self.stack.addWidget(p4)

    def _on_lang_changed(self) -> None:
        self._lang = self.cmb_lang.currentData() or "en"
        if hasattr(self, "terms_browser"):
            self.terms_browser.setMarkdown(_load_terms_text(self._lang))
        self._retranslate()

    def _retranslate(self) -> None:
        self.setWindowTitle(self._tr("win_title"))
        self.lbl_splash_tag.setText(self._tr("tagline"))
        self.btn_splash_install.setText(self._tr("btn_install"))
        self.lbl_lang_hdr.setText(self._tr("choose_lang"))
        self.btn_back_1.setText(self._tr("btn_back"))
        self.btn_next_1.setText(self._tr("btn_next"))
        self.lbl_src_title.setText(self._tr("source_title"))
        self.lbl_gh_status.setText(self._tr("checking_gh") if not self._online_ver else self._tr("gh_newer" if self.rad_online.isEnabled() and _parse_ver(self._online_ver) > _parse_ver(APP_VERSION) else "gh_same", ver=self._online_ver))
        self.rad_offline.setText(self._tr("src_offline", ver=APP_VERSION))
        self.rad_online.setText(self._tr("src_online", ver=self._online_ver or "latest"))
        self.lbl_dest.setText(self._tr("dest_label"))
        self.btn_browse.setText(self._tr("btn_browse"))
        self.chk_startup.setText(self._tr("chk_startup"))
        self.chk_desktop.setText(self._tr("chk_desktop"))
        self.btn_back_2.setText(self._tr("btn_back"))
        self.btn_next_2.setText(self._tr("btn_next"))
        self.lbl_extras.setText(self._tr("extras_title"))
        self.chk_accept.setText(self._tr("accept_terms"))
        self.btn_back_3.setText(self._tr("btn_back"))
        self.btn_go_install.setText(self._tr("btn_install"))
        self.lbl_inst_status.setText(self._tr("installing"))
        self.chk_launch.setText(self._tr("chk_launch"))
        self.btn_finish.setText(self._tr("btn_finish"))

    def _on_gh_checked(self, newer: bool, ver: str, url: str) -> None:
        self._online_ver = ver
        self._online_url = url
        if url:
            self.rad_online.setEnabled(True)
        if newer:
            self.rad_online.setChecked(True)
            self.lbl_gh_status.setText(self._tr("gh_newer", ver=ver))
        elif ver:
            self.lbl_gh_status.setText(self._tr("gh_same", ver=ver))
        else:
            self.lbl_gh_status.setText(self._tr("gh_offline"))
        self.rad_online.setText(self._tr("src_online", ver=ver or "latest"))

    def _browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, self._tr("dest_label"), self.txt_dir.text())
        if chosen:
            p = Path(chosen)
            if p.name.lower() != APP_NAME.lower():
                p = p / APP_NAME
            self.txt_dir.setText(str(p))

    def _start_install(self) -> None:
        dest = Path(self.txt_dir.text().strip())
        self.stack.setCurrentIndex(4)
        self._worker = _InstallWorker(
            dest_dir=dest,
            source_mode="online" if self.rad_online.isChecked() else "offline",
            online_url=self._online_url,
            lang=self._lang,
            theme="auto",
            startup=self.chk_startup.isChecked(),
            dyslexic=False,
            desktop_shortcut=self.chk_desktop.isChecked(),
            install_agy=False,
            install_claude=False,
        )
        self._worker.progress.connect(lambda pct, msg: (self.prog.setValue(pct), self.lbl_inst_status.setText(msg)))
        self._worker.finished_ok.connect(self._on_installed)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _on_installed(self, exe_path: str) -> None:
        self._installed_exe = exe_path
        self.lbl_inst_status.setText(self._tr("done_msg"))
        self.chk_launch.show()
        self.btn_finish.show()
        try:
            webbrowser.open(THANKS_URL)
        except Exception:
            pass

    def _on_failed(self, err: str) -> None:
        QMessageBox.critical(self, APP_NAME, err)
        self.stack.setCurrentIndex(2)

    def _finish(self) -> None:
        if self.chk_launch.isChecked() and self._installed_exe:
            subprocess.Popen([self._installed_exe, "--show"], cwd=str(Path(self._installed_exe).parent))
        QApplication.quit()

    # ------------------------------------------------------------------
    # Maintenance / Repair / Update / Uninstaller Assistant
    # ------------------------------------------------------------------

    def _build_maintenance_ui(self) -> None:
        from PyQt6.QtCore import QByteArray
        from PyQt6.QtGui import QPainter
        from PyQt6.QtSvg import QSvgRenderer

        self.setWindowTitle(self._tr("maint_title"))
        self._maint_action = "uninstall"

        def _picto(svg_body: str, color: str = "#F97316", sz: int = 28) -> QIcon:
            svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{svg_body}</svg>'
            ren = QSvgRenderer(QByteArray(svg.encode("utf-8")))
            pm = QPixmap(sz, sz)
            pm.fill(Qt.GlobalColor.transparent)
            pt = QPainter(pm)
            ren.render(pt)
            pt.end()
            return QIcon(pm)

        # Maint Page 0: 3 Sleek Clickable Section Cards with Pictograms
        m0 = QWidget()
        l0 = QVBoxLayout(m0)
        l0.setSpacing(12)
        l0.addWidget(QLabel(f"<b style='font-size:19px;'>{self._tr('maint_header')}</b>"))
        desc0 = QLabel(self._tr("maint_desc"))
        desc0.setStyleSheet("color:#A1A1AA;")
        l0.addWidget(desc0)
        l0.addSpacing(6)

        cards_cfg = [
            (
                "repair",
                "Réparer / Réinstaller",
                "Supprimer les données, réinstaller Aizgere, Antigravity CLI ou Claude Code.",
                '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>',
            ),
            (
                "update",
                "Mettre à jour",
                "Télécharger et installer la dernière version disponible sur GitHub.",
                '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
            ),
            (
                "uninstall",
                "Désinstaller Aizgere",
                "Supprimer le programme proprement (avec choix pour vos données et CLI).",
                '<polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
            ),
        ]
        for key, title, sub, svg_path in cards_cfg:
            btn = QPushButton(f"  {title}\n  {sub}")
            btn.setIcon(_picto(svg_path))
            btn.setIconSize(btn.iconSize() * 1.4 if not btn.iconSize().isEmpty() else QPixmap(26, 26).size())
            btn.setMinimumHeight(76)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(
                "QPushButton { text-align: left; padding: 14px 18px; background-color: #18181D; border: 1px solid #2A2A34; border-radius: 12px; font-size: 13px; }"
                "QPushButton:hover { border-color: #F97316; background-color: #1E1E26; }"
            )
            btn.clicked.connect(lambda _=False, k=key: self._enter_maint_step2(k))
            l0.addWidget(btn)
        l0.addStretch()
        self.stack.addWidget(m0)

        # Maint Page 1: Sub-options + Execute
        m1 = QWidget()
        l1 = QVBoxLayout(m1)
        l1.setSpacing(12)
        self.lbl_m1_title = QLabel()
        self.lbl_m1_title.setStyleSheet("font-size: 17px; font-weight: 700;")
        l1.addWidget(self.lbl_m1_title)

        self.repair_card = QFrame()
        self.repair_card.setObjectName("card")
        rc_l = QVBoxLayout(self.repair_card)
        rc_l.setContentsMargins(16, 12, 16, 12)
        rc_l.setSpacing(8)
        self.rep_grp = QButtonGroup(self)
        self.r_reinstall_wipe = QRadioButton("Réinstaller Aizgere (supprimer les données locales)")
        self.r_wipe_only = QRadioButton("Supprimer uniquement toutes les données (AizgereData)")
        self.r_reinstall_agy = QRadioButton("Réinstaller Google Antigravity CLI (supprimer ses données)")
        self.r_reinstall_claude = QRadioButton("Réinstaller Claude Code CLI (supprimer ses données)")
        self.r_reinstall_wipe.setChecked(True)
        for idx, rb in enumerate((self.r_reinstall_wipe, self.r_wipe_only, self.r_reinstall_agy, self.r_reinstall_claude)):
            self.rep_grp.addButton(rb, idx)
            rc_l.addWidget(rb)
        l1.addWidget(self.repair_card)

        self.uninst_card = QFrame()
        self.uninst_card.setObjectName("card")
        uc_l = QVBoxLayout(self.uninst_card)
        uc_l.setContentsMargins(16, 12, 16, 12)
        uc_l.setSpacing(8)
        self.chk_keep_data = _AndroidToggle("Conserver mes données locales (AizgereData)", checked=True)
        self.chk_rm_agy = _AndroidToggle(self._tr("chk_rm_agy"), checked=False)
        self.chk_rm_claude = _AndroidToggle(self._tr("chk_rm_claude"), checked=False)
        uc_l.addWidget(self.chk_keep_data)
        uc_l.addWidget(self.chk_rm_agy)
        uc_l.addWidget(self.chk_rm_claude)
        l1.addWidget(self.uninst_card)

        self.update_card = QFrame()
        self.update_card.setObjectName("card")
        up_l = QVBoxLayout(self.update_card)
        up_l.setContentsMargins(16, 14, 16, 14)
        up_l.addWidget(QLabel("Télécharger et appliquer la dernière version GitHub d'Aizgere sans perdre vos paramètres."))
        l1.addWidget(self.update_card)

        self.m_status = QLabel("")
        self.m_prog = QProgressBar()
        l1.addWidget(self.m_status)
        l1.addWidget(self.m_prog)
        l1.addStretch()

        brow = QHBoxLayout()
        self.btn_m_back = QPushButton(self._tr("btn_back"))
        self.btn_m_back.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        brow.addWidget(self.btn_m_back)
        brow.addStretch()
        self.btn_exec = QPushButton(self._tr("btn_execute"))
        self.btn_exec.setObjectName("primary")
        self.btn_exec.clicked.connect(self._run_maintenance)
        brow.addWidget(self.btn_exec)
        l1.addLayout(brow)
        self.stack.addWidget(m1)

    def _enter_maint_step2(self, action_key: str) -> None:
        self._maint_action = action_key
        titles = {
            "repair": "Options de réparation",
            "update": "Mise à jour d'Aizgere",
            "uninstall": "Options de désinstallation",
        }
        self.lbl_m1_title.setText(titles.get(action_key, ""))
        self.repair_card.setVisible(action_key == "repair")
        self.uninst_card.setVisible(action_key == "uninstall")
        self.update_card.setVisible(action_key == "update")
        self.stack.setCurrentIndex(1)

    def _run_maintenance(self) -> None:
        install_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / APP_NAME
        if self._maint_action == "repair":
            if self.r_wipe_only.isChecked():
                mode = "wipe_data"
            elif self.r_reinstall_agy.isChecked():
                mode = "reinstall_agy"
            elif self.r_reinstall_claude.isChecked():
                mode = "reinstall_claude"
            else:
                mode = "repair_wipe"
        elif self._maint_action == "update":
            mode = "update"
        else:
            if self.chk_rm_agy.isChecked() or self.chk_rm_claude.isChecked():
                mode = "uninst_all"
            elif not self.chk_keep_data.isChecked():
                mode = "uninst_data"
            else:
                mode = "uninst_keep"

        self.btn_exec.setEnabled(False)
        self.btn_m_back.setEnabled(False)
        self._mworker = _MaintWorker(install_dir, mode, self.chk_rm_agy.isChecked(), self.chk_rm_claude.isChecked())
        self._mworker.progress.connect(lambda pct, msg: (self.m_prog.setValue(pct), self.m_status.setText(msg)))
        self._mworker.done.connect(self._on_maint_done)
        self._mworker.start()

    def _on_maint_done(self, was_uninst: bool, msg: str) -> None:
        self.btn_exec.setEnabled(True)
        QMessageBox.information(self, APP_NAME, msg)
        if was_uninst:
            try:
                webbrowser.open(GOODBYE_URL)
            except Exception:
                pass
            res = QMessageBox.question(
                self,
                self._tr("reboot_title"),
                self._tr("reboot_ask"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if res == QMessageBox.StandardButton.Yes:
                subprocess.Popen(["shutdown", "/r", "/t", "5"])
        QApplication.quit()


def _run_silent_install(args: list[str]) -> int:
    """Headless scripted install helper (--silent --dir <path> --lang fr --theme auto)."""
    dest = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / APP_NAME
    lang = "fr"
    theme = "auto"
    for i, a in enumerate(args):
        if a == "--dir" and i + 1 < len(args):
            dest = Path(args[i + 1])
        elif a == "--lang" and i + 1 < len(args):
            lang = args[i + 1]
        elif a == "--theme" and i + 1 < len(args):
            theme = args[i + 1]

    payload = BASE_DIR / "Aizgere_payload.zip"
    if not payload.exists():
        alt = Path(__file__).resolve().parents[1] / "build" / "Aizgere_payload.zip"
        if alt.exists():
            payload = alt
    if not payload.exists():
        print("Payload not found:", payload)
        return 1
    dest.mkdir(parents=True, exist_ok=True)
    size_kb = 0
    with zipfile.ZipFile(payload, "r") as zf:
        for m in zf.infolist():
            zf.extract(m, dest)
            size_kb += max(1, m.file_size // 1024)
    _write_initial_config(dest, lang, theme, True, False)
    uninst_exe = dest / "Aizgere-Uninstall.exe"
    setup_copy = dest / "Aizgere-Setup.exe"
    if getattr(sys, "frozen", False):
        shutil.copy2(Path(sys.executable).resolve(), uninst_exe)
        shutil.copy2(Path(sys.executable).resolve(), setup_copy)
    else:
        built_setup = Path(__file__).resolve().parents[1] / "dist" / "windows" / f"{APP_NAME}-Setup-{APP_VERSION}.exe"
        if built_setup.exists():
            shutil.copy2(built_setup, uninst_exe)
            shutil.copy2(built_setup, setup_copy)
    exe_path = dest / f"{APP_NAME}.exe"
    ico = dest / "_internal" / "assets" / "icon.ico"
    start_menu = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    target_maint = uninst_exe if uninst_exe.exists() else exe_path
    _create_shortcut(start_menu / f"{APP_NAME}.lnk", exe_path, ico, dest)
    _create_shortcut(start_menu / f"Désinstaller {APP_NAME}.lnk", target_maint, ico, dest, args="--uninstall")
    _create_shortcut(Path.home() / "Desktop" / f"{APP_NAME}.lnk", exe_path, ico, dest)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, f'"{exe_path}"')
    except Exception:
        pass
    _register_uninstall_entry(dest, target_maint, size_kb)
    print("SILENT_INSTALL_OK:", exe_path)
    return 0


def _detect_existing_install() -> bool:
    for root_hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(root_hive, UNINSTALL_REG_KEY) as k:
                loc, _ = winreg.QueryValueEx(k, "InstallLocation")
                if loc and (Path(loc) / f"{APP_NAME}.exe").is_file():
                    return True
        except Exception:
            pass
    return False


if __name__ == "__main__":
    if "--silent" in sys.argv:
        sys.exit(_run_silent_install(sys.argv[1:]))

    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Pinou007.Aizgere.Setup.2.2")
        except Exception:
            pass

    app = QApplication(sys.argv)
    ico_app = BASE_DIR / "assets" / "icon.ico"
    if not ico_app.exists():
        ico_app = Path(__file__).resolve().parent / "assets" / "icon.ico"
    if ico_app.exists():
        app.setWindowIcon(QIcon(str(ico_app)))
    exe_name = Path(sys.argv[0]).name.lower()
    maint = ""
    if "--uninstall" in sys.argv or "uninstall" in exe_name:
        maint = "uninstall"
    elif "--repair" in sys.argv:
        maint = "repair"
    elif "--install" not in sys.argv and _detect_existing_install():
        maint = "uninstall"
    w = InstallerWindow(maint_mode=maint)
    w.show()
    sys.exit(app.exec())
