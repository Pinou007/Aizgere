"""
AiVoice — System Tray Icon & Styled Context Menu

- Transparent-background logo (`icon_tray.png`) in the Windows system tray
- Animated listening frames (`icon_tray_listen_0..2.png`)
- Styled context menu:
  Top: Ouvrir AiVoice, Parler maintenant, Couper/Activer le son, Paramètres, Mettre à jour, Quitter
  Bottom: Quick action icon bar (Micro, Texte, Nouvelle conversation)
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QMenu,
    QPushButton,
    QSystemTrayIcon,
    QWidget,
    QWidgetAction,
)

from app.core.config import config
from app.core.i18n import t
from app.core.logger import conversation_logger
from app.ui.theme import get_palette, svg_icon

_BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).parent.parent.parent))
ASSETS_DIR = _BASE_DIR / "assets"


class TrayManager(QObject):
    """System tray icon and styled menu controller."""

    open_popup_requested = pyqtSignal()
    talk_requested = pyqtSignal()
    text_requested = pyqtSignal()
    new_chat_requested = pyqtSignal()
    mute_toggled = pyqtSignal()
    open_settings_requested = pyqtSignal()
    check_updates_requested = pyqtSignal()
    restart_requested = pyqtSignal()
    open_folder_requested = pyqtSignal()
    open_conversation_requested = pyqtSignal(str)
    quit_requested = pyqtSignal()

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._tray: Optional[QSystemTrayIcon] = None
        self._menu: Optional[QMenu] = None
        self._status = "idle"
        self._anim_frame = 0
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(300)
        self._anim_timer.timeout.connect(self._advance_listening_frame)

    def setup(self) -> None:
        self._tray = QSystemTrayIcon(self)
        self._tray.setIcon(self._get_icon("idle"))
        self._tray.setToolTip(t("app.name"))
        self._build_menu()
        self._tray.activated.connect(self._on_activated)
        self._tray.show()

    def _build_menu(self) -> None:
        p = get_palette()
        self._menu = QMenu()
        self._menu.setStyleSheet(
            f"QMenu {{ padding: 6px 8px; }} "
            f"QMenu::item {{ padding: 6px 14px 6px 10px; border-radius: 4px; }} "
        )

        hk_open = str(config.get("hotkey", "toggle_window", default="ctrl+alt+w")).upper()
        hk_talk = str(config.get("hotkey", "combo", default="²+f1")).upper()
        hk_mute = str(config.get("hotkey", "mute_ai", default="²+f6")).upper()
        hk_set = str(config.get("hotkey", "open_settings", default="ctrl+alt+p")).upper()

        entries = [
            (f"{t('tray.open')} ({hk_open})", "chat", self.open_popup_requested),
            (f"{t('tray.talk')} ({hk_talk})", "mic", self.talk_requested),
            (f"{t('tray.mute')} ({hk_mute})", "volume-x", self.mute_toggled),
            (f"{t('tray.settings')} ({hk_set})", "settings", self.open_settings_requested),
            (t("tray.recent_folders"), "folder-open", self.open_folder_requested),
            (t("tray.check_updates"), "refresh", self.check_updates_requested),
            (t("tray.restart"), "refresh", self.restart_requested),
        ]
        for label_txt, icon_name, sig in entries:
            act = QAction(svg_icon(icon_name, p["text"], 15), label_txt, self)
            act.triggered.connect(sig.emit)
            self._menu.addAction(act)

        convs = conversation_logger.list_conversations(limit=10)
        if convs:
            rec_menu = self._menu.addMenu(svg_icon("book", p["text"], 15), t("tray.recent_convs"))
            for item in convs:
                c_title = f"{item['title']} ({item['count']})"
                ca = QAction(c_title, self)
                ca.triggered.connect(lambda _, cid=item["id"]: self.open_conversation_requested.emit(cid))
                rec_menu.addAction(ca)

        self._menu.addSeparator()

        act_quit = QAction(svg_icon("close", p["danger"], 15), t("tray.quit"), self)
        act_quit.triggered.connect(self.quit_requested.emit)
        self._menu.addAction(act_quit)

        self._menu.addSeparator()

        # Bottom Quick-Action Icon Bar with comfortable margins so icons never touch the edges
        bar_widget = QWidget()
        bar_widget.setAutoFillBackground(False)
        bar_widget.setMinimumWidth(240)
        bl = QHBoxLayout(bar_widget)
        bl.setContentsMargins(14, 6, 14, 8)
        bl.setSpacing(10)

        quick_defs = [
            ("mic", f"{t('tray.quick_mic')} ({hk_talk})", self.talk_requested),
            ("chat", t("tray.quick_text"), self.text_requested),
            ("plus-chat", t("tray.quick_new"), self.new_chat_requested),
        ]
        for icon_name, tip_txt, sig in quick_defs:
            btn = QPushButton()
            btn.setObjectName("ghost_icon")
            btn.setFixedSize(62, 34)
            btn.setIcon(svg_icon(icon_name, p["accent"], 16))
            btn.setToolTip(tip_txt)
            btn.clicked.connect(lambda _, s=sig: (self._menu.close(), s.emit()))
            bl.addWidget(btn)

        wa = QWidgetAction(self._menu)
        wa.setDefaultWidget(bar_widget)
        self._menu.addAction(wa)

        if self._tray:
            self._tray.setContextMenu(self._menu)

    def refresh_labels(self) -> None:
        self._build_menu()
        self.set_status(self._status)

    def set_status(self, status: str) -> None:
        self._status = status
        if status == "listening":
            self._anim_frame = 0
            if not self._anim_timer.isActive():
                self._anim_timer.start()
        else:
            self._anim_timer.stop()

        if self._tray:
            self._tray.setIcon(self._get_icon(status))
            status_text = t(f"status.{status}") if status in (
                "idle", "listening", "processing", "speaking", "muted", "error"
            ) else status
            self._tray.setToolTip(f"{t('app.name')} — {status_text}")

    def _advance_listening_frame(self) -> None:
        if self._status != "listening" or not self._tray:
            self._anim_timer.stop()
            return
        self._anim_frame = (self._anim_frame + 1) % 3
        frame_path = ASSETS_DIR / f"icon_tray_listen_{self._anim_frame}.png"
        if frame_path.exists():
            self._tray.setIcon(QIcon(str(frame_path)))

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.open_popup_requested.emit()

    def _get_icon(self, status: str = "idle") -> QIcon:
        icon_map = {
            "idle": "icon_tray.png",
            "muted": "icon_tray.png",
            "listening": "icon_tray_listen_0.png",
            "processing": "icon_processing.png",
            "speaking": "icon_speaking.png",
            "error": "icon_error.png",
        }
        icon_file = ASSETS_DIR / icon_map.get(status, "icon_tray.png")
        if icon_file.exists():
            return QIcon(str(icon_file))
        fallback = ASSETS_DIR / "icon.png"
        return QIcon(str(fallback)) if fallback.exists() else QIcon()

    def show_message(self, title: str, msg: str) -> None:
        if self._tray:
            self._tray.showMessage(title, msg, QSystemTrayIcon.MessageIcon.Information, 3500)

    def hide(self) -> None:
        self._anim_timer.stop()
        if self._tray:
            self._tray.hide()
