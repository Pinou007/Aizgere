"""
AiVoice — Embedded Settings View (Ollama-inspired Flat Layout + Instant Auto-Save)

- Left sidebar navigation + compact header (back arrow + title, Esc returns)
- Général: Full Acrylic toggle, Acrylic Top-Bar toggle, debounced Opacity (50%) & Blur sliders,
  Portable AiVoiceData workspace dir, Admin permissions toggle, Auto-updates, Themes, 23 Languages, OpenDyslexic
- Raccourcis: Keycap capsules including MiniVoice headless pill (Ctrl+Alt+Space)
- Connexion IA: InlineAIProviderCard (grayscale icons, isolated CLI login, pre-prompt & system context toggle)
- Audio: Flat layout, Google Speech / Whisper / Windows SAPI, anti-noise filter, waveform + right round orange mic test button
- Synthèse vocale: 3 engines (Edge Neural, Windows SAPI5, Google TTS), Speed, Pitch & Volume sliders
- Log: Full verbose event + action logs viewer
- Crédits: Narrative credits (Pinou007 + AI)
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import threading
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QKeySequence, QPixmap, QShortcut, QSyntaxHighlighter, QTextCharFormat
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from app.core.audio_devices import (
    get_default_device_names,
    list_input_devices,
    list_output_devices,
    resolve_input_device,
    resolve_output_device,
)
from app.core.cli_runner import list_backends
from app.core.config import APP_VERSION, DATA_DIR, DEFAULT_WORKSPACE_BASE, apply_startup_registration, config
from app.core.i18n import i18n, t
from app.core.logger import conversation_logger
from app.core.stt import MicTester
from app.core.tts import _parse_volume_pct, list_voices_for_engine, tts_player
from app.core.updater import check_for_updates, download_and_launch_installer
from app.ui.theme import THEME_KEYS, _THEME_ALIASES, apply_theme, get_palette, svg_icon
from app.ui.widgets import (
    AnimatedStack,
    HudPositionGrid,
    InlineAIProviderCard,
    KeycapShortcutWidget,
    ThemePickerWidget,
    ToggleSwitch,
    WaveformWidget,
    dispatch_to_main,
)

_BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).parent.parent.parent))
ASSETS_DIR = _BASE_DIR / "assets"

SOCIAL_LINKS = [
    ("youtube", "YouTube", "https://www.youtube.com/@Pinou007off"),
    ("instagram", "Instagram", "https://www.instagram.com/pinou007/"),
    ("twitter", "X (Twitter)", "https://x.com/Pinou007hd"),
    ("github", "GitHub", "https://github.com/Pinou007"),
    ("discord", "Discord", "https://discord.gg/"),
]
PAYPAL_URL = "https://www.paypal.com/donate"


class _LogColorHighlighter(QSyntaxHighlighter):
    """Colorize timestamps, levels, YAML/Markdown headers, and categories in the Log viewer."""

    def highlightBlock(self, text: str) -> None:
        import re as _re
        p = get_palette()

        def _fmt(color_hex: str, bold: bool = False) -> QTextCharFormat:
            f = QTextCharFormat()
            f.setForeground(QColor(color_hex))
            if bold:
                f.setFontWeight(700)
            return f

        for m in _re.finditer(r"\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\]", text):
            self.setFormat(m.start(), m.end() - m.start(), _fmt("#38BDF8"))
        for m in _re.finditer(r"\[(ERROR|CRITICAL)\]|Erreur|FAIL", text, _re.IGNORECASE):
            self.setFormat(m.start(), m.end() - m.start(), _fmt(p["danger"], bold=True))
        for m in _re.finditer(r"\[WARN\]", text):
            self.setFormat(m.start(), m.end() - m.start(), _fmt(p["warning"], bold=True))
        for m in _re.finditer(r"\[INFO\]|Succès|OK", text):
            self.setFormat(m.start(), m.end() - m.start(), _fmt(p["success"], bold=True))
        for m in _re.finditer(r"\[[A-Z_]{2,14}\]", text):
            if text[m.start():m.end()] not in ("[INFO]", "[WARN]", "[ERROR]", "[CRITICAL]"):
                self.setFormat(m.start(), m.end() - m.start(), _fmt(p["accent"], bold=True))
        for m in _re.finditer(r"^(?:#{1,3}\s+.*|[a-zA-Z0-9_.\-]+:)", text):
            self.setFormat(m.start(), m.end() - m.start(), _fmt(p["accent"], bold=True))


class SettingsView(QWidget):
    """Embedded settings view with responsive sidebar, adaptive form wrapping & instant auto-save."""

    close_requested = pyqtSignal()
    settings_changed = pyqtSignal()
    onboarding_requested = pyqtSignal()
    _sig_update_checked = pyqtSignal(object)
    _sig_tts_err = pyqtSignal(str)
    _sig_online_terms_loaded = pyqtSignal(bool, str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._loading = False
        self._devices_loaded = False
        self._mic_tester: Optional[MicTester] = None
        self._is_testing_mic = False
        self._mic_level_pending = 0.0
        self._mic_transcript_pending = ""

        self._mic_ui_timer = QTimer(self)
        self._mic_ui_timer.setInterval(40)
        self._mic_ui_timer.timeout.connect(self._flush_mic_level)

        self._acrylic_timer = QTimer(self)
        self._acrylic_timer.setSingleShot(True)
        self._acrylic_timer.setInterval(85)
        self._acrylic_timer.timeout.connect(self._apply_acrylic_debounced)

        self._nav_buttons: list[tuple[QPushButton, str, str]] = []
        self._social_buttons: list[tuple[QPushButton, str]] = []
        self._ai_cards: list[InlineAIProviderCard] = []
        self._page_layouts: list[QVBoxLayout] = []
        self._form_layouts: list[QFormLayout] = []
        self._compact_mode: Optional[bool] = None
        self._sidebar_mode: Optional[str] = None

        self._sig_update_checked.connect(self._handle_update_check_result)
        self._sig_tts_err.connect(lambda msg: self._show_error_popup(f"Erreur synthèse vocale : {msg}"))
        self._sig_online_terms_loaded.connect(self._on_online_terms_loaded)

        self._build_ui()
        self.load_values()
        self._populate_audio_devices_async()

        QShortcut(QKeySequence(Qt.Key.Key_Escape), self).activated.connect(self._on_close)

    def _icon_label_row(self, icon_name: str, text: str, bold: bool = False) -> QWidget:
        p = get_palette()
        row = QWidget()
        row.setAutoFillBackground(False)
        hl = QHBoxLayout(row)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(8)
        ic = QLabel()
        ic.setPixmap(svg_icon(icon_name, p["accent"], 16).pixmap(16, 16))
        hl.addWidget(ic)
        if text:
            lbl = QLabel(text)
            if bold:
                lbl.setStyleSheet("font-weight: 700;")
            hl.addWidget(lbl)
        return row

    def _build_ui(self) -> None:
        self.setObjectName("settings_root")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        p = get_palette()
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # --- Left Sidebar (responsive width) ---
        self._sidebar = QFrame()
        self._sidebar.setObjectName("sidebar")
        self._sidebar.setFixedWidth(220)
        sidebar = self._sidebar
        sb = QVBoxLayout(sidebar)
        self._sidebar_layout = sb
        sb.setContentsMargins(14, 14, 14, 14)
        sb.setSpacing(6)

        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(6)
        self._btn_back = QPushButton()
        self._btn_back.setObjectName("ghost_icon")
        self._btn_back.setIcon(svg_icon("arrow-back", p["text"], 17))
        self._btn_back.setToolTip(f"{t('settings.close')} (Esc)")
        self._btn_back.clicked.connect(self._on_close)
        hdr_row.addWidget(self._btn_back)

        self._nav_title = QLabel(t("settings.title"))
        self._nav_title.setObjectName("section_title")
        hdr_row.addWidget(self._nav_title, 1)
        sb.addLayout(hdr_row)
        sb.addSpacing(6)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)

        self._pages = AnimatedStack()

        nav_specs = [
            ("sliders", "settings.tab.general", self._build_general_page()),
            ("palette", "settings.tab.appearance", self._build_appearance_page()),
            ("keyboard", "settings.tab.shortcuts", self._build_shortcuts_page()),
            ("cpu", "settings.tab.ai", self._build_ai_page()),
            ("mic", "settings.tab.audio", self._build_audio_page()),
            ("volume", "settings.tab.tts", self._build_tts_page()),
            ("time", "main.history_tooltip", self._build_history_page()),
            ("file-text", "settings.tab.log", self._build_log_page()),
            ("shield", "settings.tab.terms", self._build_terms_page()),
            ("book", "settings.tab.sources", self._build_credits_page()),
        ]

        for idx, (icon_name, key, page) in enumerate(nav_specs):
            btn = QPushButton(t(key))
            btn.setObjectName("nav_btn")
            btn.setCheckable(True)
            btn.setIcon(svg_icon(icon_name, p["text"], 16))
            btn.clicked.connect(lambda _, i=idx: self.select_page(i))
            self._nav_group.addButton(btn, idx)
            self._nav_buttons.append((btn, icon_name, key))
            sb.addWidget(btn)
            self._pages.addWidget(self._wrap_scroll(page))

        self._nav_buttons[0][0].setChecked(True)
        self._nav_buttons[0][0].setIcon(svg_icon(self._nav_buttons[0][1], p["accent"], 16))
        sb.addStretch()

        # Sidebar Footer
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {p['border']};")
        sb.addWidget(sep)

        self._footer_info = QLabel(f"<b>{t('app.name')}</b>  •  {t('app.version_label', version=APP_VERSION)}")
        self._footer_info.setObjectName("muted")
        self._footer_info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sb.addWidget(self._footer_info)

        social_row = QHBoxLayout()
        social_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        social_row.setSpacing(6)
        for icon_key, tip, url in SOCIAL_LINKS:
            sbtn = QPushButton()
            sbtn.setObjectName("circle_social")
            sbtn.setIcon(svg_icon(icon_key, p["text"], 15))
            sbtn.setToolTip(tip)
            sbtn.clicked.connect(
                lambda _, u=url, k=icon_key: (conversation_logger.log_event("UI", f"Social click {k}"), webbrowser.open(u))
            )
            self._social_buttons.append((sbtn, icon_key))
            social_row.addWidget(sbtn)
        sb.addLayout(social_row)

        self._btn_support = QPushButton(t("footer.support"))
        self._btn_support.setObjectName("support_btn")
        self._btn_support.setIcon(svg_icon("heart", p["accent"], 15))
        self._btn_support.clicked.connect(
            lambda: (conversation_logger.log_event("UI", "Support click"), webbrowser.open(PAYPAL_URL))
        )
        sb.addWidget(self._btn_support)

        root.addWidget(sidebar)
        root.addWidget(self._pages, 1)

    def select_page(self, index: int) -> None:
        p = get_palette()
        if 0 <= index < len(self._nav_buttons):
            self._nav_buttons[index][0].setChecked(True)
            for idx, (btn, icon_name, _key) in enumerate(self._nav_buttons):
                btn.setIcon(svg_icon(icon_name, p["accent"] if idx == index else p["text"], 16))
            conversation_logger.log_event("NAV", f"Settings tab -> {self._nav_buttons[index][2]}")
        self._pages.setCurrentIndexAnimated(index)
        if index == 6:  # Log tab
            self._populate_conv_history()
            self._populate_log_files()
            self._refresh_logs_view()

    def select_page_by_key(self, tab_key: str) -> None:
        for idx, (_btn, _ic, key) in enumerate(self._nav_buttons):
            if key == tab_key:
                self.select_page(idx)
                return

    def _wrap_scroll(self, page: QWidget) -> QScrollArea:
        page.setObjectName("scroll_page")
        page.setAutoFillBackground(False)
        page.setMinimumWidth(0)
        for cb in page.findChildren(QComboBox):
            cb.setMinimumWidth(0)
            cb.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            cb.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        for le in page.findChildren(QLineEdit):
            le.setMinimumWidth(0)
        for sl in page.findChildren(QSlider):
            sl.setMinimumWidth(40)
        for pb in page.findChildren(QPushButton):
            if pb.maximumWidth() > 200:
                pb.setMinimumWidth(0)
        for lbl in page.findChildren(QLabel):
            if lbl.text() and len(lbl.text()) > 18 and lbl.pixmap().isNull():
                lbl.setWordWrap(True)
                lbl.setMinimumWidth(0)
        sc = QScrollArea()
        sc.setFrameShape(QFrame.Shape.NoFrame)
        sc.setWidgetResizable(True)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sc.viewport().setAutoFillBackground(False)
        sc.setWidget(page)
        return sc

    def _on_close(self) -> None:
        self.stop_mic_test()
        conversation_logger.log_event("NAV", "Closed Settings view")
        self.close_requested.emit()

    # ------------------------------------------------------------------
    # Page 1: Général
    # ------------------------------------------------------------------

    def _build_general_page(self) -> QWidget:
        p = get_palette()
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(18)
        self._page_layouts.append(layout)

        info_card = QGroupBox(t("general.app_info"))
        ic_row = QHBoxLayout(info_card)
        ic_row.setSpacing(16)
        logo_lbl = QLabel()
        logo_path = ASSETS_DIR / "icon.png"
        if logo_path.exists():
            logo_lbl.setPixmap(
                QPixmap(str(logo_path)).scaled(56, 56, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
        ic_row.addWidget(logo_lbl)
        txt = QVBoxLayout()
        txt.addWidget(QLabel(f"<span style='font-size:16px;font-weight:700;'>{t('app.name')}</span>  —  {t('app.version_label', version=APP_VERSION)}"))
        desc = QLabel(t("general.app_desc"))
        desc.setObjectName("muted")
        desc.setWordWrap(True)
        txt.addWidget(desc)
        ic_row.addLayout(txt, 1)
        layout.addWidget(info_card)

        gen_box = QGroupBox(t("settings.tab.general"))
        form = QFormLayout(gen_box)
        form.setSpacing(12)
        self._form_layouts.append(form)

        self._chk_startup = ToggleSwitch(t("general.startup"))
        self._chk_startup.toggled.connect(self._on_startup_toggled)
        form.addRow("", self._chk_startup)

        self._chk_start_minimized = ToggleSwitch(t("general.start_minimized"))
        self._chk_start_minimized.toggled.connect(lambda v: self._auto_save("general", "start_minimized", v))
        form.addRow("", self._chk_start_minimized)

        self._cmb_hud_screen = QComboBox()
        self._cmb_hud_screen.addItem(t("general.hud_screen_primary"), "primary")
        for idx, scr in enumerate(QApplication.screens()):
            geo = scr.geometry()
            self._cmb_hud_screen.addItem(f"{scr.name() or f'Screen {idx + 1}'} ({geo.width()}x{geo.height()})", str(idx))
        self._cmb_hud_screen.currentIndexChanged.connect(
            lambda: self._auto_save("ui", "hud_screen", self._cmb_hud_screen.currentData() or "primary")
        )
        form.addRow(self._icon_label_row("sliders", t("general.hud_screen"), bold=True), self._cmb_hud_screen)

        btn_onboarding = QPushButton(t("general.relaunch_onboarding"))
        btn_onboarding.setIcon(svg_icon("sparkles", p["text"], 15))
        btn_onboarding.clicked.connect(self.onboarding_requested.emit)
        form.addRow("", btn_onboarding)
        layout.addWidget(gen_box)

        # Workspace & Permissions Box (portable AizgereData default)
        ws_box = QGroupBox("Dossier de travail et Autorisations")
        ws_form = QFormLayout(ws_box)
        ws_form.setSpacing(12)
        self._form_layouts.append(ws_form)

        ws_row = QHBoxLayout()
        self._txt_base_dir = QLineEdit()
        self._txt_base_dir.editingFinished.connect(
            lambda: self._auto_save("workspace", "base_dir", self._txt_base_dir.text().strip())
        )
        ws_row.addWidget(self._txt_base_dir, 1)
        btn_browse = QPushButton("Parcourir")
        btn_browse.clicked.connect(self._pick_base_dir)
        ws_row.addWidget(btn_browse)
        ws_form.addRow("Dossier de base :", ws_row)

        self._chk_session_dir = ToggleSwitch(t("workspace.auto_session_dir"))
        self._chk_session_dir.toggled.connect(lambda v: self._auto_save("workspace", "auto_create_session_dir", v))
        ws_form.addRow("", self._chk_session_dir)

        self._chk_admin_mode = ToggleSwitch(t("workspace.admin_mode"))
        self._chk_admin_mode.toggled.connect(lambda v: self._auto_save("workspace", "admin_mode", v))
        ws_form.addRow("", self._chk_admin_mode)

        self._chk_run_as_admin = ToggleSwitch(t("workspace.run_as_admin"))
        self._chk_run_as_admin.toggled.connect(self._on_run_as_admin_toggled)
        ws_form.addRow("", self._chk_run_as_admin)
        layout.addWidget(ws_box)

        # Updates & Maintenance
        upd_box = QGroupBox(t("general.updates"))
        upd_l = QVBoxLayout(upd_box)
        self._chk_auto_update = ToggleSwitch(t("general.auto_update"))
        self._chk_auto_update.toggled.connect(lambda v: self._auto_save("general", "auto_update", v))
        upd_l.addWidget(self._chk_auto_update)

        upd_row = QHBoxLayout()
        self._lbl_update_status = QLabel(t("app.version_label", version=APP_VERSION))
        self._lbl_update_status.setObjectName("muted")
        upd_row.addWidget(self._lbl_update_status, 1)
        self._btn_check_update = QPushButton(t("general.check_updates"))
        self._btn_check_update.setIcon(svg_icon("refresh", p["text"], 15))
        self._btn_check_update.clicked.connect(self._on_check_updates)
        upd_row.addWidget(self._btn_check_update)
        upd_l.addLayout(upd_row)

        btn_repair = QPushButton(t("general.repair_uninstall"))
        btn_repair.setIcon(svg_icon("settings", p["text"], 15))
        btn_repair.clicked.connect(self._launch_repair_uninstaller)
        upd_l.addWidget(btn_repair)
        layout.addWidget(upd_box)

        layout.addStretch()
        return w

    def _launch_repair_uninstaller(self) -> None:
        from app.core.config import APP_ROOT_DIR
        for name in ("Aizgere-Uninstall.exe", "Aizgere-Setup.exe"):
            cand = APP_ROOT_DIR / name
            if cand.exists():
                subprocess.Popen([str(cand), "--repair"])
                return
        webbrowser.open("https://github.com/Pinou007/Aizgere/releases/latest")

    # ------------------------------------------------------------------
    # Page 2: Apparence (Langue, Thèmes Clairs/Sombres, Acrylique & Grille HUD)
    # ------------------------------------------------------------------

    def _build_appearance_page(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(18)
        self._page_layouts.append(layout)

        app_box = QGroupBox(t("general.appearance"))
        form = QFormLayout(app_box)
        form.setSpacing(12)
        self._form_layouts.append(form)

        self._cmb_lang = QComboBox()
        for lang in i18n.available_languages():
            self._cmb_lang.addItem(f"{lang['native_name']} ({lang['code']})", lang["code"])
        self._cmb_lang.currentIndexChanged.connect(self._on_lang_changed)
        form.addRow(self._icon_label_row("globe", t("general.language"), bold=True), self._cmb_lang)

        self._theme_picker = ThemePickerWidget()
        self._theme_picker.theme_changed.connect(self._on_theme_changed)
        form.addRow(self._icon_label_row("palette", t("general.theme"), bold=True), self._theme_picker)

        self._chk_acrylic = ToggleSwitch(t("general.acrylic"))
        self._chk_acrylic.toggled.connect(lambda v: self._auto_save("general", "acrylic", v, retheme=True))
        form.addRow("", self._chk_acrylic)

        self._chk_acrylic_topbar = ToggleSwitch(t("general.acrylic_topbar"))
        self._chk_acrylic_topbar.toggled.connect(lambda v: self._auto_save("general", "acrylic_topbar", v, retheme=True))
        form.addRow("", self._chk_acrylic_topbar)

        op_row = QHBoxLayout()
        self._sld_opacity = QSlider(Qt.Orientation.Horizontal)
        self._sld_opacity.setRange(0, 100)
        self._lbl_opacity = QLabel("80%")
        self._lbl_opacity.setStyleSheet("font-weight: 700;")
        self._sld_opacity.valueChanged.connect(lambda v: self._lbl_opacity.setText(f"{v}%"))
        self._sld_opacity.sliderReleased.connect(self._commit_acrylic_sliders)
        op_row.addWidget(self._sld_opacity, 1)
        op_row.addWidget(self._lbl_opacity)
        form.addRow(self._icon_label_row("sliders", t("general.acrylic_opacity"), bold=True), op_row)

        bl_row = QHBoxLayout()
        self._sld_blur = QSlider(Qt.Orientation.Horizontal)
        self._sld_blur.setRange(0, 100)
        self._lbl_blur = QLabel("65%")
        self._lbl_blur.setStyleSheet("font-weight: 700;")
        self._sld_blur.valueChanged.connect(lambda v: self._lbl_blur.setText(f"{v}%"))
        self._sld_blur.sliderReleased.connect(self._commit_acrylic_sliders)
        bl_row.addWidget(self._sld_blur, 1)
        bl_row.addWidget(self._lbl_blur)
        form.addRow(self._icon_label_row("sparkles", t("general.acrylic_blur"), bold=True), bl_row)

        self._chk_animations = ToggleSwitch(t("general.animations"))
        self._chk_animations.toggled.connect(lambda v: self._auto_save("general", "animations", v))
        form.addRow("", self._chk_animations)

        self._chk_dyslexic = ToggleSwitch(t("general.open_dyslexic"))
        self._chk_dyslexic.toggled.connect(lambda v: self._auto_save("general", "open_dyslexic", v, retheme=True))
        form.addRow("", self._chk_dyslexic)

        self._chk_show_quota = ToggleSwitch(t("general.show_quota"))
        self._chk_show_quota.toggled.connect(lambda v: self._auto_save("ui", "show_quota", v))
        form.addRow("", self._chk_show_quota)

        self._hud_grid = HudPositionGrid(str(config.get("ui", "hud_position", default="top_center")))
        self._hud_grid.position_changed.connect(lambda pos: self._auto_save("ui", "hud_position", pos))
        form.addRow(self._icon_label_row("sliders", t("general.hud_position"), bold=True), self._hud_grid)

        layout.addWidget(app_box)
        layout.addStretch()
        return w

    def _on_startup_toggled(self, v: bool) -> None:
        self._auto_save("general", "launch_at_startup", v)
        if not self._loading:
            apply_startup_registration(bool(v))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        w = self.width()
        mode = "rail" if w < 560 else ("compact" if w < 740 else "full")
        compact = w < 740
        if mode == self._sidebar_mode:
            return
        self._sidebar_mode = mode
        self._compact_mode = compact
        p = get_palette()

        if hasattr(self, "_sidebar"):
            is_rail = mode == "rail"
            self._sidebar.setFixedWidth(58 if is_rail else (176 if mode == "compact" else 220))
            if hasattr(self, "_sidebar_layout"):
                self._sidebar_layout.setContentsMargins(6 if is_rail else 14, 14, 6 if is_rail else 14, 14)
            if hasattr(self, "_nav_title"):
                self._nav_title.setVisible(not is_rail)
            if hasattr(self, "_footer_info"):
                self._footer_info.setVisible(not is_rail)
            for sbtn, _ in self._social_buttons:
                sbtn.setVisible(not is_rail)
            for btn, icon_name, key in self._nav_buttons:
                btn.setText("" if is_rail else t(key))
                btn.setToolTip(t(key))
                btn.setIcon(svg_icon(icon_name, p["accent"] if btn.isChecked() else p["text"], 16))
            if hasattr(self, "_btn_support"):
                self._btn_support.setText("" if is_rail else t("footer.support"))
                self._btn_support.setToolTip(t("footer.support"))

        wrap = QFormLayout.RowWrapPolicy.WrapAllRows if compact else QFormLayout.RowWrapPolicy.WrapLongRows
        for f in self._form_layouts:
            f.setRowWrapPolicy(wrap)
        margins = (10, 12, 10, 12) if mode == "rail" else ((14, 14, 14, 14) if compact else (24, 18, 24, 18))
        for pl in self._page_layouts:
            pl.setContentsMargins(*margins)
        for csbtn, icon_key, tip in getattr(self, "_credits_social_meta", []):
            csbtn.setText("" if compact else tip)
            csbtn.setToolTip(tip)

    def _on_run_as_admin_toggled(self, v: bool) -> None:
        self._auto_save("general", "run_as_admin", v)
        if self._loading or not v or sys.platform != "win32":
            return
        try:
            import ctypes
            if not ctypes.windll.shell32.IsUserAnAdmin():
                reply = QMessageBox.question(
                    self,
                    "Élévation Administrateur",
                    "Voulez-vous redémarrer AiVoice maintenant avec les privilèges administrateur (UAC) ?",
                )
                if reply == QMessageBox.StandardButton.Yes:
                    params = " ".join(f'"{a}"' for a in sys.argv) if not getattr(sys, "frozen", False) else ""
                    target = sys.executable
                    ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", target, params, None, 1)
                    if ret > 32:
                        from PyQt6.QtWidgets import QApplication
                        QApplication.quit()
        except Exception as e:
            self._show_error_popup(f"Impossible d'élever les privilèges : {e}")

    def _show_error_popup(self, message: str) -> None:
        conversation_logger.log_event("ERROR", "Popup d'erreur affiché", message, level="ERROR")
        QMessageBox.critical(self, "Une erreur est survenue", message)

    def _pick_base_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Choisir le dossier de base AiVoice", self._txt_base_dir.text() or str(DEFAULT_WORKSPACE_BASE)
        )
        if chosen:
            self._txt_base_dir.setText(chosen)
            self._auto_save("workspace", "base_dir", chosen)
            self._auto_save("workspace", "current_dir", chosen)

    def _commit_acrylic_sliders(self) -> None:
        if self._loading:
            return
        config.set("general", "acrylic_opacity", value=int(self._sld_opacity.value()))
        config.set("general", "acrylic_blur", value=int(self._sld_blur.value()))
        apply_theme()
        self.settings_changed.emit()

    def _apply_acrylic_debounced(self) -> None:
        apply_theme()
        self.settings_changed.emit()

    def _on_lang_changed(self) -> None:
        if self._loading:
            return
        code = self._cmb_lang.currentData() or "en"
        config.set("general", "language", value=code)
        i18n.set_language(code)
        conversation_logger.log_event("SETTING", "Language changed", code)
        self.refresh_labels()
        self.settings_changed.emit()

    def _on_theme_changed(self, theme_key: str = "") -> None:
        if self._loading:
            return
        tk = theme_key or self._theme_picker.current_theme() or "auto"
        config.set("general", "theme", value=tk)
        conversation_logger.log_event("SETTING", "Theme changed", tk)
        apply_theme()
        self.refresh_labels()
        self.settings_changed.emit()

    def _auto_save(self, section: str, key: str, value, retheme: bool = False) -> None:
        if self._loading:
            return
        config.set(section, key, value=value)
        conversation_logger.log_event("SETTING", f"{section}.{key}", str(value))
        if retheme:
            apply_theme()
            self.refresh_labels()
        self.settings_changed.emit()

    def _handle_update_check_result(self, info) -> None:
        self._btn_check_update.setEnabled(True)
        if info.error:
            self._lbl_update_status.setText(t("general.update_error"))
            return
        if info.available:
            if (
                QMessageBox.question(
                    self, t("general.updates"), t("general.update_available", version=info.latest_version)
                )
                == QMessageBox.StandardButton.Yes
            ):
                self._download_update(info.download_url)
        else:
            self._lbl_update_status.setText(t("general.update_up_to_date", version=info.current_version))

    def _on_check_updates(self) -> None:
        self._btn_check_update.setEnabled(False)
        conversation_logger.log_event("UPDATE", "Manual update check started")
        loop = asyncio.new_event_loop()

        def _bg() -> None:
            asyncio.set_event_loop(loop)
            res = loop.run_until_complete(check_for_updates())
            loop.close()
            self._sig_update_checked.emit(res)

        threading.Thread(target=_bg, daemon=True).start()

    def _download_update(self, url: str) -> None:
        loop = asyncio.new_event_loop()

        def _bg() -> None:
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(download_and_launch_installer(url))
            except Exception as e:
                conversation_logger.log_exception("download_update", e)
            finally:
                loop.close()

        threading.Thread(target=_bg, daemon=True).start()

    # ------------------------------------------------------------------
    # Page 2: Raccourcis
    # ------------------------------------------------------------------

    def _build_shortcuts_page(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(14)
        self._page_layouts.append(layout)

        desc = QLabel(t("shortcuts.desc"))
        desc.setObjectName("muted")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        box = QGroupBox(t("settings.tab.shortcuts"))
        form = QFormLayout(box)
        form.setSpacing(12)
        self._form_layouts.append(form)

        shortcut_defs = [
            ("combo", "shortcuts.voice_input", "²+f1"),
            ("mini_voice", "shortcuts.mini_voice", "²+f2"),
            ("new_chat", "shortcuts.new_chat", "²+f3"),
            ("text_input", "shortcuts.text_input", "²+f4"),
            ("stop_speaking", "shortcuts.stop_speaking", "²+f5"),
            ("mute_ai", "shortcuts.mute_ai", "²+f6"),
            ("toggle_window", "shortcuts.toggle_window", "ctrl+alt+w"),
            ("open_settings", "shortcuts.open_settings", "ctrl+alt+p"),
            ("open_history", "shortcuts.open_history", "ctrl+alt+h"),
            ("toggle_hud", "shortcuts.toggle_hud", "ctrl+alt+m"),
            ("copy_last", "shortcuts.copy_last", "ctrl+shift+c"),
            ("clear_history", "shortcuts.clear_history", "ctrl+l"),
        ]
        self._shortcut_widgets: dict[str, KeycapShortcutWidget] = {}
        for cfg_key, label_key, default_val in shortcut_defs:
            kw = KeycapShortcutWidget(config.get("hotkey", cfg_key, default=default_val))
            kw.combo_changed.connect(lambda val, ck=cfg_key: self._auto_save("hotkey", ck, val))
            self._shortcut_widgets[cfg_key] = kw
            form.addRow(t(label_key), kw)

        self._chk_ptt = ToggleSwitch(t("shortcuts.push_to_talk"))
        self._chk_ptt.toggled.connect(lambda v: self._auto_save("hotkey", "push_to_talk", v))
        form.addRow("", self._chk_ptt)

        layout.addWidget(box)
        layout.addStretch()
        return w

    # ------------------------------------------------------------------
    # Page 3: Connexion IA (Grayscale icons + Isolated CLI + Pre-prompt)
    # ------------------------------------------------------------------

    def _build_ai_page(self) -> QWidget:
        p = get_palette()
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(14)
        self._page_layouts.append(layout)

        top_box = QGroupBox(t("ai.providers"))
        top_form = QFormLayout(top_box)
        top_form.setSpacing(10)
        self._form_layouts.append(top_form)
        self._cmb_backend = QComboBox()
        for backend in list_backends(visible_only=True):
            self._cmb_backend.addItem(backend.info.display_name, backend.info.name)
        self._cmb_backend.currentIndexChanged.connect(
            lambda: self._auto_save("backend", "active", self._cmb_backend.currentData() or "antigravity")
        )
        top_form.addRow(t("ai.active_backend"), self._cmb_backend)

        self._chk_enrich_ctx = ToggleSwitch(t("ai.enrich_context"))
        self._chk_enrich_ctx.toggled.connect(lambda v: self._auto_save("prompt", "enrich_system_context", v))
        top_form.addRow("", self._chk_enrich_ctx)
        layout.addWidget(top_box)

        self._ai_cards.clear()
        for backend in list_backends(visible_only=True):
            card = InlineAIProviderCard(backend, grayscale_icons=True)
            card.accounts_changed.connect(self.settings_changed.emit)
            card.error_occurred.connect(self._show_error_popup)
            self._ai_cards.append(card)
            layout.addWidget(card)

        self._btn_toggle_pp = QPushButton(t("ai.show_preprompt"))
        self._btn_toggle_pp.setIcon(svg_icon("chevron-down", p["text"], 15))
        self._btn_toggle_pp.clicked.connect(self._toggle_preprompt)
        layout.addWidget(self._btn_toggle_pp, alignment=Qt.AlignmentFlag.AlignLeft)

        self._pp_box = QGroupBox(t("ai.pre_prompt"))
        pp_l = QVBoxLayout(self._pp_box)
        self._txt_pre_prompt = QPlainTextEdit()
        self._txt_pre_prompt.setFixedHeight(155)
        self._txt_pre_prompt.textChanged.connect(
            lambda: self._auto_save("prompt", "pre_prompt", self._txt_pre_prompt.toPlainText())
        )
        pp_l.addWidget(self._txt_pre_prompt)
        self._pp_box.hide()
        layout.addWidget(self._pp_box)

        layout.addStretch()
        return w

    def _toggle_preprompt(self) -> None:
        p = get_palette()
        vis = not self._pp_box.isVisible()
        self._pp_box.setVisible(vis)
        self._btn_toggle_pp.setText(t("ai.hide_preprompt") if vis else t("ai.show_preprompt"))
        self._btn_toggle_pp.setIcon(svg_icon("chevron-up" if vis else "chevron-down", p["text"], 15))

    # ------------------------------------------------------------------
    # Page 4: Audio (Flat layout + Right round orange Mic Test)
    # ------------------------------------------------------------------

    def _build_audio_page(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(18)
        self._page_layouts.append(layout)

        box = QGroupBox(t("settings.tab.audio"))
        form = QFormLayout(box)
        form.setSpacing(12)
        self._form_layouts.append(form)

        self._cmb_stt_engine = QComboBox()
        self._cmb_stt_engine.addItem(t("audio.engine.google"), "google")
        self._cmb_stt_engine.addItem("Vosk Neural Streaming (Local rapide hors ligne)", "vosk")
        self._cmb_stt_engine.addItem(t("audio.engine.whisper"), "whisper")
        if sys.platform == "win32":
            self._cmb_stt_engine.addItem(t("audio.engine.windows"), "windows_sapi")
        self._cmb_stt_engine.currentIndexChanged.connect(self._on_stt_engine_changed)
        form.addRow(self._icon_label_row("cpu", t("audio.engine")), self._cmb_stt_engine)

        self._cmb_whisper_model = QComboBox()
        for m in ("tiny", "base", "small", "medium", "large-v3"):
            self._cmb_whisper_model.addItem(m, m)
        self._cmb_whisper_model.currentIndexChanged.connect(
            lambda: self._auto_save("stt", "model", self._cmb_whisper_model.currentData() or "base")
        )
        form.addRow(self._icon_label_row("waveform", t("audio.whisper_model")), self._cmb_whisper_model)

        self._cmb_stt_lang = QComboBox()
        for lang in i18n.available_languages():
            self._cmb_stt_lang.addItem(f"{lang['native_name']} ({lang['code']})", lang["code"])
        self._cmb_stt_lang.addItem("Auto", "auto")
        self._cmb_stt_lang.currentIndexChanged.connect(
            lambda: self._auto_save("stt", "language", self._cmb_stt_lang.currentData() or "en")
        )
        form.addRow(self._icon_label_row("globe", t("audio.language")), self._cmb_stt_lang)

        self._cmb_mic = QComboBox()
        self._cmb_mic.currentIndexChanged.connect(
            lambda: self._auto_save("stt", "mic_device", self._cmb_mic.currentData() or "")
        )
        form.addRow(self._icon_label_row("mic", t("audio.microphone")), self._cmb_mic)

        self._spn_silence = QSpinBox()
        self._spn_silence.setRange(500, 6000)
        self._spn_silence.setSingleStep(100)
        self._spn_silence.valueChanged.connect(lambda v: self._auto_save("stt", "silence_timeout_ms", v))
        form.addRow(self._icon_label_row("time", t("audio.silence_timeout")), self._spn_silence)

        gate_row = QHBoxLayout()
        self._sld_gate = QSlider(Qt.Orientation.Horizontal)
        self._sld_gate.setRange(2, 60)
        self._lbl_gate_val = QLabel("12")
        self._sld_gate.valueChanged.connect(self._on_gate_changed)
        gate_row.addWidget(self._sld_gate, 1)
        gate_row.addWidget(self._lbl_gate_val)
        form.addRow(self._icon_label_row("sliders", "Seuil de détection voix (Gate) :"), gate_row)

        self._chk_auto_send = ToggleSwitch(t("audio.auto_send"))
        self._chk_auto_send.toggled.connect(lambda v: self._auto_save("stt", "auto_send_after_speech", v))
        form.addRow("", self._chk_auto_send)

        self._chk_noise_red = ToggleSwitch(t("audio.noise_reduction"))
        self._chk_noise_red.toggled.connect(lambda v: self._auto_save("stt", "noise_reduction", v))
        form.addRow("", self._chk_noise_red)

        self._chk_sound_cues = ToggleSwitch(t("audio.sound_effects"))
        self._chk_sound_cues.toggled.connect(lambda v: self._auto_save("tts", "sound_effects", v))
        form.addRow(self._icon_label_row("sound", ""), self._chk_sound_cues)
        layout.addWidget(box)

        # Flat Mic Test section directly on page (waveform + round orange button + live transcript underneath)
        hint = QLabel(t("audio.mic_hint"))
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        wave_row = QHBoxLayout()
        wave_row.setSpacing(12)
        self._mic_waveform = WaveformWidget(bars=40)
        wave_row.addWidget(self._mic_waveform, 1)

        p = get_palette()
        self._btn_test_mic = QPushButton()
        self._btn_test_mic.setObjectName("round_hover_orange")
        self._btn_test_mic.setIcon(svg_icon("mic", p["text"], 16))
        self._btn_test_mic.setIconSize(QSize(16, 16))
        self._btn_test_mic.setToolTip(t("audio.mic_test"))
        self._btn_test_mic.clicked.connect(self._toggle_mic_test)
        wave_row.addWidget(self._btn_test_mic)
        layout.addLayout(wave_row)

        self._lbl_mic_live_text = QLabel("En attente de parole...")
        self._lbl_mic_live_text.setObjectName("muted")
        self._lbl_mic_live_text.setWordWrap(True)
        layout.addWidget(self._lbl_mic_live_text)

        layout.addStretch()
        return w

    def _populate_audio_devices_async(self) -> None:
        if self._devices_loaded:
            return
        self._devices_loaded = True
        ins = list_input_devices()
        outs = list_output_devices()
        def_in_name, def_out_name = get_default_device_names()
        was = self._loading
        self._loading = True
        cur_mic = str(config.get("stt", "mic_device", default=""))
        cur_spk = str(config.get("tts", "output_device", default=""))
        self._cmb_mic.clear()
        self._cmb_speaker.clear()

        def_mic_lbl = f"Par défaut (Windows) — {def_in_name}" if def_in_name else t("audio.mic_default")
        self._cmb_mic.addItem(def_mic_lbl, "")
        sel_mic = 0
        for dev in ins:
            self._cmb_mic.addItem(dev["name"], dev["name"])
            if cur_mic and dev["name"] == cur_mic:
                sel_mic = self._cmb_mic.count() - 1
        self._cmb_mic.setCurrentIndex(sel_mic)

        def_spk_lbl = f"Par défaut (Windows) — {def_out_name}" if def_out_name else t("tts.speaker_default")
        self._cmb_speaker.addItem(def_spk_lbl, "")
        sel_spk = 0
        for dev in outs:
            self._cmb_speaker.addItem(dev["name"], dev["name"])
            if cur_spk and dev["name"] == cur_spk:
                sel_spk = self._cmb_speaker.count() - 1
        self._cmb_speaker.setCurrentIndex(sel_spk)
        self._loading = was

    def _on_gate_changed(self, v: int) -> None:
        thresh = round(v / 1000.0, 3)
        self._lbl_gate_val.setText(f"{v}")
        self._auto_save("stt", "vad_threshold", thresh)

    def _on_stt_engine_changed(self) -> None:
        eng = self._cmb_stt_engine.currentData() or "google"
        self._cmb_whisper_model.setEnabled(eng == "whisper")
        self._auto_save("stt", "engine", eng)

    def _toggle_mic_test(self) -> None:
        if self._is_testing_mic:
            self.stop_mic_test()
        else:
            dev_idx = resolve_input_device(self._cmb_mic.currentData() or "")
            out_idx = resolve_output_device(self._cmb_speaker.currentData() or "")
            self._mic_transcript_pending = ""
            self._lbl_mic_live_text.setText("Parlez dans votre micro pour tester la détection en direct...")
            self._mic_tester = MicTester(
                on_level=lambda lv: setattr(self, "_mic_level_pending", lv),
                on_transcript=lambda txt: setattr(self, "_mic_transcript_pending", txt),
            )
            try:
                self._mic_tester.start(device_index=dev_idx, echo=True, output_device_index=out_idx)
                self._is_testing_mic = True
                self._mic_waveform.set_active(True)
                self._mic_ui_timer.start()
                self._btn_test_mic.setProperty("active", "true")
                self._btn_test_mic.style().unpolish(self._btn_test_mic)
                self._btn_test_mic.style().polish(self._btn_test_mic)
                self._btn_test_mic.setIcon(svg_icon("stop", "#FFFFFF", 16))
            except Exception as e:
                conversation_logger.log_exception("toggle_mic_test", e)
                self._show_error_popup(f"Erreur microphone : {e}")

    def stop_mic_test(self) -> None:
        p = get_palette()
        self._is_testing_mic = False
        self._mic_ui_timer.stop()
        if self._mic_tester:
            self._mic_tester.stop()
            self._mic_tester = None
        if hasattr(self, "_mic_waveform"):
            self._mic_waveform.set_active(False)
            self._btn_test_mic.setProperty("active", "false")
            self._btn_test_mic.style().unpolish(self._btn_test_mic)
            self._btn_test_mic.style().polish(self._btn_test_mic)
            self._btn_test_mic.setIcon(svg_icon("mic", p["text"], 16))

    def _flush_mic_level(self) -> None:
        if self._is_testing_mic:
            self._mic_waveform.push_level(self._mic_level_pending)
            if self._mic_transcript_pending:
                self._lbl_mic_live_text.setText(f"« {self._mic_transcript_pending} »")

    # ------------------------------------------------------------------
    # Page 5: Synthèse vocale (Edge Neural, Windows SAPI5, Google TTS)
    # ------------------------------------------------------------------

    def _build_tts_page(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(14)
        self._page_layouts.append(layout)

        box = QGroupBox(t("settings.tab.tts"))
        form = QFormLayout(box)
        form.setSpacing(12)
        self._form_layouts.append(form)

        self._cmb_tts_engine = QComboBox()
        self._cmb_tts_engine.addItem("Microsoft Edge Neural (Voix naturelle classique)", "edge")
        self._cmb_tts_engine.addItem("Windows SAPI5 (Hors ligne natif)", "sapi")
        self._cmb_tts_engine.addItem("Google TTS (En ligne multilingue)", "google")
        self._cmb_tts_engine.currentIndexChanged.connect(self._on_tts_engine_changed)
        form.addRow(self._icon_label_row("cpu", t("tts.engine")), self._cmb_tts_engine)

        self._cmb_tts_voice = QComboBox()
        self._cmb_tts_voice.currentIndexChanged.connect(
            lambda: self._auto_save("tts", "voice", self._cmb_tts_voice.currentData() or "fr-FR-DeniseNeural")
        )
        form.addRow(self._icon_label_row("volume", t("tts.voice")), self._cmb_tts_voice)

        sp_row = QHBoxLayout()
        self._sld_rate = QSlider(Qt.Orientation.Horizontal)
        self._sld_rate.setRange(-20, 60)
        self._sld_rate.valueChanged.connect(self._on_rate_changed)
        self._lbl_rate_val = QLabel("+25%")
        sp_row.addWidget(self._sld_rate, 1)
        sp_row.addWidget(self._lbl_rate_val)
        form.addRow(self._icon_label_row("tachometer", t("tts.speed")), sp_row)

        pi_row = QHBoxLayout()
        self._sld_pitch = QSlider(Qt.Orientation.Horizontal)
        self._sld_pitch.setRange(-50, 50)
        self._sld_pitch.valueChanged.connect(self._on_pitch_changed)
        self._lbl_pitch_val = QLabel("+0Hz")
        pi_row.addWidget(self._sld_pitch, 1)
        pi_row.addWidget(self._lbl_pitch_val)
        form.addRow(self._icon_label_row("waveform", "Hauteur (Pitch)"), pi_row)

        vol_row = QHBoxLayout()
        self._sld_volume = QSlider(Qt.Orientation.Horizontal)
        self._sld_volume.setRange(0, 100)
        self._sld_volume.valueChanged.connect(self._on_volume_changed)
        self._lbl_vol_val = QLabel("100%")
        vol_row.addWidget(self._sld_volume, 1)
        vol_row.addWidget(self._lbl_vol_val)
        form.addRow(self._icon_label_row("volume", "Volume"), vol_row)

        self._cmb_speaker = QComboBox()
        self._cmb_speaker.addItem(t("tts.speaker_default"), "")
        self._cmb_speaker.currentIndexChanged.connect(
            lambda: self._auto_save("tts", "output_device", self._cmb_speaker.currentData() or "")
        )
        form.addRow(self._icon_label_row("speaker", t("tts.speaker")), self._cmb_speaker)

        btn_test = QPushButton(t("tts.test_voice"))
        btn_test.setObjectName("primary")
        btn_test.setIcon(svg_icon("volume", "#FFFFFF", 15))
        btn_test.clicked.connect(self._on_test_tts)
        form.addRow("", btn_test)

        layout.addWidget(box)
        layout.addStretch()
        return w

    def _on_tts_engine_changed(self) -> None:
        eng = self._cmb_tts_engine.currentData() or "edge"
        if not self._loading:
            config.set("tts", "engine", value=eng)
            conversation_logger.log_event("SETTING", "tts.engine", eng)
        self._populate_tts_voices()

    def _populate_tts_voices(self) -> None:
        was_loading = self._loading
        self._loading = True
        eng = self._cmb_tts_engine.currentData() or "edge"
        cur = config.get("tts", "voice", default="fr-FR-DeniseNeural")
        self._cmb_tts_voice.clear()
        for vid, label in list_voices_for_engine(eng):
            self._cmb_tts_voice.addItem(label, vid)
        idx = self._cmb_tts_voice.findData(cur)
        if idx >= 0:
            self._cmb_tts_voice.setCurrentIndex(idx)
        elif self._cmb_tts_voice.count() > 0:
            # Automatically switch saved voice to a valid voice for the newly picked engine!
            self._cmb_tts_voice.setCurrentIndex(0)
            if not was_loading:
                config.set("tts", "voice", value=self._cmb_tts_voice.currentData())
        self._loading = was_loading

    def _on_rate_changed(self, v: int) -> None:
        txt = f"{'+' if v >= 0 else ''}{v}%"
        self._lbl_rate_val.setText(txt)
        self._auto_save("tts", "rate", txt)

    def _on_pitch_changed(self, v: int) -> None:
        txt = f"{'+' if v >= 0 else ''}{v}Hz"
        self._lbl_pitch_val.setText(txt)
        self._auto_save("tts", "pitch", txt)

    def _on_volume_changed(self, v: int) -> None:
        self._lbl_vol_val.setText(f"{v}%")
        self._auto_save("tts", "volume", v)

    def _on_test_tts(self) -> None:
        sample = t("tts.test_sample")
        conversation_logger.log_event("TTS", "Test voice clicked", sample)
        loop = asyncio.new_event_loop()

        def _bg() -> None:
            asyncio.set_event_loop(loop)
            err = ""
            try:
                loop.run_until_complete(tts_player.speak_test(sample))
            except Exception as e:
                err = str(e)
            finally:
                loop.close()
            if err:
                self._sig_tts_err.emit(err)

        threading.Thread(target=_bg, daemon=True).start()

    # ------------------------------------------------------------------
    # Page 6: Historique des conversations (séparé des Logs)
    # ------------------------------------------------------------------

    def _build_history_page(self) -> QWidget:
        p = get_palette()
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(12)
        self._page_layouts.append(layout)

        hdr = QLabel(f"<b>{t('log.conversations_title')}</b>")
        hdr.setObjectName("section_title")
        layout.addWidget(hdr)

        act_row = QHBoxLayout()
        act_row.setSpacing(8)
        self._cmb_conv_history = QComboBox()
        self._cmb_conv_history.setMinimumWidth(140)
        act_row.addWidget(self._cmb_conv_history, 1)

        btn_export = QPushButton("Tout exporter")
        btn_export.setIcon(svg_icon("download", p["text"], 14))
        btn_export.clicked.connect(self._on_export_all_convs)
        act_row.addWidget(btn_export)

        btn_del_all = QPushButton(t("log.delete_all_convs"))
        btn_del_all.setIcon(svg_icon("trash", p["danger"], 14))
        btn_del_all.clicked.connect(self._on_delete_all_convs)
        act_row.addWidget(btn_del_all)
        layout.addLayout(act_row)

        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._hist_list_wrap = QWidget()
        self._hist_list_wrap.setStyleSheet("background: transparent;")
        self._hist_list_l = QVBoxLayout(self._hist_list_wrap)
        self._hist_list_l.setContentsMargins(0, 0, 4, 0)
        self._hist_list_l.setSpacing(6)
        self._hist_list_l.addStretch()
        sc.setWidget(self._hist_list_wrap)
        layout.addWidget(sc, 1)
        return w

    def _on_export_all_convs(self) -> None:
        import json
        convs = conversation_logger.list_conversations(limit=500)
        if not convs:
            QMessageBox.information(self, t("log.conversations_title"), t("main.history_empty"))
            return
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            "Exporter toutes les conversations",
            str(Path.home() / "Aizgere_conversations.json"),
            "JSON (*.json);;Markdown (*.md)",
        )
        if not out_path:
            return
        full_items = [conversation_logger.load_conversation(c["id"]) for c in convs]
        full_items = [x for x in full_items if x]
        if out_path.lower().endswith(".md"):
            lines = ["# Aizgere — Historique des conversations\n"]
            for it in full_items:
                lines.append(f"\n## {it.get('title', it.get('id'))}\n")
                for m in it.get("messages", []):
                    lines.append(f"**{m.get('role', 'user')}:** {m.get('text', '')}\n")
            Path(out_path).write_text("\n".join(lines), encoding="utf-8")
        else:
            Path(out_path).write_text(json.dumps(full_items, ensure_ascii=False, indent=2), encoding="utf-8")
        conversation_logger.log_event("HISTORY", "Exported all conversations", out_path)
        QMessageBox.information(self, t("app.name"), f"Export réussi : {out_path}")

    # ------------------------------------------------------------------
    # Page 7: Log (Derniers logs, logs par date & lecteur coloré)
    # ------------------------------------------------------------------

    def _build_log_page(self) -> QWidget:
        p = get_palette()
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(12)
        self._page_layouts.append(layout)

        self._chk_log_enabled = ToggleSwitch(t("log.enabled"))
        self._chk_log_enabled.toggled.connect(lambda v: self._auto_save("logging", "enabled", v))
        layout.addWidget(self._chk_log_enabled)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self._cmb_log_file = QComboBox()
        self._cmb_log_file.setMinimumWidth(140)
        self._cmb_log_file.currentIndexChanged.connect(self._refresh_logs_view)
        btn_row.addWidget(self._cmb_log_file, 1)

        btn_open = QPushButton()
        btn_open.setFixedSize(34, 32)
        btn_open.setToolTip(t("log.open_folder"))
        btn_open.setIcon(svg_icon("folder-open", p["text"], 15))
        btn_open.clicked.connect(self._open_logs_folder)
        btn_row.addWidget(btn_open)

        btn_ref = QPushButton()
        btn_ref.setFixedSize(34, 32)
        btn_ref.setToolTip("Actualiser")
        btn_ref.setIcon(svg_icon("refresh", p["text"], 15))
        btn_ref.clicked.connect(lambda: (self._populate_log_files(), self._refresh_logs_view()))
        btn_row.addWidget(btn_ref)

        self._btn_report_bug = QPushButton(t("log.report_bug"))
        self._btn_report_bug.setIcon(svg_icon("shield", p["text_muted"], 15))
        self._btn_report_bug.clicked.connect(self._open_bug_report)
        btn_row.addWidget(self._btn_report_bug)
        layout.addLayout(btn_row)

        layout.addWidget(QLabel(t("log.recent")))
        self._txt_logs = QPlainTextEdit()
        self._txt_logs.setReadOnly(True)
        self._txt_logs.setStyleSheet("font-family: Consolas, monospace; font-size: 12px;")
        self._log_highlighter = _LogColorHighlighter(self._txt_logs.document())
        layout.addWidget(self._txt_logs, 1)
        return w

    def _populate_conv_history(self) -> None:
        if not hasattr(self, "_cmb_conv_history"):
            return
        p = get_palette()
        self._cmb_conv_history.clear()
        convs = conversation_logger.list_conversations(limit=100)
        if hasattr(self, "_hist_list_l"):
            while self._hist_list_l.count():
                it = self._hist_list_l.takeAt(0)
                if it and it.widget():
                    it.widget().deleteLater()
        if not convs:
            self._cmb_conv_history.addItem(t("main.history_empty"), "")
            if hasattr(self, "_hist_list_l"):
                lbl = QLabel(t("main.history_empty"))
                lbl.setObjectName("muted")
                lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self._hist_list_l.addWidget(lbl)
                self._hist_list_l.addStretch()
            return
        for item in convs:
            self._cmb_conv_history.addItem(f"{item['title']} ({item['count']})", item["id"])
            if hasattr(self, "_hist_list_l"):
                card = QFrame()
                card.setObjectName("card")
                cl = QHBoxLayout(card)
                cl.setContentsMargins(10, 8, 10, 8)
                cl.setSpacing(8)
                lbl = QLabel(f"<b>{item['title']}</b> <span style='color:{p['text_muted']};font-size:11px;'>({item['count']} msg)</span>")
                lbl.setWordWrap(True)
                cl.addWidget(lbl, 1)
                bdel = QPushButton()
                bdel.setObjectName("ghost_icon")
                bdel.setFixedSize(26, 26)
                bdel.setToolTip(t("log.delete_conv"))
                bdel.setIcon(svg_icon("trash", p["danger"], 14))
                bdel.clicked.connect(lambda _=False, cid=item["id"]: (conversation_logger.delete_conversation(cid), self._populate_conv_history()))
                cl.addWidget(bdel)
                self._hist_list_l.addWidget(card)
        if hasattr(self, "_hist_list_l"):
            self._hist_list_l.addStretch()

    def _on_delete_selected_conv(self) -> None:
        cid = self._cmb_conv_history.currentData() or ""
        if cid and conversation_logger.delete_conversation(cid):
            conversation_logger.log_event("LOG", "Deleted conversation", cid)
            self._populate_conv_history()

    def _on_delete_all_convs(self) -> None:
        reply = QMessageBox.question(self, t("log.conversations_title"), t("log.confirm_delete_all"))
        if reply == QMessageBox.StandardButton.Yes:
            n = conversation_logger.delete_all_conversations()
            conversation_logger.log_event("LOG", "Deleted all conversations", str(n))
            self._populate_conv_history()

    def _populate_log_files(self) -> None:
        if not hasattr(self, "_cmb_log_file"):
            return
        cur = self._cmb_log_file.currentData()
        self._cmb_log_file.blockSignals(True)
        self._cmb_log_file.clear()
        log_dir = Path(config.get("logging", "log_dir", default=str(DATA_DIR / "logs")))
        last_logs = log_dir / "last_logs.log"
        actions_log = log_dir / "actions.log"
        self._cmb_log_file.addItem("last_logs.log (Dernière session)", str(last_logs))
        self._cmb_log_file.addItem("actions.log (Journal complet)", str(actions_log))
        if log_dir.exists():
            for lf in sorted(log_dir.glob("20*.log"), reverse=True)[:60]:
                self._cmb_log_file.addItem(f"Date : {lf.stem}", str(lf))
        sess_dir = log_dir / "sessions"
        if sess_dir.exists():
            for md in sorted(sess_dir.glob("*.md"), reverse=True)[:40]:
                self._cmb_log_file.addItem(f"Session: {md.name}", str(md))
        if cur:
            idx = self._cmb_log_file.findData(cur)
            if idx >= 0:
                self._cmb_log_file.setCurrentIndex(idx)
        self._cmb_log_file.blockSignals(False)

    def _refresh_logs_view(self) -> None:
        txt = ""
        if hasattr(self, "_cmb_log_file") and self._cmb_log_file.currentData():
            sel = Path(self._cmb_log_file.currentData())
            if sel.exists():
                try:
                    lines = sel.read_text(encoding="utf-8", errors="ignore").splitlines()
                    txt = "\n".join(lines[-250:])
                except Exception:
                    txt = ""
        if not txt:
            txt = conversation_logger.get_recent_logs_text()
        self._txt_logs.setPlainText(txt or t("log.empty"))
        sb = self._txt_logs.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _open_bug_report(self) -> None:
        log_dir = Path(config.get("logging", "log_dir", default=str(DATA_DIR / "logs")))
        actions_log = log_dir / "actions.log"
        err_lines: list[str] = []
        if actions_log.exists():
            try:
                all_lines = actions_log.read_text(encoding="utf-8", errors="ignore").splitlines()
                err_lines = [ln for ln in all_lines if any(k in ln for k in ("[ERROR]", "[FAIL]", "[CRASH]"))][-15:]
                if not err_lines:
                    err_lines = all_lines[-10:]
            except Exception:
                pass
        snippet = "\n".join(err_lines)
        body = (
            f"**Version:** Aizgere v{APP_VERSION} ({sys.platform})\n\n"
            f"**Description:**\n(Décrivez le problème ici)\n\n"
            f"**Derniers logs (`actions.log`):**\n```\n{snippet or 'Aucun log récent'}\n```"
        )
        url = (
            "https://github.com/Pinou007/Aizgere/issues/new?"
            + urllib.parse.urlencode({"title": f"[Bug] Aizgere v{APP_VERSION}", "body": body})
        )
        webbrowser.open(url)

    def _open_logs_folder(self) -> None:
        log_dir = Path(config.get("logging", "log_dir", default=str(DATA_DIR / "logs")))
        log_dir.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(str(log_dir))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", str(log_dir)])

    _UPDATED_CREDITS_TEXT = (
        "Aizgere v2.2.0 — Développé par Pinou007 avec l'assistance de l'IA.\n\n"
        "Architecture modulaire 100% portable (AizgereData/) :\n"
        "• Interface & Design : Python 3 + PyQt6, chat transparent sans cadre, HUD flottant multi-écrans (grille 3×3) & Acrylique Windows natif\n"
        "• Thèmes : Sélecteur Système / Clair / Sombre & pastilles circulaires (Pure White, Ivory, OLED, Nord, Aurora, Ocean, Forest, Lavender, Sepia, Slate)\n"
        "• Langues & Accessibilité : 44 langues intégrées, Plus Jakarta Sans & mode OpenDyslexic\n"
        "• Reconnaissance vocale (STT) : Google Speech Recognition, Vosk Neural Streaming (local), faster-whisper (local) & Windows Speech\n"
        "• Synthèse vocale (TTS) : Microsoft Edge Neural, Windows SAPI5 (hors ligne) & Google TTS\n"
        "• Backends IA : Google Antigravity CLI (agy) & Anthropic Claude CLI (claude)\n"
        "• Intégration Windows : Icône EXE/barre des tâches dédiée, Jump List native & assistant d'installation/réparation/désinstallation\n"
        "• Contact : contact@pinou007.fr — Open Source (usage commercial soumis à autorisation)"
    )

    def _build_terms_page(self) -> QWidget:
        p = get_palette()
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(14)
        self._page_layouts.append(layout)

        self._terms_title = QLabel(t("terms.title"))
        self._terms_title.setObjectName("section_title")
        layout.addWidget(self._terms_title)

        card_aiz = QFrame()
        card_aiz.setObjectName("card")
        ca_l = QVBoxLayout(card_aiz)
        ca_l.setContentsMargins(18, 16, 18, 16)
        ca_l.setSpacing(8)
        ca_hdr = QLabel(f"<b>{t('terms.aizgere_title')}</b>")
        ca_hdr.setStyleSheet("background: transparent; border: none;")
        ca_l.addWidget(ca_hdr)

        doc_path = Path(__file__).resolve().parents[3] / ".documentation" / "CONDITIONS_UTILISATION_RGPD.md"
        terms_text = (
            doc_path.read_text(encoding="utf-8", errors="ignore")
            if doc_path.exists()
            else (
                "# Conditions d'Utilisation & RGPD — Aizgere\n\n"
                "Aizgere (Pinou007) — Open Source sans collecte de données (RGPD). "
                "Utilisation commerciale interdite sans accord préalable à `contact@pinou007.fr`."
            )
        )
        tabs = QTabWidget()
        local_tab = QWidget()
        lt_l = QVBoxLayout(local_tab)
        lt_l.setContentsMargins(8, 8, 8, 8)
        self._terms_view = QTextBrowser()
        self._terms_view.setOpenExternalLinks(True)
        self._terms_view.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
            | Qt.TextInteractionFlag.LinksAccessibleByMouse
        )
        self._terms_view.setMarkdown(self._load_localized_terms())
        self._terms_view.setMinimumHeight(240)
        lt_l.addWidget(self._terms_view)
        tabs.addTab(local_tab, "Conditions locales")

        online_tab = QWidget()
        ot_l = QVBoxLayout(online_tab)
        ot_l.setContentsMargins(10, 10, 10, 10)
        ot_l.setSpacing(8)
        self._online_terms_view = QTextBrowser()
        self._online_terms_view.setOpenExternalLinks(True)
        self._online_terms_view.setMarkdown("Chargement des conditions depuis GitHub...")
        ot_l.addWidget(self._online_terms_view, 1)

        ot_btns = QHBoxLayout()
        btn_fetch_gh = QPushButton("Actualiser depuis GitHub")
        btn_fetch_gh.setIcon(svg_icon("refresh", p["text"], 14))
        btn_fetch_gh.clicked.connect(self._fetch_online_terms_async)
        ot_btns.addWidget(btn_fetch_gh)
        btn_open_doc = QPushButton(t("terms.open_full_doc"))
        btn_open_doc.setIcon(svg_icon("globe", p["text"], 14))
        btn_open_doc.clicked.connect(lambda: webbrowser.open("https://github.com/Pinou007/Aizgere/blob/main/.documentation/CONDITIONS_UTILISATION_RGPD.md"))
        ot_btns.addWidget(btn_open_doc)
        ot_btns.addStretch()
        ot_l.addLayout(ot_btns)
        tabs.addTab(online_tab, "GitHub en ligne")

        # Antigravity Terms Tab
        agy_tab = QWidget()
        ag_l = QVBoxLayout(agy_tab)
        ag_l.setContentsMargins(10, 10, 10, 10)
        ag_view = QTextBrowser()
        ag_view.setOpenExternalLinks(True)
        ag_view.setMarkdown(
            "# Google Antigravity CLI — Conditions d'utilisation\n\n"
            "L'utilisation du moteur **Google Antigravity (`agy`)** via Aizgere est régie par les conditions de service Google, "
            "les politiques d'usage acceptable et les limites de quota propres à votre compte Google.\n\n"
            "- [Accéder au site officiel Google Antigravity](https://antigravity.google.com)\n"
            "- [Conditions d'utilisation Google](https://policies.google.com/terms)"
        )
        ag_l.addWidget(ag_view, 1)
        btn_ag = QPushButton("Ouvrir les conditions Antigravity")
        btn_ag.setIcon(svg_icon("globe", p["text"], 14))
        btn_ag.clicked.connect(lambda: webbrowser.open("https://antigravity.google.com"))
        ag_l.addWidget(btn_ag, alignment=Qt.AlignmentFlag.AlignLeft)
        tabs.addTab(agy_tab, "Antigravity")

        # Claude (Anthropic) Terms Tab
        cl_tab = QWidget()
        cl_l = QVBoxLayout(cl_tab)
        cl_l.setContentsMargins(10, 10, 10, 10)
        cl_view = QTextBrowser()
        cl_view.setOpenExternalLinks(True)
        cl_view.setMarkdown(
            "# Anthropic Claude Code — Conditions d'utilisation\n\n"
            "L'utilisation du moteur **Claude Code (`claude`)** via Aizgere est régie par les Consumer Terms / Commercial Terms "
            "et l'Acceptable Use Policy d'Anthropic.\n\n"
            "- [Conditions d'utilisation Anthropic](https://www.anthropic.com/legal/consumer-terms)\n"
            "- [Politique de confidentialité Anthropic](https://www.anthropic.com/legal/privacy)"
        )
        cl_l.addWidget(cl_view, 1)
        btn_cl = QPushButton("Ouvrir les conditions Claude (Anthropic)")
        btn_cl.setIcon(svg_icon("globe", p["text"], 14))
        btn_cl.clicked.connect(lambda: webbrowser.open("https://www.anthropic.com/legal/consumer-terms"))
        cl_l.addWidget(btn_cl, alignment=Qt.AlignmentFlag.AlignLeft)
        tabs.addTab(cl_tab, "Claude (Anthropic)")

        self._fetch_online_terms_async()

        ca_l.addWidget(tabs, 1)
        layout.addWidget(card_aiz, 1)

        card_3p = QFrame()
        card_3p.setObjectName("card")
        c3_l = QVBoxLayout(card_3p)
        c3_l.setContentsMargins(18, 12, 18, 12)
        c3_l.setSpacing(6)
        c3_hdr = QLabel(f"<b>{t('terms.third_party_title')}</b>")
        c3_hdr.setStyleSheet("background: transparent; border: none;")
        c3_l.addWidget(c3_hdr)

        third_party_items = (
            "• Google Antigravity CLI (agy) — Soumis aux conditions de service et limites de quota Google Antigravity.\n"
            "• Anthropic Claude Code CLI (claude) — Soumis aux Conditions d'utilisation et règles d'usage Anthropic.\n"
            "• Reconnaissance & Synthèse vocale (Google Speech, Edge Neural, Google TTS, Windows SAPI5, Vosk, faster-whisper) — Soumis à leurs licences et conditions respectives.\n"
            "• Interface & Assets : PyQt6 (GPL/LGPL), Plus Jakarta Sans (SIL OFL), OpenDyslexic (SIL OFL), Boxicons (MIT)."
        )
        lbl_3p = QLabel(third_party_items)
        lbl_3p.setWordWrap(True)
        lbl_3p.setStyleSheet("line-height: 1.45; background: transparent; border: none; font-size: 12px;")
        c3_l.addWidget(lbl_3p)
        layout.addWidget(card_3p)
        return w

    def _fetch_online_terms_async(self) -> None:
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return
        url = "https://raw.githubusercontent.com/Pinou007/Aizgere/main/.documentation/CONDITIONS_UTILISATION_RGPD.md"

        def _bg() -> None:
            import urllib.request
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Aizgere-App"})
                with urllib.request.urlopen(req, timeout=5) as resp:
                    txt = resp.read().decode("utf-8", errors="replace")
                self._sig_online_terms_loaded.emit(True, txt)
            except Exception as e:
                self._sig_online_terms_loaded.emit(False, str(e))

        threading.Thread(target=_bg, daemon=True).start()

    def _on_online_terms_loaded(self, ok: bool, content: str) -> None:
        if not hasattr(self, "_online_terms_view"):
            return
        if ok and content.strip():
            self._online_terms_view.setMarkdown(content)
        else:
            self._online_terms_view.setMarkdown(
                "### Impossible de se connecter à la page GitHub\n\n"
                "Le dépôt est actuellement privé ou votre connexion est indisponible.\n\n"
                "- [Accéder à la page sur GitHub](https://github.com/Pinou007/Aizgere/blob/main/.documentation/CONDITIONS_UTILISATION_RGPD.md)"
            )

    def _load_localized_terms(self) -> str:
        import json
        tp = ASSETS_DIR / "terms_i18n.json"
        if tp.exists():
            try:
                data = json.loads(tp.read_text(encoding="utf-8", errors="ignore"))
                lang = str(config.get("general", "language", default="fr") or "fr").lower()
                if lang in data:
                    return str(data[lang])
                if "en" in data:
                    return str(data["en"])
            except Exception:
                pass
        doc_path = Path(__file__).resolve().parents[3] / ".documentation" / "CONDITIONS_UTILISATION_RGPD.md"
        if doc_path.exists():
            return doc_path.read_text(encoding="utf-8", errors="ignore")
        return "# Terms — Aizgere\n\nPinou007 (`contact@pinou007.fr`)"

    def _build_credits_page(self) -> QWidget:
        p = get_palette()
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(14)
        self._page_layouts.append(layout)

        self._credits_title = QLabel(t("credits.title"))
        self._credits_title.setObjectName("section_title")
        layout.addWidget(self._credits_title)

        hero = QFrame()
        hero.setObjectName("card")
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(20, 18, 20, 18)
        hl.setSpacing(16)
        self._egg_clicks = 0
        logo_btn = QPushButton()
        logo_btn.setObjectName("ghost_icon")
        logo_btn.setFixedSize(68, 68)
        logo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        lp = ASSETS_DIR / "icon.png"
        if lp.exists():
            logo_btn.setIcon(QIcon(QPixmap(str(lp)).scaled(60, 60, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)))
            logo_btn.setIconSize(QSize(60, 60))
        hl.addWidget(logo_btn)
        htxt = QVBoxLayout()
        htxt.addWidget(QLabel(f"<span style='font-size:18px;font-weight:700;'>{t('app.name')}</span>  •  <span style='color:{p['accent']};font-weight:700;'>v{APP_VERSION}</span>"))
        self._credits_sub = QLabel("Créé par Pinou007 avec l'assistance de l'IA  •  contact@pinou007.fr")
        self._credits_sub.setObjectName("muted")
        self._credits_sub.setWordWrap(True)
        htxt.addWidget(self._credits_sub)
        hl.addLayout(htxt, 1)

        def _on_logo_egg() -> None:
            self._egg_clicks += 1
            if self._egg_clicks >= 5:
                self._egg_clicks = 0
                self._credits_sub.setText("✨ Easter Egg débloqué ! Merci d'utiliser Aizgere au quotidien — Pinou007 🧡")
                self._credits_sub.setStyleSheet(f"color: {get_palette()['accent']}; font-weight: 600;")

        logo_btn.clicked.connect(_on_logo_egg)

        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            from PyQt6.QtCore import QPropertyAnimation as _QPA, QEasingCurve as _QEC
            from PyQt6.QtWidgets import QGraphicsOpacityEffect as _GOE
            eff = _GOE(logo_btn)
            logo_btn.setGraphicsEffect(eff)
            pulse = _QPA(eff, b"opacity", self)
            pulse.setDuration(2200)
            pulse.setStartValue(0.72)
            pulse.setEndValue(1.0)
            pulse.setEasingCurve(_QEC.Type.InOutSine)
            pulse.setLoopCount(-1)
            self._credits_pulse = pulse
            pulse.start()

        btn_sup = QPushButton(t("footer.support"))
        btn_sup.setObjectName("primary")
        btn_sup.setIcon(svg_icon("heart", "#FFFFFF", 15))
        btn_sup.clicked.connect(lambda: (conversation_logger.log_event("UI", "Credits Support click"), webbrowser.open(PAYPAL_URL)))
        hl.addWidget(btn_sup)
        layout.addWidget(hero)

        soc_card = QFrame()
        soc_card.setObjectName("card")
        sl = QVBoxLayout(soc_card)
        sl.setContentsMargins(20, 14, 20, 14)
        sl.setSpacing(10)
        sl.addWidget(QLabel(f"<b>{t('credits.socials')}</b>"))
        soc_btns = QHBoxLayout()
        soc_btns.setSpacing(6)
        self._credits_social_buttons: list[tuple[QPushButton, str]] = []
        self._credits_social_meta: list[tuple[QPushButton, str, str]] = []
        for icon_key, tip, url in SOCIAL_LINKS:
            sb = QPushButton("" if self._compact_mode else tip)
            sb.setToolTip(tip)
            sb.setIcon(svg_icon(icon_key, p["text"], 15))
            sb.clicked.connect(lambda _, u=url, k=icon_key: (conversation_logger.log_event("UI", f"Credits social {k}"), webbrowser.open(u)))
            self._credits_social_buttons.append((sb, icon_key))
            self._credits_social_meta.append((sb, icon_key, tip))
            soc_btns.addWidget(sb)
        soc_btns.addStretch()
        soc_card_wrap = QWidget()
        soc_card_wrap.setLayout(soc_btns)
        sl.addWidget(soc_card_wrap)
        layout.addWidget(soc_card)

        card = QFrame()
        card.setObjectName("card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(20, 18, 20, 18)
        self._credits_body = QLabel(self._UPDATED_CREDITS_TEXT)
        self._credits_body.setWordWrap(True)
        self._credits_body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._credits_body.setStyleSheet("line-height: 1.55; background: transparent; border: none;")
        cl.addWidget(self._credits_body)
        layout.addWidget(card)
        layout.addStretch()
        return w

    # ------------------------------------------------------------------
    # Load & Refresh
    # ------------------------------------------------------------------

    def load_values(self) -> None:
        self._loading = True
        try:
            idx = self._cmb_lang.findData(config.get("general", "language", default="en"))
            if idx >= 0:
                self._cmb_lang.setCurrentIndex(idx)
            theme_val = str(config.get("general", "theme", default="auto"))
            theme_val = _THEME_ALIASES.get(theme_val, theme_val)
            self._theme_picker.set_theme(theme_val)
            self._chk_acrylic.setChecked(bool(config.get("general", "acrylic", default=True)))
            self._chk_acrylic_topbar.setChecked(bool(config.get("general", "acrylic_topbar", default=True)))
            op = max(0, min(100, int(config.get("general", "acrylic_opacity", default=80))))
            self._sld_opacity.setValue(op)
            self._lbl_opacity.setText(f"{op}%")
            bl = int(config.get("general", "acrylic_blur", default=65))
            self._sld_blur.setValue(bl)
            self._lbl_blur.setText(f"{bl}%")

            self._chk_animations.setChecked(bool(config.get("general", "animations", default=True)))
            self._chk_dyslexic.setChecked(bool(config.get("general", "open_dyslexic", default=False)))
            self._chk_startup.setChecked(bool(config.get("general", "launch_at_startup", default=True)))
            self._chk_start_minimized.setChecked(bool(config.get("general", "start_minimized", default=True)))
            self._chk_show_quota.setChecked(bool(config.get("ui", "show_quota", default=True)))
            idx = self._cmb_hud_screen.findData(str(config.get("ui", "hud_screen", default="primary")))
            if idx >= 0:
                self._cmb_hud_screen.setCurrentIndex(idx)
            self._hud_grid.set_position(str(config.get("ui", "hud_position", default="top_center")))
            self._chk_auto_update.setChecked(bool(config.get("general", "auto_update", default=True)))

            self._txt_base_dir.setText(str(config.get("workspace", "base_dir", default=str(DEFAULT_WORKSPACE_BASE))))
            self._chk_session_dir.setChecked(bool(config.get("workspace", "auto_create_session_dir", default=True)))
            self._chk_admin_mode.setChecked(bool(config.get("workspace", "admin_mode", default=True)))
            self._chk_run_as_admin.setChecked(bool(config.get("general", "run_as_admin", default=False)))

            self._chk_ptt.setChecked(bool(config.get("hotkey", "push_to_talk", default=False)))

            idx = self._cmb_backend.findData(config.get("backend", "active", default="antigravity"))
            if idx >= 0:
                self._cmb_backend.setCurrentIndex(idx)
            self._chk_enrich_ctx.setChecked(bool(config.get("prompt", "enrich_system_context", default=True)))
            self._txt_pre_prompt.setPlainText(config.get("prompt", "pre_prompt", default=""))
            for c in self._ai_cards:
                c.refresh_state()

            idx = self._cmb_stt_engine.findData(config.get("stt", "engine", default="google"))
            if idx >= 0:
                self._cmb_stt_engine.setCurrentIndex(idx)
            self._cmb_whisper_model.setEnabled(self._cmb_stt_engine.currentData() == "whisper")
            idx = self._cmb_whisper_model.findData(config.get("stt", "model", default="base"))
            if idx >= 0:
                self._cmb_whisper_model.setCurrentIndex(idx)
            idx = self._cmb_stt_lang.findData(config.get("stt", "language", default="fr"))
            if idx >= 0:
                self._cmb_stt_lang.setCurrentIndex(idx)
            self._spn_silence.setValue(int(config.get("stt", "silence_timeout_ms", default=2400)))
            gate_val = max(2, min(60, int(round(float(config.get("stt", "vad_threshold", default=0.012)) * 1000))))
            self._sld_gate.setValue(gate_val)
            self._lbl_gate_val.setText(f"{gate_val}")
            self._chk_auto_send.setChecked(bool(config.get("stt", "auto_send_after_speech", default=True)))
            self._chk_noise_red.setChecked(bool(config.get("stt", "noise_reduction", default=True)))
            self._chk_sound_cues.setChecked(bool(config.get("tts", "sound_effects", default=True)))

            idx = self._cmb_tts_engine.findData(config.get("tts", "engine", default="edge"))
            if idx >= 0:
                self._cmb_tts_engine.setCurrentIndex(idx)
            self._populate_tts_voices()

            rate_str = str(config.get("tts", "rate", default="+25%")).replace("%", "").replace("+", "")
            try:
                self._sld_rate.setValue(int(rate_str))
            except ValueError:
                self._sld_rate.setValue(25)

            pitch_str = str(config.get("tts", "pitch", default="+0Hz")).replace("Hz", "").replace("+", "")
            try:
                self._sld_pitch.setValue(int(pitch_str))
            except ValueError:
                self._sld_pitch.setValue(0)

            vol_val = _parse_volume_pct(config.get("tts", "volume", default=100))
            self._sld_volume.setValue(vol_val)
            self._lbl_vol_val.setText(f"{vol_val}%")

            self._chk_log_enabled.setChecked(bool(config.get("logging", "enabled", default=True)))
        finally:
            self._loading = False

    def refresh_labels(self) -> None:
        p = get_palette()
        is_rail = self._sidebar_mode == "rail"
        self._btn_back.setIcon(svg_icon("arrow-back", p["text"], 17))
        self._btn_back.setToolTip(f"{t('settings.close')} (Esc)")
        self._nav_title.setText(t("settings.title"))
        for btn, icon_name, key in self._nav_buttons:
            btn.setText("" if is_rail else t(key))
            btn.setToolTip(t(key))
            btn.setIcon(svg_icon(icon_name, p["accent"] if btn.isChecked() else p["text"], 16))
        for sbtn, key in self._social_buttons:
            sbtn.setIcon(svg_icon(key, p["text"], 15))
        for csbtn, key in getattr(self, "_credits_social_buttons", []):
            csbtn.setIcon(svg_icon(key, p["text"], 15))
        self._btn_support.setText("" if is_rail else t("footer.support"))
        self._btn_support.setToolTip(t("footer.support"))
        self._btn_support.setIcon(svg_icon("heart", p["accent"], 15))
        self._footer_info.setText(f"<b>{t('app.name')}</b>  •  {t('app.version_label', version=APP_VERSION)}")
        self._credits_title.setText(t("credits.title"))
        self._credits_body.setText(self._UPDATED_CREDITS_TEXT)
        if hasattr(self, "_terms_title"):
            self._terms_title.setText(t("terms.title"))
        if hasattr(self, "_terms_view"):
            self._terms_view.setMarkdown(self._load_localized_terms())
        if hasattr(self, "_theme_picker"):
            self._theme_picker._refresh_styles()
        if hasattr(self, "_hud_grid"):
            self._hud_grid.update()
        for c in self._ai_cards:
            c.refresh_state()
