"""
AiVoice — Ollama-Style First-Launch Onboarding Wizard

- Flat, sober layout (white/dark + orange accent)
- Colorful AI icons in Step 2 (grayscale only in main chat bottom-left!)
- Audio & Headset in Step 3: zero nested boxes, round orange mic-test button to the right
  of the waveform curve, and orange speaker test button with speaker icon.
"""

from __future__ import annotations

import asyncio
import sys
import threading
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.core.audio_devices import (
    get_default_device_names,
    list_input_devices,
    list_output_devices,
    play_sound_cue,
    resolve_input_device,
    resolve_output_device,
)
from app.core.cli_runner import list_backends
from app.core.config import config
from app.core.i18n import i18n, t
from app.core.logger import conversation_logger
from app.core.stt import MicTester
from app.core.tts import tts_player
from app.ui.theme import get_palette, svg_icon
from app.ui.widgets import AnimatedStack, InlineAIProviderCard, WaveformWidget, dispatch_to_main

_BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).parent.parent.parent))
ASSETS_DIR = _BASE_DIR / "assets"


class OnboardingView(QWidget):
    """3-step animated flat onboarding wizard."""

    completed = pyqtSignal()
    language_changed = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._mic_tester: Optional[MicTester] = None
        self._testing = False
        self._pending_level = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._flush_level)

        self._build_ui()

    def _icon_label(self, icon_name: str, text: str) -> QWidget:
        p = get_palette()
        row = QWidget()
        row.setAutoFillBackground(False)
        hl = QHBoxLayout(row)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(8)
        ic = QLabel()
        ic.setPixmap(svg_icon(icon_name, p["accent"], 17).pixmap(17, 17))
        hl.addWidget(ic)
        hl.addWidget(QLabel(text))
        return row

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(42, 26, 42, 24)
        root.setSpacing(16)

        self._stack = AnimatedStack()
        self._stack.addWidget(self._build_step1())
        self._stack.addWidget(self._build_step2())
        self._stack.addWidget(self._build_step3())
        root.addWidget(self._stack, 1)

        nav = QHBoxLayout()
        self._btn_skip = QPushButton(t("onboarding.skip"))
        self._btn_skip.clicked.connect(self._finish)
        nav.addWidget(self._btn_skip)

        nav.addStretch()

        self._btn_back = QPushButton(t("onboarding.back"))
        self._btn_back.hide()
        self._btn_back.clicked.connect(self._go_back)
        nav.addWidget(self._btn_back)

        self._btn_next = QPushButton(t("onboarding.next"))
        self._btn_next.setObjectName("primary")
        self._btn_next.setIcon(svg_icon("chevron-right", "#FFFFFF", 16))
        self._btn_next.clicked.connect(self._go_next)
        nav.addWidget(self._btn_next)

        root.addLayout(nav)

    def _build_step1(self) -> QWidget:
        w = QWidget()
        w.setAutoFillBackground(False)
        l = QVBoxLayout(w)
        l.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l.setSpacing(14)

        logo = QLabel()
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lp = ASSETS_DIR / "icon.png"
        if lp.exists():
            logo.setPixmap(QPixmap(str(lp)).scaled(80, 80, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        l.addWidget(logo)

        self._lbl_wtitle = QLabel(t("onboarding.welcome_title"))
        self._lbl_wtitle.setObjectName("hero_title")
        self._lbl_wtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l.addWidget(self._lbl_wtitle)

        self._lbl_wdesc = QLabel(t("onboarding.welcome_desc"))
        self._lbl_wdesc.setObjectName("muted")
        self._lbl_wdesc.setWordWrap(True)
        self._lbl_wdesc.setMaximumWidth(540)
        self._lbl_wdesc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l.addWidget(self._lbl_wdesc)

        l.addSpacing(8)
        self._lbl_lang = QLabel(t("onboarding.choose_lang"))
        self._lbl_lang.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l.addWidget(self._lbl_lang)

        self._cmb_lang = QComboBox()
        self._cmb_lang.setFixedWidth(280)
        for lang in i18n.available_languages():
            self._cmb_lang.addItem(f"{lang['native_name']} ({lang['code']})", lang["code"])
        idx = self._cmb_lang.findData(config.get("general", "language", default="en"))
        if idx >= 0:
            self._cmb_lang.setCurrentIndex(idx)
        self._cmb_lang.currentIndexChanged.connect(self._on_lang_picked)
        l.addWidget(self._cmb_lang, alignment=Qt.AlignmentFlag.AlignCenter)
        return w

    def _build_step2(self) -> QWidget:
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sc.viewport().setStyleSheet("background: transparent;")
        outer = QWidget()
        outer.setStyleSheet("background: transparent;")
        oh = QHBoxLayout(outer)
        oh.setContentsMargins(16, 12, 16, 12)
        oh.addStretch(1)

        w = QWidget()
        w.setStyleSheet("background: transparent;")
        w.setMaximumWidth(600)
        w.setMinimumWidth(360)
        l = QVBoxLayout(w)
        l.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        l.setSpacing(10)

        self._lbl_ai_title = QLabel(t("onboarding.step_ai"))
        self._lbl_ai_title.setObjectName("hero_title")
        self._lbl_ai_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l.addWidget(self._lbl_ai_title)

        self._lbl_ai_desc = QLabel(t("onboarding.step_ai_desc"))
        self._lbl_ai_desc.setObjectName("muted")
        self._lbl_ai_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_ai_desc.setWordWrap(True)
        l.addWidget(self._lbl_ai_desc)

        # Full color brand icons in Onboarding (Antigravity, Claude Code & Local ~8 GB RAM Ollama LLM)
        for backend in list_backends(visible_only=True):
            card = InlineAIProviderCard(backend, grayscale_icons=False)
            card.error_occurred.connect(lambda msg: QMessageBox.critical(self, "Une erreur est survenue", msg))
            l.addWidget(card)

        oh.addWidget(w, 4)
        oh.addStretch(1)
        sc.setWidget(outer)
        return sc

    def _build_step3(self) -> QWidget:
        w = QWidget()
        w.setAutoFillBackground(False)
        l = QVBoxLayout(w)
        l.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l.setSpacing(16)

        self._lbl_au_title = QLabel(t("onboarding.step_audio"))
        self._lbl_au_title.setObjectName("hero_title")
        self._lbl_au_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l.addWidget(self._lbl_au_title)

        self._lbl_au_desc = QLabel(t("onboarding.step_audio_desc"))
        self._lbl_au_desc.setObjectName("muted")
        self._lbl_au_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l.addWidget(self._lbl_au_desc)

        # Flat container (no boxes-on-boxes so acrylic shows cleanly)
        flat = QWidget()
        flat.setAutoFillBackground(False)
        flat.setMaximumWidth(640)
        form = QFormLayout(flat)
        form.setSpacing(14)

        p = get_palette()
        self._cmb_mic = QComboBox()
        self._cmb_mic.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self._cmb_mic.setMinimumContentsLength(24)
        self._cmb_mic.currentIndexChanged.connect(
            lambda: config.set("stt", "mic_device", value=self._cmb_mic.currentData() or "")
        )
        form.addRow(self._icon_label("mic", t("audio.microphone")), self._cmb_mic)

        # Waveform + round gray->orange hover test button right next to it
        wave_row = QHBoxLayout()
        wave_row.setSpacing(10)
        self._wave = WaveformWidget(bars=36)
        wave_row.addWidget(self._wave, 1)
        self._btn_test_mic = QPushButton()
        self._btn_test_mic.setObjectName("round_hover_orange")
        self._btn_test_mic.setIcon(svg_icon("mic", p["text"], 16))
        self._btn_test_mic.setIconSize(QSize(16, 16))
        self._btn_test_mic.setToolTip(t("audio.mic_test"))
        self._btn_test_mic.clicked.connect(self._toggle_test)
        wave_row.addWidget(self._btn_test_mic)
        form.addRow(self._icon_label("waveform", t("audio.mic_test")), wave_row)

        spk_row = QHBoxLayout()
        spk_row.setSpacing(10)
        self._cmb_spk = QComboBox()
        self._cmb_spk.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self._cmb_spk.setMinimumContentsLength(24)
        self._cmb_spk.currentIndexChanged.connect(
            lambda: config.set("tts", "output_device", value=self._cmb_spk.currentData() or "")
        )
        spk_row.addWidget(self._cmb_spk, 1)

        self._btn_test_spk = QPushButton()
        self._btn_test_spk.setObjectName("round_hover_orange")
        self._btn_test_spk.setIcon(svg_icon("volume", p["text"], 16))
        self._btn_test_spk.setIconSize(QSize(16, 16))
        self._btn_test_spk.setToolTip(t("onboarding.test_speaker"))
        self._btn_test_spk.clicked.connect(self._test_speaker)
        spk_row.addWidget(self._btn_test_spk)
        form.addRow(self._icon_label("speaker", t("tts.speaker")), spk_row)

        l.addWidget(flat)
        self._populate_audio_devices()
        return w

    def _populate_audio_devices(self) -> None:
        ins = list_input_devices()
        outs = list_output_devices()
        def_in_name, def_out_name = get_default_device_names()
        cur_mic = str(config.get("stt", "mic_device", default=""))
        cur_spk = str(config.get("tts", "output_device", default=""))
        self._cmb_mic.blockSignals(True)
        self._cmb_spk.blockSignals(True)
        self._cmb_mic.clear()
        self._cmb_spk.clear()

        def_mic_lbl = f"Par défaut (Windows) — {def_in_name}" if def_in_name else t("audio.mic_default")
        self._cmb_mic.addItem(def_mic_lbl, "")
        sel_mic = 0
        for dev in ins:
            self._cmb_mic.addItem(dev["name"], dev["name"])
            if cur_mic and dev["name"] == cur_mic:
                sel_mic = self._cmb_mic.count() - 1
        self._cmb_mic.setCurrentIndex(sel_mic)

        def_spk_lbl = f"Par défaut (Windows) — {def_out_name}" if def_out_name else t("tts.speaker_default")
        self._cmb_spk.addItem(def_spk_lbl, "")
        sel_spk = 0
        for dev in outs:
            self._cmb_spk.addItem(dev["name"], dev["name"])
            if cur_spk and dev["name"] == cur_spk:
                sel_spk = self._cmb_spk.count() - 1
        self._cmb_spk.setCurrentIndex(sel_spk)

        self._cmb_mic.blockSignals(False)
        self._cmb_spk.blockSignals(False)

    def _on_lang_picked(self) -> None:
        code = self._cmb_lang.currentData() or "en"
        config.set("general", "language", value=code)
        i18n.set_language(code)
        self.refresh_labels()
        self.language_changed.emit()

    def _toggle_test(self) -> None:
        if self._testing:
            self._stop_test()
        else:
            dev_idx = resolve_input_device(self._cmb_mic.currentData() or "")
            out_idx = resolve_output_device(self._cmb_spk.currentData() or "")
            self._mic_tester = MicTester(on_level=lambda lv: setattr(self, "_pending_level", lv))
            try:
                self._mic_tester.start(device_index=dev_idx, echo=True, output_device_index=out_idx)
                self._testing = True
                self._wave.set_active(True)
                self._timer.start()
                self._btn_test_mic.setProperty("active", "true")
                self._btn_test_mic.style().unpolish(self._btn_test_mic)
                self._btn_test_mic.style().polish(self._btn_test_mic)
                self._btn_test_mic.setIcon(svg_icon("stop", "#FFFFFF", 15))
            except Exception as e:
                conversation_logger.log_exception("onboarding.toggle_test", e)
                QMessageBox.critical(self, "Erreur microphone", f"Impossible d'ouvrir le microphone : {e}")

    def _stop_test(self) -> None:
        p = get_palette()
        self._testing = False
        self._timer.stop()
        if self._mic_tester:
            self._mic_tester.stop()
            self._mic_tester = None
        self._wave.set_active(False)
        self._btn_test_mic.setProperty("active", "false")
        self._btn_test_mic.style().unpolish(self._btn_test_mic)
        self._btn_test_mic.style().polish(self._btn_test_mic)
        self._btn_test_mic.setIcon(svg_icon("mic", p["text"], 16))

    def _test_speaker(self) -> None:
        play_sound_cue("ping_start")
        sample = t("tts.test_sample")
        self._btn_test_spk.setProperty("active", "true")
        self._btn_test_spk.style().unpolish(self._btn_test_spk)
        self._btn_test_spk.style().polish(self._btn_test_spk)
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

            def _done() -> None:
                self._btn_test_spk.setProperty("active", "false")
                self._btn_test_spk.style().unpolish(self._btn_test_spk)
                self._btn_test_spk.style().polish(self._btn_test_spk)
                if err:
                    QMessageBox.critical(self, "Erreur audio", err)

            dispatch_to_main(_done)

        threading.Thread(target=_bg, daemon=True).start()

    def _flush_level(self) -> None:
        if self._testing:
            self._wave.push_level(self._pending_level)

    def _go_next(self) -> None:
        idx = self._stack.currentIndex()
        if idx == 1:
            from app.core.accounts import account_manager
            from app.core.cli_auth import VISIBLE_BACKENDS, is_cli_installed

            any_installed = any(is_cli_installed(b) for b in VISIBLE_BACKENDS)
            any_connected = any(bool(account_manager.list_for_backend(b)) for b in VISIBLE_BACKENDS)
            if not any_installed:
                res = QMessageBox.warning(
                    self,
                    t("onboarding.warn_title"),
                    t("onboarding.warn_no_cli"),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if res != QMessageBox.StandardButton.Yes:
                    return
            elif not any_connected:
                res = QMessageBox.warning(
                    self,
                    t("onboarding.warn_title"),
                    t("onboarding.warn_no_account"),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if res != QMessageBox.StandardButton.Yes:
                    return
        if idx < 2:
            target = idx + 1
            self._stack.setCurrentIndexAnimated(target)
            self._update_nav_buttons(target)
        else:
            self._finish()

    def _go_back(self) -> None:
        idx = self._stack.currentIndex()
        if idx > 0:
            target = idx - 1
            self._stack.setCurrentIndexAnimated(target)
            self._update_nav_buttons(target)

    def _update_nav_buttons(self, force_idx: int | None = None) -> None:
        idx = self._stack.currentIndex() if force_idx is None else force_idx
        self._btn_back.setVisible(idx > 0)
        self._btn_next.setText(t("onboarding.finish") if idx == 2 else t("onboarding.next"))

    def _finish(self) -> None:
        self._stop_test()
        config.set("general", "first_run_completed", value=True)
        self.completed.emit()

    def refresh_labels(self) -> None:
        self._lbl_wtitle.setText(t("onboarding.welcome_title"))
        self._lbl_wdesc.setText(t("onboarding.welcome_desc"))
        self._lbl_lang.setText(t("onboarding.choose_lang"))
        self._lbl_ai_title.setText(t("onboarding.step_ai"))
        self._lbl_ai_desc.setText(t("onboarding.step_ai_desc"))
        self._lbl_au_title.setText(t("onboarding.step_audio"))
        self._lbl_au_desc.setText(t("onboarding.step_audio_desc"))
        self._btn_test_spk.setToolTip(t("onboarding.test_speaker"))
        self._btn_skip.setText(t("onboarding.skip"))
        self._btn_back.setText(t("onboarding.back"))
        self._update_nav_buttons()
