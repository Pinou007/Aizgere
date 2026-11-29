"""
AiVoice — Reusable Animated UI Widgets

- AnimatedStack: QStackedWidget with smooth fade transitions
- LoadingSpinner: compact rotating SVG spinner icon (replaces bulky loading bars)
- ToastNotification: sleek custom notification toast
- MiniVoicePill: discrete headless bottom-of-screen mic/loading pill (never opens main window)
- WaveformWidget: animated audio bar visualizer
- MorphBar: unified center bar with live transcript ABOVE waveform, image attach + Stop keeps text
- ChatBubble: styled Markdown/HTML bubble converting [[speak]]/[[nospeak]] to icons, code blocks, image thumbs, smooth reveal
- KeycapShortcutWidget: click-anywhere multi-device capture (keyboard keys incl. ², F1..F6 + mouse buttons)
- InlineAIProviderCard: isolated CLI login with compact spinner, permission controls & model error verification
"""

from __future__ import annotations

import html
import re
import sys
import threading
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import (
    QEasingCurve,
    QObject,
    QPropertyAnimation,
    Qt,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPixmap, QTransform
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.core.accounts import account_manager
from app.core.cli_auth import (
    is_cli_installed,
    launch_cli_login,
    model_supports_effort,
    start_silent_installer,
    verify_cli_connection,
    verify_model_selection,
)
from app.core.config import config
from app.core.i18n import t
from app.core.logger import conversation_logger
from app.ui.theme import get_palette, svg_icon

_BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).parent.parent.parent))
ASSETS_DIR = _BASE_DIR / "assets"
ICONS_DIR = ASSETS_DIR / "icons"


class _MainThreadDispatcher(QObject):
    """Safely marshals callbacks from any Python background thread onto the Qt GUI thread."""

    invoked = pyqtSignal(object)

    def __init__(self) -> None:
        super().__init__()
        self.invoked.connect(self._run, Qt.ConnectionType.QueuedConnection)

    def _run(self, fn) -> None:
        try:
            fn()
        except Exception as e:
            conversation_logger.log_exception("dispatch_to_main", e)


_DISPATCHER: Optional[_MainThreadDispatcher] = None


def dispatch_to_main(fn) -> None:
    """Invoke `fn()` safely on the Qt main thread even when called from a plain `threading.Thread`."""
    global _DISPATCHER
    app = QApplication.instance()
    if app is None:
        fn()
        return
    if _DISPATCHER is None:
        _DISPATCHER = _MainThreadDispatcher()
        if threading.current_thread() is threading.main_thread():
            _DISPATCHER.moveToThread(app.thread())
        else:
            _DISPATCHER.moveToThread(app.thread())
    _DISPATCHER.invoked.emit(fn)


