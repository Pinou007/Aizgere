"""
Aizgere v2.0.0 — Native Windows Setup Installer (PyQt6)
- Step 1: Full Terms of Use, AI Liability & GDPR (RGPD) acceptance
- Step 2: Custom install directory (default: C:\\Program Files\\Aizgere) + Windows Startup option
- Step 3: Extracts embedded Aizgere bundle, creates Start Menu / Desktop shortcuts with icon.ico,
          registers autostart if enabled, and opens http://l.pinou007.fr/Aizgere on completion.
"""

from __future__ import annotations

import ctypes
import os
import shutil
import sys
import webbrowser
import winreg
import zipfile
from pathlib import Path

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

APP_NAME = "Aizgere"
APP_VERSION = "2.0.0"
FINISH_URL = "http://l.pinou007.fr/Aizgere"
BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def _load_terms_text() -> str:
    for candidate in (
        BASE_DIR / "CONDITIONS_UTILISATION_RGPD.md",
        Path(__file__).resolve().parents[1] / ".documentation" / "CONDITIONS_UTILISATION_RGPD.md",
    ):
        if candidate.exists():
            return candidate.read_text(encoding="utf-8", errors="replace")
    return (
        "Aizgere v2.0.0 — Pinou007 (contact@pinou007.fr)\n\n"
        "1. Aucune donnee collectee par Aizgere (RGPD).\n"
        "2. Open source gratuit avec mention obligatoire; commercialisation interdite sans accord (contact@pinou007.fr).\n"
        "3. L'IA tierce (Antigravity, Claude) peut executer des actions sur votre PC : ne partagez jamais de donnees sensibles."
    )


def _create_shortcut(lnk_path: Path, target_exe: Path, icon_path: Path, work_dir: Path) -> None:
    lnk_path.parent.mkdir(parents=True, exist_ok=True)
    ps = (
        f"$s=(New-Object -COM WScript.Shell).CreateShortcut('{str(lnk_path).replace(chr(39), chr(39)*2)}');"
        f"$s.TargetPath='{str(target_exe).replace(chr(39), chr(39)*2)}';"
        f"$s.WorkingDirectory='{str(work_dir).replace(chr(39), chr(39)*2)}';"
        f"$s.IconLocation='{str(icon_path).replace(chr(39), chr(39)*2)},0';"
        "$s.Save()"
    )
    import subprocess
    flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=flags, check=False)


class _InstallWorker(QThread):
    progress = pyqtSignal(int, str)
    finished_ok = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, payload_zip: Path, dest_dir: Path, startup: bool, desktop_shortcut: bool) -> None:
        super().__init__()
        self.payload_zip = payload_zip
        self.dest_dir = dest_dir
        self.startup = startup
        self.desktop_shortcut = desktop_shortcut

    def run(self) -> None:
        try:
            self.progress.emit(10, "Préparation du dossier d'installation...")
            self.dest_dir.mkdir(parents=True, exist_ok=True)

            self.progress.emit(25, "Extraction des fichiers Aizgere...")
            with zipfile.ZipFile(self.payload_zip, "r") as zf:
                members = zf.infolist()
                total = max(1, len(members))
                for idx, m in enumerate(members, 1):
                    zf.extract(m, self.dest_dir)
                    if idx % 20 == 0 or idx == total:
                        self.progress.emit(25 + int(60 * idx / total), f"Extraction ({idx}/{total})...")

            exe_path = self.dest_dir / "Aizgere.exe"
            icon_path = self.dest_dir / "_internal" / "assets" / "icon.ico"
            if not icon_path.exists():
                icon_path = exe_path

            self.progress.emit(90, "Création des raccourcis Menu Démarrer & Bureau...")
            start_menu = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
            if not os.access(start_menu, os.W_OK):
                start_menu = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
            _create_shortcut(start_menu / f"{APP_NAME}.lnk", exe_path, icon_path, self.dest_dir)

            if self.desktop_shortcut:
                desktop = Path.home() / "Desktop"
                _create_shortcut(desktop / f"{APP_NAME}.lnk", exe_path, icon_path, self.dest_dir)

            if self.startup:
                with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    r"Software\Microsoft\Windows\CurrentVersion\Run",
                    0,
                    winreg.KEY_SET_VALUE,
                ) as key:
                    winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, f'"{exe_path}"')

            self.progress.emit(100, "Installation terminée avec succès !")
            self.finished_ok.emit(str(exe_path))
        except PermissionError:
            self.failed.emit(
                "Droits administrateur requis pour écrire dans ce dossier.\n"
                "Choisissez un dossier utilisateur (ex: AppData\\Local\\Programs\\Aizgere) ou relancez l'installateur en Administrateur."
            )
        except Exception as exc:
            self.failed.emit(str(exc))


class InstallerWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"Installation de {APP_NAME} v{APP_VERSION}")
        self.setFixedSize(640, 500)
        icon_p = BASE_DIR / "assets" / "icon.ico"
        if not icon_p.exists():
            icon_p = Path(__file__).resolve().parent / "assets" / "icon.ico"
        if icon_p.exists():
            self.setWindowIcon(QIcon(str(icon_p)))

        self.setStyleSheet(
            """
            QWidget { background-color: #121214; color: #FAFAFA; font-family: "Segoe UI", sans-serif; font-size: 13px; }
            QPlainTextEdit, QLineEdit { background-color: #1C1C20; border: 1px solid #2E2E34; border-radius: 6px; padding: 8px; }
            QPushButton { background-color: #26262B; border: 1px solid #36363E; border-radius: 5px; padding: 7px 14px; font-weight: 600; }
            QPushButton:hover { border-color: #F97316; }
            QPushButton#primary { background-color: #F97316; border-color: #F97316; color: #FFFFFF; }
            QPushButton#primary:hover { background-color: #EA580C; }
            QPushButton:disabled { opacity: 0.45; }
            QProgressBar { background-color: #1C1C20; border: 1px solid #2E2E34; border-radius: 5px; height: 14px; text-align: center; }
            QProgressBar::chunk { background-color: #F97316; border-radius: 4px; }
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        hdr = QHBoxLayout()
        logo = QLabel()
        png_p = BASE_DIR / "assets" / "icon.png"
        if not png_p.exists():
            png_p = Path(__file__).resolve().parent / "assets" / "icon.png"
        if png_p.exists():
            logo.setPixmap(QPixmap(str(png_p)).scaled(38, 38, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        hdr.addWidget(logo)
        title = QLabel(f"<b style='font-size:18px;'>{APP_NAME}</b> <span style='color:#A1A1AA;'>v{APP_VERSION} — Assistant d'installation</span>")
        hdr.addWidget(title, 1)
        root.addLayout(hdr)

        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)

        # Page 0: Terms & GDPR
        p0 = QWidget()
        l0 = QVBoxLayout(p0)
        l0.addWidget(QLabel("<b>Conditions d'utilisation, Avertissements IA et Politique RGPD</b>"))
        terms = QPlainTextEdit(_load_terms_text())
        terms.setReadOnly(True)
        l0.addWidget(terms, 1)
        self.chk_accept = QCheckBox("J'ai lu et j'accepte les Conditions d'utilisation et la Politique RGPD")
        self.chk_accept.toggled.connect(lambda v: self.btn_next_0.setEnabled(v))
        l0.addWidget(self.chk_accept)
        r0 = QHBoxLayout()
        r0.addStretch()
        self.btn_next_0 = QPushButton("Suivant")
        self.btn_next_0.setObjectName("primary")
        self.btn_next_0.setEnabled(False)
        self.btn_next_0.clicked.connect(lambda: self.stack.setCurrentIndex(1))
        r0.addWidget(self.btn_next_0)
        l0.addLayout(r0)
        self.stack.addWidget(p0)

        # Page 1: Install Path & Startup
        p1 = QWidget()
        l1 = QVBoxLayout(p1)
        l1.addWidget(QLabel("<b>Dossier d'installation et Options</b>"))
        l1.addWidget(QLabel("Choisissez le dossier où installer Aizgere :"))
        path_row = QHBoxLayout()
        default_dir = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / APP_NAME
        self.txt_dir = QLineEdit(str(default_dir))
        path_row.addWidget(self.txt_dir, 1)
        btn_browse = QPushButton("Parcourir...")
        btn_browse.clicked.connect(self._browse)
        path_row.addWidget(btn_browse)
        l1.addLayout(path_row)

        self.chk_startup = QCheckBox("Lancer Aizgere automatiquement au démarrage de Windows")
        self.chk_startup.setChecked(True)
        l1.addWidget(self.chk_startup)

        self.chk_desktop = QCheckBox("Créer un raccourci sur le Bureau")
        self.chk_desktop.setChecked(True)
        l1.addWidget(self.chk_desktop)
        l1.addStretch()

        r1 = QHBoxLayout()
        btn_back = QPushButton("Retour")
        btn_back.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        r1.addWidget(btn_back)
        r1.addStretch()
        btn_install = QPushButton("Installer")
        btn_install.setObjectName("primary")
        btn_install.clicked.connect(self._start_install)
        r1.addWidget(btn_install)
        l1.addLayout(r1)
        self.stack.addWidget(p1)

        # Page 2: Progress & Completion
        p2 = QWidget()
        l2 = QVBoxLayout(p2)
        l2.addStretch()
        self.lbl_status = QLabel("Installation en cours...")
        l2.addWidget(self.lbl_status)
        self.prog = QProgressBar()
        l2.addWidget(self.prog)
        self.chk_launch = QCheckBox("Lancer Aizgere maintenant")
        self.chk_launch.setChecked(True)
        self.chk_launch.hide()
        l2.addWidget(self.chk_launch)
        l2.addStretch()
        r2 = QHBoxLayout()
        r2.addStretch()
        self.btn_finish = QPushButton("Terminer")
        self.btn_finish.setObjectName("primary")
        self.btn_finish.hide()
        self.btn_finish.clicked.connect(self._finish)
        r2.addWidget(self.btn_finish)
        l2.addLayout(r2)
        self.stack.addWidget(p2)
        self._installed_exe = ""

    def _browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Choisir le dossier d'installation", self.txt_dir.text())
        if chosen:
            p = Path(chosen)
            if p.name.lower() != APP_NAME.lower():
                p = p / APP_NAME
            self.txt_dir.setText(str(p))

    def _start_install(self) -> None:
        dest = Path(self.txt_dir.text().strip())
        # Check write permission for Program Files; fallback or inform cleanly
        try:
            dest.mkdir(parents=True, exist_ok=True)
            test_file = dest / ".write_test"
            test_file.write_text("ok", encoding="utf-8")
            test_file.unlink()
        except PermissionError:
            if sys.platform == "win32" and not ctypes.windll.shell32.IsUserAnAdmin():
                reply = QMessageBox.question(
                    self,
                    "Élévation Administrateur",
                    f"L'installation dans « {dest} » nécessite les droits Administrateur.\n"
                    "Voulez-vous relancer l'installateur en tant qu'Administrateur ?",
                )
                if reply == QMessageBox.StandardButton.Yes:
                    ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, "", None, 1)
                    QApplication.quit()
                    return
                return

        payload = BASE_DIR / "Aizgere_payload.zip"
        if not payload.exists():
            QMessageBox.critical(self, "Erreur", f"Archive introuvable : {payload}")
            return

        self.stack.setCurrentIndex(2)
        self._worker = _InstallWorker(payload, dest, self.chk_startup.isChecked(), self.chk_desktop.isChecked())
        self._worker.progress.connect(lambda pct, msg: (self.prog.setValue(pct), self.lbl_status.setText(msg)))
        self._worker.finished_ok.connect(self._on_installed)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _on_installed(self, exe_path: str) -> None:
        self._installed_exe = exe_path
        self.chk_launch.show()
        self.btn_finish.show()
        try:
            webbrowser.open(FINISH_URL)
        except Exception:
            pass

    def _on_failed(self, err: str) -> None:
        QMessageBox.critical(self, "Erreur d'installation", err)
        self.stack.setCurrentIndex(1)

    def _finish(self) -> None:
        if self.chk_launch.isChecked() and self._installed_exe:
            import subprocess
            subprocess.Popen([self._installed_exe, "--show"], cwd=str(Path(self._installed_exe).parent))
        QApplication.quit()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = InstallerWindow()
    w.show()
    sys.exit(app.exec())