class AnimatedStack(QStackedWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._anim: Optional[QPropertyAnimation] = None
        self._anim_widget: Optional[QWidget] = None

    def setCurrentIndexAnimated(self, index: int) -> None:
        if index == self.currentIndex():
            return
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        if self._anim_widget is not None:
            self._anim_widget.setGraphicsEffect(None)
            self._anim_widget = None
        self.setCurrentIndex(index)
        if not config.get("general", "animations", default=True):
            return
        w = self.currentWidget()
        if w is None:
            return
        eff = QGraphicsOpacityEffect(w)
        w.setGraphicsEffect(eff)
        anim = QPropertyAnimation(eff, b"opacity", self)
        anim.setDuration(150)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(lambda: w.setGraphicsEffect(None))
        self._anim_widget = w
        self._anim = anim
        anim.start()


class LoadingSpinner(QWidget):
    """Compact rotating SVG spinner icon + status text (replaces bulky progress bars)."""

    def __init__(self, text: str = "", size: int = 18, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._size = size
        self._angle = 0
        self.setAutoFillBackground(False)
        hl = QHBoxLayout(self)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(8)
        self._icon = QLabel()
        self._icon.setFixedSize(size + 4, size + 4)
        self._icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hl.addWidget(self._icon)
        self._lbl = QLabel(text)
        self._lbl.setObjectName("muted")
        self._lbl.setWordWrap(True)
        hl.addWidget(self._lbl, 1)

        self._timer = QTimer(self)
        self._timer.setInterval(55)
        self._timer.timeout.connect(self._tick)

    def set_text(self, text: str) -> None:
        self._lbl.setText(text)

    def start(self, text: str = "") -> None:
        if text:
            self._lbl.setText(text)
        self._tick()
        self._timer.start()
        self.show()

    def stop(self) -> None:
        self._timer.stop()
        self.hide()

    def _tick(self) -> None:
        p = get_palette()
        self._angle = (self._angle + 24) % 360
        pix = svg_icon("loader", p["accent"], self._size).pixmap(self._size, self._size)
        rotated = pix.transformed(QTransform().rotate(self._angle), Qt.TransformationMode.SmoothTransformation)
        self._icon.setPixmap(rotated)


class ToastNotification(QFrame):
    """Sleek custom toast notification."""

    def __init__(self, title: str, message: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.ToolTip
            | Qt.WindowType.WindowStaysOnTopHint
        )
        p = get_palette()
        self.setStyleSheet(
            f"QFrame {{ background-color: {p['surface']}; color: {p['text']}; "
            f"border: 1px solid {p['border']}; border-radius: 6px; }}"
        )
        hl = QHBoxLayout(self)
        hl.setContentsMargins(14, 10, 14, 10)
        hl.setSpacing(10)

        ic = QLabel()
        lp = ASSETS_DIR / "icon_tray.png"
        if lp.exists():
            ic.setPixmap(
                QPixmap(str(lp)).scaled(22, 22, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
        hl.addWidget(ic)

        col = QVBoxLayout()
        col.setSpacing(2)
        t_lbl = QLabel(f"<b>{html.escape(title)}</b>")
        t_lbl.setStyleSheet("border: none; background: transparent;")
        m_lbl = QLabel(html.escape(message))
        m_lbl.setStyleSheet(f"color: {p['text_muted']}; font-size: 12px; border: none; background: transparent;")
        col.addWidget(t_lbl)
        col.addWidget(m_lbl)
        hl.addLayout(col)

        self.adjustSize()
        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            self.move(geo.right() - self.width() - 18, geo.bottom() - self.height() - 18)

        QTimer.singleShot(3800, self.close)


class MiniVoicePill(QFrame):
    """Discrete floating pill at bottom of screen for headless mini-mic mode."""

    stop_clicked = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setFixedSize(250, 44)
        p = get_palette()
        self.setStyleSheet(
            f"QFrame {{ background-color: {p['surface']}; color: {p['text']}; "
            f"border: 1.5px solid {p['accent']}; border-radius: 22px; }}"
        )
        hl = QHBoxLayout(self)
        hl.setContentsMargins(14, 6, 10, 6)
        hl.setSpacing(8)

        self._icon = QLabel()
        self._icon.setStyleSheet("border: none; background: transparent;")
        hl.addWidget(self._icon)

        self._label = QLabel(t("status.listening"))
        self._label.setStyleSheet("border: none; background: transparent; font-weight: 600; font-size: 12px;")
        hl.addWidget(self._label, 1)

        self._spinner = LoadingSpinner(size=16)
        self._spinner.hide()
        hl.addWidget(self._spinner)

        self._btn_stop = QPushButton()
        self._btn_stop.setObjectName("round_orange")
        self._btn_stop.setIcon(svg_icon("stop", "#FFFFFF", 14))
        self._btn_stop.clicked.connect(self.stop_clicked.emit)
        hl.addWidget(self._btn_stop)

    def set_state(self, status: str) -> None:
        p = get_palette()
        if status == "listening":
            self._icon.setPixmap(svg_icon("mic", p["accent"], 18).pixmap(18, 18))
            self._label.setText(t("status.listening"))
            self._spinner.stop()
            self._btn_stop.show()
            self._reposition()
            self.show()
        elif status == "processing":
            self._icon.setPixmap(svg_icon("cpu", p["accent"], 18).pixmap(18, 18))
            self._label.setText(t("status.processing"))
            self._spinner.start()
            self._btn_stop.hide()
            self._reposition()
            self.show()
        elif status == "speaking":
            self._icon.setPixmap(svg_icon("volume", p["accent"], 18).pixmap(18, 18))
            self._label.setText(t("status.speaking"))
            self._spinner.stop()
            self._btn_stop.show()
            self._reposition()
            self.show()
        else:
            self._spinner.stop()
            self.hide()

    def _reposition(self) -> None:
        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            x = geo.center().x() - self.width() // 2
            y = geo.bottom() - self.height() - 24
            self.move(x, y)


class WaveformWidget(QWidget):
    def __init__(self, bars: int = 34, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._num_bars = bars
        self._levels: list[float] = [0.12] * bars
        self._active = False
        self.setMinimumHeight(30)
        self.setMaximumHeight(42)

    def push_level(self, level: float) -> None:
        clamped = max(0.08, min(1.0, float(level)))
        self._levels.pop(0)
        self._levels.append(clamped)
        self.update()

    def set_active(self, active: bool) -> None:
        self._active = active
        if not active:
            self._levels = [0.10] * self._num_bars
        self.update()

    def paintEvent(self, event) -> None:
        p = get_palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        h = self.height()
        if w <= 0 or h <= 0:
            return
        bar_w = max(3.0, (w / self._num_bars) * 0.52)
        gap = (w - bar_w * self._num_bars) / max(1, self._num_bars - 1)
        color = QColor(p["accent"] if self._active else p["border"])
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        for i, lv in enumerate(self._levels):
            bh = max(4.0, lv * (h - 6))
            x = i * (bar_w + gap)
            y = (h - bh) / 2.0
            painter.drawRoundedRect(int(x), int(y), int(bar_w), int(bh), 1, 1)
        painter.end()


class MorphBar(QFrame):
    """
    Unified central bar:
    - Text mode: optional attached image chip + input line + Image Attach, Mic & Send icons
    - Voice mode: live partial transcript ABOVE waveform curve + Stop button
    """

    send_text = pyqtSignal(str)
    send_message = pyqtSignal(str, list)
    start_voice = pyqtSignal()
    stop_voice = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("morph_bar")
        self.setProperty("listening", "false")
        self.setMinimumHeight(52)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._attached_images: list[str] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 6, 8, 6)
        outer.setSpacing(4)

        # Attached images chip bar (visible only when images are queued)
        self._img_bar = QHBoxLayout()
        self._img_bar.setContentsMargins(2, 0, 2, 0)
        self._img_bar.setSpacing(6)
        self._img_chip = QLabel()
        self._img_chip.setObjectName("muted")
        self._img_chip.hide()
        self._btn_clear_img = QPushButton()
        self._btn_clear_img.setObjectName("ghost_icon")
        self._btn_clear_img.setFixedSize(20, 20)
        self._btn_clear_img.clicked.connect(self.clear_images)
        self._btn_clear_img.hide()
        self._img_bar.addWidget(self._img_chip)
        self._img_bar.addWidget(self._btn_clear_img)
        self._img_bar.addStretch()
        outer.addLayout(self._img_bar)

        self._stack = AnimatedStack(self)
        outer.addWidget(self._stack)

        # Page 0: Text mode
        self._text_page = QWidget()
        self._text_page.setAutoFillBackground(False)
        tl = QHBoxLayout(self._text_page)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(4)

        self._btn_img = QPushButton()
        self._btn_img.setObjectName("ghost_icon")
        self._btn_img.clicked.connect(self._pick_image)
        tl.addWidget(self._btn_img)

        self._input = QLineEdit()
        self._input.setObjectName("morph_input")
        self._input.returnPressed.connect(self._emit_send)
        tl.addWidget(self._input, 1)

        self._btn_mic = QPushButton()
        self._btn_mic.setObjectName("ghost_icon")
        self._btn_mic.clicked.connect(self.start_voice.emit)
        tl.addWidget(self._btn_mic)

        self._btn_send = QPushButton()
        self._btn_send.setObjectName("ghost_icon")
        self._btn_send.clicked.connect(self._emit_send)
        tl.addWidget(self._btn_send)

        # Page 1: Voice listening mode — live transcript ABOVE the waveform!
        self._voice_page = QWidget()
        self._voice_page.setAutoFillBackground(False)
        vp = QVBoxLayout(self._voice_page)
        vp.setContentsMargins(4, 0, 0, 0)
        vp.setSpacing(4)

        self._live_preview = QLabel("")
        self._live_preview.setObjectName("muted")
        self._live_preview.setWordWrap(True)
        self._live_preview.hide()
        vp.addWidget(self._live_preview)

        vl = QHBoxLayout()
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(8)

        self._mic_live_icon = QLabel()
        self._mic_live_icon.setFixedSize(20, 20)
        vl.addWidget(self._mic_live_icon)

        self._waveform = WaveformWidget(bars=36)
        vl.addWidget(self._waveform, 1)

        self._btn_stop = QPushButton()
        self._btn_stop.setObjectName("danger")
        self._btn_stop.setFixedHeight(32)
        self._btn_stop.clicked.connect(self.stop_voice.emit)
        vl.addWidget(self._btn_stop)
        vp.addLayout(vl)

        self._stack.addWidget(self._text_page)
        self._stack.addWidget(self._voice_page)
        self.refresh_ui()

    def _pick_image(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Joindre des images",
            "",
            "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif)",
        )
        if files:
            self._attached_images.extend(files)
            self._update_image_chip()

    def add_image(self, path: str) -> None:
        if path and Path(path).exists():
            self._attached_images.append(path)
            self._update_image_chip()

    def clear_images(self) -> None:
        self._attached_images.clear()
        self._update_image_chip()

    def _update_image_chip(self) -> None:
        if self._attached_images:
            names = ", ".join(Path(x).name for x in self._attached_images[:2])
            extra = f" (+{len(self._attached_images) - 2})" if len(self._attached_images) > 2 else ""
            self._img_chip.setText(f"{len(self._attached_images)} image(s) : {names}{extra}")
            self._img_chip.show()
            self._btn_clear_img.show()
        else:
            self._img_chip.hide()
            self._btn_clear_img.hide()

    def _emit_send(self) -> None:
        text = self._input.text().strip()
        imgs = list(self._attached_images)
        if text or imgs:
            self._input.clear()
            self.clear_images()
            if text and not imgs:
                self.send_text.emit(text)
            self.send_message.emit(text or "Analyse l'image jointe.", imgs)

    def set_text(self, text: str) -> None:
        self._input.setText(text)
        self._input.setFocus()
        self._input.setCursorPosition(len(text))

    def set_live_preview(self, text: str) -> None:
        clean = (text or "").strip()
        if clean:
            self._live_preview.setText(f"« {clean} »")
            self._live_preview.show()
        else:
            self._live_preview.hide()

    def set_listening(self, listening: bool) -> None:
        self.setProperty("listening", "true" if listening else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self._waveform.set_active(listening)
        if not listening:
            self._live_preview.hide()
            self._live_preview.setText("")
        self._stack.setCurrentIndexAnimated(1 if listening else 0)

    def push_audio_level(self, level: float) -> None:
        self._waveform.push_level(level)

    def focus_input(self) -> None:
        self.set_listening(False)
        self._input.setFocus()

    def refresh_ui(self) -> None:
        p = get_palette()
        hk_voice = str(config.get("hotkey", "combo", default="²+f1")).upper()
        hk_text = str(config.get("hotkey", "text_input", default="²+f4")).upper()
        hk_stop = str(config.get("hotkey", "stop_speaking", default="²+f5")).upper()

        self._input.setPlaceholderText(t("main.input_placeholder"))
        self._input.setToolTip(f"{t('shortcuts.text_input')} ({hk_text})")
        self._btn_img.setIcon(svg_icon("image", p["text_muted"], 18))
        self._btn_img.setToolTip("Joindre une image")
        self._btn_clear_img.setIcon(svg_icon("close", p["text_muted"], 12))
        self._btn_mic.setIcon(svg_icon("mic", p["accent"], 19))
        self._btn_mic.setToolTip(f"{t('main.talk')} ({hk_voice})")
        self._btn_send.setIcon(svg_icon("send", p["accent"], 18))
        self._btn_send.setToolTip(t("main.send"))
        self._mic_live_icon.setPixmap(svg_icon("mic", p["accent"], 19).pixmap(19, 19))
        self._btn_stop.setText(t("main.stop"))
        self._btn_stop.setIcon(svg_icon("stop", "#FFFFFF", 14))
        self._btn_stop.setToolTip(f"{t('main.stop')} ({hk_stop})")


def _ensure_tinted_badge_uri(svg_name: str, color_hex: str) -> str:
    """Render an SVG badge icon tinted cleanly in color_hex to a cached PNG file URI."""
    import tempfile
    cache_dir = Path(tempfile.gettempdir()) / "aivoice_badges"
    cache_dir.mkdir(parents=True, exist_ok=True)
    tag = color_hex.lstrip("#")
    out_png = cache_dir / f"{svg_name}_{tag}.png"
    if not out_png.exists():
        pix = svg_icon(svg_name, color_hex, 12).pixmap(12, 12)
        pix.save(str(out_png), "PNG")
    return out_png.resolve().as_uri()


def _format_bubble_html(raw: str, p: dict[str, str]) -> str:
    """
    Format Markdown + [[speak]]/[[nospeak]] tags + fenced code blocks into clean rich HTML
    with colored visual pictograms/badges instead of raw bracket tags.
    """
    vol_uri = _ensure_tinted_badge_uri("volume", p["accent"])
    eye_uri = _ensure_tinted_badge_uri("eye-off", p["text_muted"])

    # Extract fenced code blocks before escaping HTML
    code_placeholders: list[str] = []

    def _stash_code(m: re.Match) -> str:
        lang = html.escape((m.group(1) or "code").strip())
        code = html.escape(m.group(2).strip("\n"))
        block = (
            f"<div style='background:{p['surface_translucent']}; border:1px solid {p['border']}; "
            f"border-radius:4px; padding:8px 10px; margin:6px 0;'>"
            f"<div style='font-size:10px; color:{p['accent']}; font-weight:700; margin-bottom:4px;'>{lang.upper()}</div>"
            f"<pre style='margin:0; font-family:Consolas,monospace; font-size:12px; white-space:pre-wrap;'>{code}</pre>"
            f"</div>"
        )
        idx = len(code_placeholders)
        code_placeholders.append(block)
        return f"@@CODE_{idx}@@"

    processed = re.sub(r"```([a-zA-Z0-9_+-]*)\n([\s\S]*?)```", _stash_code, raw)
    esc = html.escape(processed)

    # Replace [[speak]] / [[nospeak]] markers with clean inline tinted icon badges
    speak_badge = (
        f"<span style='display:inline-block; background:{p['accent_soft']}; color:{p['accent']}; "
        f"padding:1px 6px; border-radius:3px; font-size:11px; font-weight:600; margin-right:4px;'>"
        f"<img src='{vol_uri}' width='11' height='11' style='vertical-align:middle;'/> Vocal</span> "
    )
    nospeak_badge = (
        f"<span style='display:inline-block; background:{p['surface_alt']}; color:{p['text_muted']}; "
        f"padding:1px 6px; border-radius:3px; font-size:11px; font-weight:600; margin-right:4px;'>"
        f"<img src='{eye_uri}' width='11' height='11' style='vertical-align:middle;'/> Détails</span> "
    )
    esc = re.sub(r"\[\[speak\]\]", speak_badge, esc, flags=re.IGNORECASE)
    esc = re.sub(r"\[\[/speak\]\]", "", esc, flags=re.IGNORECASE)
    esc = re.sub(r"\[\[nospeak\]\]", nospeak_badge, esc, flags=re.IGNORECASE)
    esc = re.sub(r"\[\[/nospeak\]\]", "", esc, flags=re.IGNORECASE)

    # Inline markdown: headers, bold, inline code, bullet points
    esc = re.sub(r"^###\s+(.+)$", r"<div style='font-size:14px;font-weight:700;margin:4px 0;'>\1</div>", esc, flags=re.MULTILINE)
    esc = re.sub(r"^##\s+(.+)$", r"<div style='font-size:15px;font-weight:700;margin:4px 0;'>\1</div>", esc, flags=re.MULTILINE)
    esc = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc)
    esc = re.sub(
        r"`([^`]+)`",
        rf"<code style='background:{p['surface_alt']}; padding:1px 4px; border-radius:3px; font-family:Consolas,monospace;'>\1</code>",
        esc,
    )
    esc = re.sub(r"^\s*[•\-]\s+(.+)$", r"<div style='margin-left:10px;'>• \1</div>", esc, flags=re.MULTILINE)
    esc = esc.replace("\n", "<br/>")

    for idx, block in enumerate(code_placeholders):
        esc = esc.replace(f"@@CODE_{idx}@@", block)
    return esc


class ChatBubble(QFrame):
    """Transparent borderless chat entry over Acrylic: minimal neutral User line + clean AI entry."""

    reply_requested = pyqtSignal(str)
    replay_requested = pyqtSignal(str)

    def __init__(
        self,
        sender: str,
        text: str,
        is_user: bool,
        image_paths: Optional[list[str]] = None,
        backend_name: str = "antigravity",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._is_user = is_user
        self._backend_name = (backend_name or "antigravity").lower()
        self._raw_text = text
        self._image_paths = list(image_paths or [])
        self._enter_anim: Optional[QPropertyAnimation] = None
        self.setAutoFillBackground(False)

        outer_h = QHBoxLayout(self)
        outer_h.setContentsMargins(6, 5, 6, 5)
        outer_h.setSpacing(10)
        outer_h.setAlignment(Qt.AlignmentFlag.AlignTop)

        # AI provider badge ONLY on assistant responses (NO avatar/icon/orange for user messages!)
        self._avatar: Optional[QLabel] = None
        if not is_user:
            self._avatar = QLabel()
            self._avatar.setFixedSize(22, 22)
            self._avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
            outer_h.addWidget(self._avatar, 0, Qt.AlignmentFlag.AlignTop)

        vbox = QVBoxLayout()
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(3)

        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(6)
        self._hdr = QLabel(sender)
        hdr_row.addWidget(self._hdr)

        self._spk_icon: Optional[QLabel] = None
        if not is_user:
            self._spk_icon = QLabel()
            self._spk_icon.setToolTip(t("main.speaking_badge"))
            self._spk_icon.hide()
            hdr_row.addWidget(self._spk_icon)

        hdr_row.addStretch()

        self._action_bar = QWidget()
        self._action_bar.setFixedHeight(22)
        self._action_bar.setAutoFillBackground(False)
        al = QHBoxLayout(self._action_bar)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(2)

        self._btn_replay: Optional[QPushButton] = None
        if not is_user:
            self._btn_replay = QPushButton()
            self._btn_replay.setObjectName("ghost_icon")
            self._btn_replay.setFixedSize(22, 22)
            self._btn_replay.setStyleSheet("min-width: 22px; min-height: 22px; padding: 0;")
            self._btn_replay.setToolTip("Écouter le message")
            self._btn_replay.clicked.connect(lambda: self.replay_requested.emit(self._raw_text))
            al.addWidget(self._btn_replay)

        self._btn_copy = QPushButton()
        self._btn_copy.setObjectName("ghost_icon")
        self._btn_copy.setFixedSize(22, 22)
        self._btn_copy.setStyleSheet("min-width: 22px; min-height: 22px; padding: 0;")
        self._btn_copy.setToolTip(t("main.copy"))
        self._btn_copy.clicked.connect(self._copy_text)
        al.addWidget(self._btn_copy)

        self._btn_reply = QPushButton()
        self._btn_reply.setObjectName("ghost_icon")
        self._btn_reply.setFixedSize(22, 22)
        self._btn_reply.setStyleSheet("min-width: 22px; min-height: 22px; padding: 0;")
        self._btn_reply.setToolTip(t("main.reply"))
        self._btn_reply.clicked.connect(lambda: self.reply_requested.emit(self._raw_text))
        al.addWidget(self._btn_reply)

        self._action_eff = QGraphicsOpacityEffect(self._action_bar)
        self._action_eff.setOpacity(0.18)
        self._action_bar.setGraphicsEffect(self._action_eff)
        hdr_row.addWidget(self._action_bar)

        vbox.addLayout(hdr_row)

        if self._image_paths:
            img_row = QHBoxLayout()
            img_row.setSpacing(6)
            for ip in self._image_paths[:4]:
                if Path(ip).exists():
                    thumb = QLabel()
                    pix = QPixmap(ip).scaled(96, 72, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                    thumb.setPixmap(pix)
                    thumb.setToolTip(Path(ip).name)
                    img_row.addWidget(thumb)
            img_row.addStretch()
            vbox.addLayout(img_row)

        self._body = QLabel()
        self._body.setTextFormat(Qt.TextFormat.RichText)
        self._body.setOpenExternalLinks(True)
        self._body.setWordWrap(True)
        self._body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        vbox.addWidget(self._body)

        outer_h.addLayout(vbox, 1)

        self.set_text(text)
        self.apply_palette()

        if config.get("general", "animations", default=True):
            eff = QGraphicsOpacityEffect(self)
            self.setGraphicsEffect(eff)
            anim = QPropertyAnimation(eff, b"opacity", self)
            anim.setDuration(180)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.finished.connect(lambda: self.setGraphicsEffect(None))
            self._enter_anim = anim
            anim.start()

    def _copy_text(self) -> None:
        cb = QApplication.clipboard()
        if cb and self._raw_text:
            clean = re.sub(r"\[\[/?(?:speak|nospeak)\]\]", "", self._raw_text, flags=re.IGNORECASE).strip()
            cb.setText(clean)
            conversation_logger.log_event("UI", "Copied bubble text", f"chars={len(clean)}")

    def enterEvent(self, event) -> None:
        self._action_eff.setOpacity(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._action_eff.setOpacity(0.18)
        super().leaveEvent(event)

    def set_text(self, text: str) -> None:
        self._raw_text = text
        p = get_palette()
        self._body.setText(_format_bubble_html(text, p))

    def text(self) -> str:
        return self._raw_text

    def set_speaking(self, speaking: bool) -> None:
        if self._spk_icon is not None:
            self._spk_icon.setVisible(speaking)

    def apply_palette(self) -> None:
        p = get_palette()
        # Zero box background, zero border, zero orange highlights — lets Windows Acrylic shine cleanly
        self.setStyleSheet("ChatBubble { background-color: transparent; border: none; }")
        if self._avatar is not None and not self._is_user:
            self._avatar.setStyleSheet("background-color: transparent; border: none;")
            self._avatar.setPixmap(
                svg_icon(self._backend_name, p["text"], 16, preserve_brand_colors=True).pixmap(16, 16)
            )
        self._hdr.setStyleSheet(
            f"font-weight: 600; font-size: 11px; color: {p['text_muted']}; background: transparent; border: none;"
        )
        self._body.setStyleSheet(f"color: {p['text']}; background: transparent; border: none;")
        self._body.setText(_format_bubble_html(self._raw_text, p))
        if self._btn_replay is not None:
            self._btn_replay.setIcon(svg_icon("volume", p["text_muted"], 13))
        self._btn_copy.setIcon(svg_icon("copy", p["text_muted"], 13))
        self._btn_reply.setIcon(svg_icon("reply", p["text_muted"], 13))
        if self._spk_icon is not None:
            self._spk_icon.setPixmap(svg_icon("volume", p["accent"], 14).pixmap(14, 14))


class KeycapShortcutWidget(QFrame):
    """
    Click-anywhere shortcut capture box:
    - No right-side edit icon button
    - Click inside to capture live keyboard combos (Ctrl, Alt, Shift, ², F1..F12...)
      AND mouse buttons (Mouse4, Mouse5, MiddleClick)
    """

    combo_changed = pyqtSignal(str)

    def __init__(self, combo: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._combo = combo
        self._recording = False
        self._captured_parts: list[str] = []
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(32)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(5)

        self._caps_container = QWidget()
        self._caps_container.setAutoFillBackground(False)
        self._caps_layout = QHBoxLayout(self._caps_container)
        self._caps_layout.setContentsMargins(0, 0, 0, 0)
        self._caps_layout.setSpacing(4)
        layout.addWidget(self._caps_container)

        self._rec_lbl = QLabel("Appuyez sur vos touches ou boutons souris... (Échap pour annuler)")
        self._rec_lbl.setObjectName("muted")
        self._rec_lbl.hide()
        layout.addWidget(self._rec_lbl)
        layout.addStretch()

        self._render_capsules()

    def _render_capsules(self) -> None:
        p = get_palette()
        border_col = p["accent"] if self._recording else p["border"]
        self.setStyleSheet(
            f"KeycapShortcutWidget {{ background-color: {p['surface']}; border: 1px solid {border_col}; border-radius: 4px; }}"
        )
        while self._caps_layout.count():
            item = self._caps_layout.takeAt(0)
            if item and item.widget():
                item.widget().deleteLater()

        parts = [pt.strip() for pt in (self._combo or "").split("+") if pt.strip()]
        for idx, part in enumerate(parts):
            disp = part.upper() if len(part) <= 3 or part.lower().startswith("f") else part.capitalize()
            cap = QLabel(disp)
            cap.setObjectName("keycap")
            self._caps_layout.addWidget(cap)
            if idx < len(parts) - 1:
                plus = QLabel("+")
                plus.setObjectName("muted")
                self._caps_layout.addWidget(plus)

    def _start_recording(self) -> None:
        self._recording = True
        self._captured_parts.clear()
        self._caps_container.hide()
        self._rec_lbl.show()
        self.setFocus()
        self.grabKeyboard()
        self._render_capsules()

    def _stop_recording(self, commit: bool) -> None:
        if not self._recording:
            return
        self._recording = False
        try:
            self.releaseKeyboard()
        except Exception:
            pass
        self._rec_lbl.hide()
        self._caps_container.show()
        if commit and self._captured_parts:
            new_combo = "+".join(self._captured_parts)
            if new_combo != self._combo:
                self._combo = new_combo
                self.combo_changed.emit(new_combo)
        self._render_capsules()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if not self._recording:
            if event.button() == Qt.MouseButton.LeftButton:
                self._start_recording()
                event.accept()
                return
        else:
            btn = event.button()
            mouse_tok = None
            if btn == Qt.MouseButton.MiddleButton:
                mouse_tok = "mouse_middle"
            elif btn == Qt.MouseButton.BackButton or btn == Qt.MouseButton.XButton1:
                mouse_tok = "mouse4"
            elif btn == Qt.MouseButton.ForwardButton or btn == Qt.MouseButton.XButton2:
                mouse_tok = "mouse5"
            if mouse_tok:
                if mouse_tok not in self._captured_parts:
                    self._captured_parts.append(mouse_tok)
                self._stop_recording(commit=True)
                event.accept()
                return
            elif btn == Qt.MouseButton.LeftButton and self._captured_parts:
                self._stop_recording(commit=True)
                event.accept()
                return
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not self._recording:
            super().keyPressEvent(event)
            return
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self._stop_recording(commit=False)
            return

        mods = event.modifiers()
        parts: list[str] = []
        if mods & Qt.KeyboardModifier.ControlModifier:
            parts.append("ctrl")
        if mods & Qt.KeyboardModifier.AltModifier:
            parts.append("alt")
        if mods & Qt.KeyboardModifier.ShiftModifier:
            parts.append("shift")

        main_tok = ""
        if Qt.Key.Key_F1 <= key <= Qt.Key.Key_F12:
            main_tok = f"f{key - Qt.Key.Key_F1 + 1}"
        elif key in (Qt.Key.Key_twosuperior, Qt.Key.Key_QuoteLeft) or event.nativeVirtualKey() in (222, 192):
            main_tok = "²"
        elif key == Qt.Key.Key_Space:
            main_tok = "space"
        elif key not in (Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Shift, Qt.Key.Key_Meta, Qt.Key.Key_AltGr):
            txt = (event.text() or "").strip().lower()
            if txt:
                main_tok = txt
            else:
                from PyQt6.QtGui import QKeySequence
                seq = QKeySequence(key).toString().lower()
                if seq:
                    main_tok = seq

        # Support holding custom non-standard trigger key like '²' + pressing F1
        if main_tok:
            for p_part in parts:
                if p_part not in self._captured_parts:
                    self._captured_parts.append(p_part)
            if main_tok not in self._captured_parts:
                self._captured_parts.append(main_tok)
            if main_tok == "²" and len(self._captured_parts) == 1:
                self._rec_lbl.setText("² capturé — appuyez sur une 2e touche (ex: F1) ou Entrée...")
                return
            self._stop_recording(commit=True)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self._captured_parts:
            self._stop_recording(commit=True)

    def focusOutEvent(self, event) -> None:
        if self._recording:
            self._stop_recording(commit=bool(self._captured_parts))
        super().focusOutEvent(event)


class InlineAIProviderCard(QFrame):
    """
    Single-Account inline AI provider card (Google Antigravity / Claude Code):
    - No multi-account copying or account switcher clutter
    - Non-blocking auth verification & CLI terminal launch using main-thread dispatch
    - Execution permissions & model selection
    """

    accounts_changed = pyqtSignal()
    error_occurred = pyqtSignal(str)

    def __init__(self, backend, grayscale_icons: bool = True, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self._backend = backend
        self._bname = backend.info.name
        self._dname = backend.info.display_name
        self._grayscale = grayscale_icons
        self._connect_expanded = False
        self._settings_expanded = False
        self._install_proc = None
        self._verified_detail = ""

        self._install_poll_timer = QTimer(self)
        self._install_poll_timer.setInterval(12000)
        self._install_poll_timer.timeout.connect(self._check_install_progress)

        self._build_ui()
        self.refresh_state()
        QTimer.singleShot(120, self._check_auth_async)

    def _build_ui(self) -> None:
        p = get_palette()
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(10)

        self._icon_lbl = QLabel()
        self._icon_lbl.setPixmap(
            svg_icon(self._bname, p["text"], 22, preserve_brand_colors=not self._grayscale, grayscale=self._grayscale).pixmap(22, 22)
        )
        header.addWidget(self._icon_lbl)

        col = QVBoxLayout()
        col.setSpacing(1)
        col.addWidget(QLabel(f"<b>{self._dname}</b>"))
        self._status_lbl = QLabel()
        self._status_lbl.setObjectName("muted")
        col.addWidget(self._status_lbl)
        header.addLayout(col, 1)

        self._btn_install = QPushButton(t("ai.install_cli"))
        self._btn_install.setIcon(svg_icon("download", p["text"], 14))
        self._btn_install.clicked.connect(self._start_background_install)
        header.addWidget(self._btn_install)

        self._btn_connect = QPushButton("Connexion")
        self._btn_connect.setIcon(svg_icon("user-check", p["text"], 14))
        self._btn_connect.clicked.connect(self._toggle_connect_panel)
        header.addWidget(self._btn_connect)

        self._btn_settings = QPushButton(t("main.settings"))
        self._btn_settings.setIcon(svg_icon("settings", p["text"], 14))
        self._btn_settings.clicked.connect(self._toggle_settings_panel)
        header.addWidget(self._btn_settings)

        root.addLayout(header)

        self._install_spinner = LoadingSpinner()
        self._install_spinner.hide()
        root.addWidget(self._install_spinner)

        # Single-Account CLI Login Panel
        self._connect_panel = QFrame()
        self._connect_panel.setStyleSheet(f"background-color: {p['surface_translucent']}; border-radius: 4px;")
        cl = QVBoxLayout(self._connect_panel)
        cl.setContentsMargins(10, 8, 10, 8)
        cl.setSpacing(8)

        self._connect_status = QLabel(t("ai.waiting_login"))
        self._connect_status.setObjectName("muted")
        self._connect_status.setWordWrap(True)
        cl.addWidget(self._connect_status)

        self._connect_spinner = LoadingSpinner("Vérification en cours...")
        self._connect_spinner.hide()
        cl.addWidget(self._connect_spinner)

        btn_row = QHBoxLayout()
        self._btn_cli_login = QPushButton(t("ai.open_login"))
        self._btn_cli_login.setObjectName("primary")
        self._btn_cli_login.clicked.connect(self._on_open_login_clicked)
        btn_row.addWidget(self._btn_cli_login)

        self._btn_validate = QPushButton(t("ai.validate_login"))
        self._btn_validate.setIcon(svg_icon("check", p["text"], 14))
        self._btn_validate.clicked.connect(self._on_validate_clicked)
        btn_row.addWidget(self._btn_validate)
        btn_row.addStretch()
        cl.addLayout(btn_row)

        self._connect_panel.hide()
        root.addWidget(self._connect_panel)

        # Inline Per-Provider Settings (Model + Effort + AI Permissions)
        self._settings_panel = QFrame()
        self._settings_panel.setStyleSheet(f"background-color: {p['surface_translucent']}; border-radius: 4px;")
        sf = QFormLayout(self._settings_panel)
        sf.setContentsMargins(10, 8, 10, 8)
        sf.setSpacing(8)

        self._cmb_model = QComboBox()
        for m in self._backend.info.default_models:
            self._cmb_model.addItem(m, m)
        cur_m = config.get("backend", f"{self._bname}_model", default=self._backend.info.default_models[0] if self._backend.info.default_models else "")
        idx = self._cmb_model.findData(cur_m)
        if idx >= 0:
            self._cmb_model.setCurrentIndex(idx)
        self._cmb_model.currentIndexChanged.connect(self._on_model_changed)
        sf.addRow("Modèle :", self._cmb_model)

        self._lbl_effort_title = QLabel("Puissance / Effort :")
        self._cmb_effort = QComboBox()
        for eff, label in (("low", "Rapide (low)"), ("medium", "Équilibré (medium)"), ("high", "Puissant (high)"), ("xhigh", "Maximum (xhigh)")):
            self._cmb_effort.addItem(label, eff)
        cur_e = config.get("backend", f"{self._bname}_effort", default="low")
        idx_e = self._cmb_effort.findData(cur_e)
        if idx_e >= 0:
            self._cmb_effort.setCurrentIndex(idx_e)
        self._cmb_effort.currentIndexChanged.connect(
            lambda: (config.set("backend", f"{self._bname}_effort", value=self._cmb_effort.currentData()), self.accounts_changed.emit())
        )
        sf.addRow(self._lbl_effort_title, self._cmb_effort)

        self._chk_auto_approve = QCheckBox("Auto-approuver les commandes et l'édition de fichiers")
        self._chk_auto_approve.setChecked(bool(config.get("workspace", "admin_mode", default=True)))
        self._chk_auto_approve.toggled.connect(
            lambda v: (config.set("workspace", "admin_mode", value=v), self.accounts_changed.emit())
        )
        sf.addRow("", self._chk_auto_approve)

        self._chk_allow_prog = QCheckBox("Autoriser l'ouverture de programmes & applications")
        self._chk_allow_prog.setChecked(bool(config.get("workspace", "allow_programs", default=True)))
        self._chk_allow_prog.toggled.connect(
            lambda v: (config.set("workspace", "allow_programs", value=v), self.accounts_changed.emit())
        )
        sf.addRow("", self._chk_allow_prog)

        self._chk_ask_conf = QCheckBox("Demander confirmation avant toute action système")
        self._chk_ask_conf.setChecked(bool(config.get("workspace", "ask_confirmation", default=False)))
        self._chk_ask_conf.toggled.connect(
            lambda v: (config.set("workspace", "ask_confirmation", value=v), self.accounts_changed.emit())
        )
        sf.addRow("", self._chk_ask_conf)

        self._lbl_model_check = QLabel()
        self._lbl_model_check.setObjectName("muted")
        sf.addRow("", self._lbl_model_check)

        self._settings_panel.hide()
        root.addWidget(self._settings_panel)
        self._sync_effort_support(cur_m)

    def _check_auth_async(self) -> None:
        if not is_cli_installed(self._bname):
            return

        def _bg() -> None:
            ok, detail = verify_cli_connection(self._bname, force_refresh=False)

            def _done() -> None:
                self._verified_detail = detail if ok else ""
                self.refresh_state()

            dispatch_to_main(_done)

        threading.Thread(target=_bg, daemon=True).start()

    def _sync_effort_support(self, model_id: str) -> None:
        sup = model_supports_effort(self._bname, model_id)
        self._lbl_effort_title.setVisible(sup)
        self._cmb_effort.setVisible(sup)
        self._cmb_effort.setEnabled(sup)
        self._lbl_model_check.setText(
            "Ce modèle gère les niveaux d'effort." if sup else "Effort fixe géré par le modèle."
        )

    def _on_model_changed(self) -> None:
        m = self._cmb_model.currentData() or ""
        config.set("backend", f"{self._bname}_model", value=m)
        self._sync_effort_support(m)
        conversation_logger.log_event("BACKEND", f"{self._bname} model -> {m}")

        def _verify() -> None:
            ok, sup, msg = verify_model_selection(self._bname, m)

            def _done() -> None:
                self._lbl_effort_title.setVisible(sup)
                self._cmb_effort.setVisible(sup)
                self._cmb_effort.setEnabled(sup)
                self._lbl_model_check.setText(msg if not ok else ("Modèle vérifié (effort actif)" if sup else "Modèle vérifié (effort fixe)"))
                self.accounts_changed.emit()
                if not ok:
                    self.error_occurred.emit(msg)

            dispatch_to_main(_done)

        threading.Thread(target=_verify, daemon=True).start()

    def refresh_state(self) -> None:
        p = get_palette()
        installed = is_cli_installed(self._bname)
        accs = account_manager.list_for_backend(self._bname)
        state_txt = t("ai.installed") if installed else t("ai.not_installed")
        conn_txt = self._verified_detail or (accs[0].email if accs and accs[0].email else ("Connecté" if accs else "Non vérifié"))
        self._status_lbl.setText(f"{state_txt}  •  {conn_txt}" if installed else state_txt)

        self._btn_install.setVisible(not installed)
        self._btn_connect.setVisible(installed)
        self._icon_lbl.setPixmap(
            svg_icon(self._bname, p["text"], 22, preserve_brand_colors=not self._grayscale, grayscale=self._grayscale).pixmap(22, 22)
        )
        self._chk_auto_approve.setChecked(bool(config.get("workspace", "admin_mode", default=True)))
        self._chk_allow_prog.setChecked(bool(config.get("workspace", "allow_programs", default=True)))
        self._chk_ask_conf.setChecked(bool(config.get("workspace", "ask_confirmation", default=False)))

    def _toggle_connect_panel(self) -> None:
        self._connect_expanded = not self._connect_expanded
        self._connect_panel.setVisible(self._connect_expanded)

    def _toggle_settings_panel(self) -> None:
        self._settings_expanded = not self._settings_expanded
        self._settings_panel.setVisible(self._settings_expanded)

    def _start_background_install(self) -> None:
        self._btn_install.setEnabled(False)
        self._install_spinner.start(f"Installation de {self._dname}...")
        self._install_proc = start_silent_installer(self._bname)
        self._install_poll_timer.start()

    def _check_install_progress(self) -> None:
        installed = is_cli_installed(self._bname)
        proc_done = self._install_proc is not None and self._install_proc.poll() is not None
        if installed:
            self._install_poll_timer.stop()
            self._install_spinner.stop()
            self._btn_install.setEnabled(True)
            self.refresh_state()
            self._connect_expanded = True
            self._connect_panel.show()
            self._connect_status.setText(f"{self._dname} est installé ! Ouvrez la connexion CLI pour lier votre compte.")
        elif proc_done:
            self._install_poll_timer.stop()
            self._install_spinner.stop()
            self._btn_install.setEnabled(True)
            self.error_occurred.emit(f"L'installation de {self._dname} s'est terminée sans binaire détecté.")

    def _set_connect_locked(self, locked: bool, msg: str = "Vérification de la connexion...") -> None:
        self._btn_cli_login.setEnabled(not locked)
        self._btn_validate.setEnabled(not locked)
        if locked:
            self._connect_spinner.start(msg)
        else:
            self._connect_spinner.stop()

    def _on_open_login_clicked(self) -> None:
        self._set_connect_locked(True, f"Ouverture de {self._dname} CLI...")

        def _bg() -> None:
            ok, err = launch_cli_login(self._bname)

            def _done() -> None:
                self._set_connect_locked(False)
                if ok:
                    self._connect_status.setText(t("ai.waiting_login"))
                else:
                    self.error_occurred.emit(f"Impossible de lancer la connexion CLI : {err}")

            dispatch_to_main(_done)

        threading.Thread(target=_bg, daemon=True).start()

    def _on_validate_clicked(self) -> None:
        self._set_connect_locked(True, "Vérification en cours...")
        self._connect_status.setText("Vérification de la session CLI...")

        def _bg() -> None:
            ok, detail = verify_cli_connection(self._bname, force_refresh=True)

            def _done() -> None:
                self._set_connect_locked(False)
                if ok:
                    self._verified_detail = detail
                    config.set("backend", "active", value=self._bname)
                    config.set("backend", "active_account", value="")
                    self._connect_status.setText(f"{t('ai.cli_login_done')} ({detail})")
                    self.refresh_state()
                    self.accounts_changed.emit()
                else:
                    self._verified_detail = detail
                    self._connect_status.setText(detail or t("ai.cli_no_creds"))
                    self.refresh_state()

            dispatch_to_main(_done)

        threading.Thread(target=_bg, daemon=True).start()
