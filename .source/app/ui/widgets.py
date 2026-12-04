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
import os
import re
import sys
import threading
import time
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPoint,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    pyqtProperty,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QImage, QKeyEvent, QMouseEvent, QPainter, QPen, QPixmap, QTransform
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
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
    OLLAMA_8GB_MODELS,
    ensure_ollama_background,
    is_cli_installed,
    launch_cli_login,
    list_ollama_installed_models_sync,
    model_supports_effort,
    pull_ollama_model_sync,
    start_silent_installer,
    verify_cli_connection,
    verify_model_selection,
)
from app.core.config import DATA_DIR, config
from app.core.i18n import t
from app.core.logger import conversation_logger
from app.ui.theme import get_palette, get_theme_swatches, svg_icon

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


def init_main_dispatcher() -> None:
    """Initialize main-thread dispatcher while on the Qt GUI thread."""
    global _DISPATCHER
    app = QApplication.instance()
    if app is not None and _DISPATCHER is None and threading.current_thread() is threading.main_thread():
        _DISPATCHER = _MainThreadDispatcher()


def dispatch_to_main(fn) -> None:
    """Invoke `fn()` safely on the Qt main thread from any thread."""
    app = QApplication.instance()
    if app is None:
        fn()
        return
    if threading.current_thread() is threading.main_thread():
        init_main_dispatcher()
        fn()
        return
    if _DISPATCHER is not None:
        _DISPATCHER.invoked.emit(fn)
    else:
        from PyQt6.QtCore import QMetaObject
        QMetaObject.invokeMethod(app, lambda: fn(), Qt.ConnectionType.QueuedConnection)


class _SwitchPill(QWidget):
    """Android-style animated sliding toggle track."""

    toggled = pyqtSignal(bool)

    def __init__(self, checked: bool = False, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._checked = bool(checked)
        self._pos = 1.0 if self._checked else 0.0
        self._hovered = False
        self.setFixedSize(40, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._anim = QPropertyAnimation(self, b"thumbPos", self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _get_pos(self) -> float:
        return self._pos

    def _set_pos(self, val: float) -> None:
        self._pos = float(val)
        self.update()

    thumbPos = pyqtProperty(float, _get_pos, _set_pos)

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool) -> None:
        checked = bool(checked)
        if checked == self._checked:
            return
        self._checked = checked
        self._animate_to(1.0 if checked else 0.0)
        self.toggled.emit(checked)

    def setCheckedSilent(self, checked: bool) -> None:
        self._checked = bool(checked)
        self._pos = 1.0 if self._checked else 0.0
        self.update()

    def _animate_to(self, target: float) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.setChecked(not self._checked)
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        p = get_palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        track_rect = QRectF(1.0, 1.0, float(self.width() - 2), float(self.height() - 2))
        radius = track_rect.height() / 2.0
        track_color = QColor(p["accent"]) if self._checked else QColor(p["surface_alt"])
        border_color = QColor(p["accent"]) if self._hovered else QColor(p["border"])
        painter.setPen(border_color)
        painter.setBrush(track_color)
        painter.drawRoundedRect(track_rect, radius, radius)

        knob_d = float(self.height() - 6)
        x_min = 3.0
        x_max = float(self.width()) - knob_d - 3.0
        kx = x_min + (x_max - x_min) * self._pos
        knob_color = QColor("#FFFFFF") if self._checked else QColor(p["text_muted"])
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(knob_color)
        painter.drawEllipse(QRectF(kx, 3.0, knob_d, knob_d))
        painter.end()


class HudPositionGrid(QWidget):
    """Interactive miniature screen square to pick any of the 9 HUD positions visually on hover/click."""

    position_changed = pyqtSignal(str)

    _POSITIONS = [
        ("top_left", 0, 0), ("top_center", 0, 1), ("top_right", 0, 2),
        ("middle_left", 1, 0), ("middle_center", 1, 1), ("middle_right", 1, 2),
        ("bottom_left", 2, 0), ("bottom_center", 2, 1), ("bottom_right", 2, 2),
    ]

    def __init__(self, current_pos: str = "top_center", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        from app.core.i18n import t as _t
        self._t = _t
        self._current = current_pos or "top_center"
        self._hovered: Optional[str] = None
        self.setMouseTracking(True)
        self.setFixedSize(224, 154)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def current_position(self) -> str:
        return self._current

    def set_position(self, pos_key: str) -> None:
        self._current = pos_key or "top_center"
        self.update()

    def _screen_rect(self) -> QRectF:
        return QRectF(4.0, 4.0, float(self.width() - 8), 122.0)

    def _cell_for_point(self, pt) -> Optional[str]:
        sr = self._screen_rect()
        if not sr.contains(pt):
            return None
        col = min(2, max(0, int((pt.x() - sr.left()) / (sr.width() / 3.0))))
        row = min(2, max(0, int((pt.y() - sr.top()) / (sr.height() / 3.0))))
        for key, r, c in self._POSITIONS:
            if r == row and c == col:
                return key
        return None

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        hit = self._cell_for_point(event.position())
        if hit != self._hovered:
            self._hovered = hit
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = None
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            hit = self._cell_for_point(event.position())
            if hit:
                self._current = hit
                self.position_changed.emit(hit)
                self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        p = get_palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        sr = self._screen_rect()
        painter.setPen(QColor(p["border"]))
        painter.setBrush(QColor(p["surface"]))
        painter.drawRoundedRect(sr, 8.0, 8.0)

        cw = (sr.width() - 16.0) / 3.0
        ch = (sr.height() - 16.0) / 3.0
        for key, r, c in self._POSITIONS:
            rx = sr.left() + 8.0 + c * cw + 4.0
            ry = sr.top() + 8.0 + r * ch + 4.0
            cell = QRectF(rx, ry, cw - 8.0, ch - 8.0)
            is_sel = key == self._current
            is_hov = key == self._hovered
            if is_sel:
                painter.setPen(QColor(p["accent"]))
                painter.setBrush(QColor(p["accent"]))
            elif is_hov:
                painter.setPen(QColor(p["accent"]))
                painter.setBrush(QColor(p["accent_soft"]))
            else:
                painter.setPen(QColor(p["border"]))
                painter.setBrush(QColor(p["surface_alt"]))
            painter.drawRoundedRect(cell, 5.0, 5.0)

        active_key = self._hovered or self._current
        lbl_txt = self._t(f"general.hud_pos.{active_key}")
        painter.setPen(QColor(p["text_muted"] if not self._hovered else p["accent"]))
        painter.drawText(QRectF(0.0, sr.bottom() + 4.0, float(self.width()), 24.0), Qt.AlignmentFlag.AlignCenter, lbl_txt)
        painter.end()


class ToggleSwitch(QWidget):
    """Android-style toggle switch with word-wrapping label (drop-in QCheckBox replacement)."""

    toggled = pyqtSignal(bool)

    def __init__(self, text: str = "", checked: bool = False, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAutoFillBackground(False)
        hl = QHBoxLayout(self)
        hl.setContentsMargins(0, 3, 0, 3)
        hl.setSpacing(10)
        self._pill = _SwitchPill(checked=checked, parent=self)
        self._pill.toggled.connect(self.toggled.emit)
        hl.addWidget(self._pill, 0, Qt.AlignmentFlag.AlignVCenter)
        self._lbl = QLabel(text)
        self._lbl.setWordWrap(True)
        self._lbl.setMinimumWidth(0)
        self._lbl.setStyleSheet("background: transparent; border: none;")
        self._lbl.setCursor(Qt.CursorShape.PointingHandCursor)
        hl.addWidget(self._lbl, 1, Qt.AlignmentFlag.AlignVCenter)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._pill.setChecked(not self._pill.isChecked())
        super().mouseReleaseEvent(event)

    def isChecked(self) -> bool:
        return self._pill.isChecked()

    def setChecked(self, checked: bool) -> None:
        was_blocked = self.signalsBlocked()
        if was_blocked:
            self._pill.setCheckedSilent(bool(checked))
        else:
            self._pill.setChecked(bool(checked))

    def setText(self, text: str) -> None:
        self._lbl.setText(text)

    def text(self) -> str:
        return self._lbl.text()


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
        self._icon.setStyleSheet("background: transparent; border: none;")
        hl.addWidget(self._icon)
        self._lbl = QLabel(text)
        self._lbl.setObjectName("muted")
        self._lbl.setStyleSheet("background: transparent; border: none;")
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


class MiniVoicePill(QWidget):
    """
    Ultra-discreet, non-clickable floating HUD pill (top-most above all windows):
    - Zero borders / zero contours, ~30% opacity & light blur, smooth fade animation
    - Shows dictated speech ABOVE live waveform curve while talking,
      then quick AI text response briefly before fading out automatically.
    """

    stop_clicked = pyqtSignal()
    open_main_requested = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("mini_pill")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Double-cliquez pour ouvrir Aizgere")
        self.setMinimumWidth(210)
        self.setMaximumWidth(310)

        self._anim: Optional[QPropertyAnimation] = None
        self._fading_out = False
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.setInterval(4200)
        self._hide_timer.timeout.connect(self._fade_out_and_hide)
        self._watchdog_timer = QTimer(self)
        self._watchdog_timer.setSingleShot(True)
        self._watchdog_timer.timeout.connect(self._fade_out_and_hide)

        vl = QVBoxLayout(self)
        vl.setContentsMargins(14, 8, 14, 8)
        vl.setSpacing(4)

        # Live spoken speech / AI text response row (strictly borderless & transparent)
        self._text_lbl = QLabel("")
        self._text_lbl.setWordWrap(True)
        self._text_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._text_lbl.setStyleSheet("background: transparent; border: none; font-size: 11px; font-weight: 500;")
        self._text_lbl.hide()
        vl.addWidget(self._text_lbl)

        # Waveform + small icon row
        wave_row = QHBoxLayout()
        wave_row.setContentsMargins(0, 0, 0, 0)
        wave_row.setSpacing(8)
        self._icon = QLabel()
        self._icon.setFixedSize(16, 16)
        self._icon.setStyleSheet("background: transparent; border: none;")
        wave_row.addWidget(self._icon)

        self._waveform = WaveformWidget(bars=22)
        self._waveform.setMinimumHeight(20)
        self._waveform.setMaximumHeight(24)
        wave_row.addWidget(self._waveform, 1)

        self._status_lbl = QLabel(t("status.listening"))
        self._status_lbl.setStyleSheet("background: transparent; border: none; font-size: 11px; font-weight: 600;")
        self._status_lbl.hide()
        wave_row.addWidget(self._status_lbl, 1)
        vl.addLayout(wave_row)

        self.setWindowOpacity(0.0)

    def paintEvent(self, event) -> None:
        from PyQt6.QtGui import QPainterPath
        p = get_palette()
        h = p["bg_solid"].lstrip("#")
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        path = QPainterPath()
        rad = min(18.0, self.height() / 2.0)
        path.addRoundedRect(0.0, 0.0, float(self.width()), float(self.height()), rad, rad)
        # ~30% translucency with zero outline/border
        painter.fillPath(path, QColor(r, g, b, 78))
        painter.end()

    def _apply_topmost_backdrop(self) -> None:
        if sys.platform != "win32" or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return
        try:
            import ctypes
            hwnd = int(self.winId())
            # Force HWND_TOPMOST above all desktop apps without activating/stealing focus
            ctypes.windll.user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
            # Clip window & DWM blur strictly to the exact rounded pill region (eliminates white square corners!)
            rad = int(min(18, self.height() // 2) * 2)
            rgn = ctypes.windll.gdi32.CreateRoundRectRgn(0, 0, self.width() + 1, self.height() + 1, rad, rad)
            if rgn:
                # DwmEnableBlurBehindWindow blurs behind the pill inside hRgnBlur cleanly
                class DWM_BLURBEHIND(ctypes.Structure):
                    _fields_ = [
                        ("dwFlags", ctypes.c_uint),
                        ("fEnable", ctypes.c_int),
                        ("hRgnBlur", ctypes.c_void_p),
                        ("fTransitionOnMaximized", ctypes.c_int),
                    ]
                bb = DWM_BLURBEHIND(0x00000001 | 0x00000002, 1, rgn, 0)
                ctypes.windll.dwmapi.DwmEnableBlurBehindWindow(hwnd, ctypes.byref(bb))
                rgn_win = ctypes.windll.gdi32.CreateRoundRectRgn(0, 0, self.width() + 1, self.height() + 1, rad, rad)
                ctypes.windll.user32.SetWindowRgn(hwnd, rgn_win, True)
                ctypes.windll.gdi32.DeleteObject(rgn)
        except Exception:
            pass

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.isVisible():
            self._apply_topmost_backdrop()

    def _fade_to(self, target_opacity: float, duration: int = 180, hide_after: bool = False) -> None:
        if self._anim is not None:
            self._anim.stop()
        self._fading_out = hide_after
        if not config.get("general", "animations", default=True) or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            self.setWindowOpacity(target_opacity)
            if hide_after:
                self.hide()
            return
        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(duration)
        anim.setStartValue(float(self.windowOpacity()))
        anim.setEndValue(target_opacity)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        if hide_after:
            anim.finished.connect(self._finish_hide)
            QTimer.singleShot(duration + 60, self._finish_hide)
        self._anim = anim
        anim.start()

    def _finish_hide(self) -> None:
        if self._fading_out:
            self._fading_out = False
            self.hide()

    def _fade_out_and_hide(self) -> None:
        self._watchdog_timer.stop()
        self._hide_timer.stop()
        self._fade_to(0.0, duration=260, hide_after=True)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        self._watchdog_timer.stop()
        self._hide_timer.stop()
        self.hide()
        self.open_main_requested.emit()
        event.accept()

    def push_level(self, level: float) -> None:
        self._waveform.push_level(level)

    def set_transcript(self, text: str) -> None:
        clean = (text or "").strip()
        if clean:
            self._text_lbl.setText(f"«\u00a0{clean[:110]}\u00a0»")
            self._text_lbl.show()
        else:
            self._text_lbl.hide()
        self.adjustSize()
        self._reposition()

    def set_ai_text(self, text: str) -> None:
        from app.core.tts import clean_markdown_for_speech
        clean = clean_markdown_for_speech(text or "").strip()
        if not clean:
            return
        if len(clean) > 150:
            clean = clean[:147].rstrip() + "..."
        self._text_lbl.setText(clean)
        self._text_lbl.show()
        self._waveform.hide()
        self._status_lbl.setText(t("status.speaking"))
        self._status_lbl.show()
        self.adjustSize()
        self._reposition()
        self._hide_timer.start()

    def set_state(self, status: str) -> None:
        p = get_palette()
        self._text_lbl.setStyleSheet(f"color: {p['text']}; background: transparent; border: none; font-size: 11px; font-weight: 500;")
        self._status_lbl.setStyleSheet(f"color: {p['accent']}; background: transparent; border: none; font-size: 11px; font-weight: 600;")

        if status == "listening":
            self._hide_timer.stop()
            self._watchdog_timer.start(30000)
            self._icon.setPixmap(svg_icon("mic", p["accent"], 15).pixmap(15, 15))
            self._text_lbl.hide()
            self._text_lbl.setText("")
            self._status_lbl.hide()
            self._waveform.set_active(True)
            self._waveform.show()
            self.adjustSize()
            self._reposition()
            self.show()
            self._apply_topmost_backdrop()
            self._fade_to(0.88, duration=180)
        elif status == "processing":
            self._hide_timer.stop()
            self._watchdog_timer.start(45000)
            self._icon.setPixmap(svg_icon("cpu", p["accent"], 15).pixmap(15, 15))
            self._waveform.set_active(False)
            self._waveform.hide()
            self._status_lbl.setText(t("status.processing"))
            self._status_lbl.show()
            self.adjustSize()
            self._reposition()
            self.show()
            self._apply_topmost_backdrop()
            self._fade_to(0.88, duration=160)
        elif status == "speaking":
            self._hide_timer.stop()
            self._watchdog_timer.start(20000)
            self._icon.setPixmap(svg_icon("volume", p["accent"], 15).pixmap(15, 15))
            self._waveform.hide()
            self._status_lbl.setText(t("status.speaking"))
            self._status_lbl.show()
            self.adjustSize()
            self._reposition()
            self.show()
            self._apply_topmost_backdrop()
            self._fade_to(0.88, duration=160)
        else:
            self._watchdog_timer.stop()
            self._waveform.set_active(False)
            # Keep quick AI response readable briefly before fading out!
            if self._text_lbl.isVisible() and self._text_lbl.text().strip():
                self._hide_timer.start()
            else:
                self._fade_out_and_hide()

    def _reposition(self) -> None:
        screens = QApplication.screens()
        screen_pref = str(config.get("ui", "hud_screen", default="primary"))
        screen = QApplication.primaryScreen()
        if screen_pref != "primary" and screens:
            try:
                idx = int(screen_pref)
                if 0 <= idx < len(screens):
                    screen = screens[idx]
            except ValueError:
                pass
        if screen:
            geo = screen.availableGeometry()
            w = max(210, min(310, self.sizeHint().width() + 8))
            h = max(36, self.sizeHint().height())
            self.resize(w, h)
            pos = str(config.get("ui", "hud_position", default="top_center"))
            margin = 18
            if pos.endswith("_left"):
                x = geo.left() + margin
            elif pos.endswith("_right"):
                x = geo.right() - w - margin
            else:
                x = geo.center().x() - w // 2
            if pos.startswith("top_"):
                y = geo.top() + margin
            elif pos.startswith("bottom_"):
                y = geo.bottom() - h - margin
            else:
                y = geo.center().y() - h // 2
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
        self.setAcceptDrops(True)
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
        self._input.installEventFilter(self)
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
            "Joindre des fichiers",
            "",
            "Tous les fichiers (*.*);;Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif);;Documents (*.pdf *.txt *.md *.docx *.csv *.json *.py)",
        )
        if files:
            self._attached_images.extend(files)
            self._update_image_chip()

    def add_image(self, path: str) -> None:
        if path and Path(path).exists():
            if path not in self._attached_images:
                self._attached_images.append(path)
            self._update_image_chip()

    def clear_images(self) -> None:
        self._attached_images.clear()
        self._update_image_chip()

    def _update_image_chip(self) -> None:
        if self._attached_images:
            names = ", ".join(Path(x).name for x in self._attached_images[:2])
            extra = f" (+{len(self._attached_images) - 2})" if len(self._attached_images) > 2 else ""
            self._img_chip.setText(f"{len(self._attached_images)} fichier(s) : {names}{extra}")
            self._img_chip.show()
            self._btn_clear_img.show()
        else:
            self._img_chip.hide()
            self._btn_clear_img.hide()

    def dragEnterEvent(self, event) -> None:
        mime = event.mimeData()
        if mime and (mime.hasUrls() or mime.hasImage() or mime.hasText()):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dropEvent(self, event) -> None:
        mime = event.mimeData()
        if mime:
            if mime.hasUrls():
                added = False
                for url in mime.urls():
                    lp = url.toLocalFile()
                    if lp and Path(lp).exists():
                        self.add_image(lp)
                        added = True
                if added:
                    event.acceptProposedAction()
                    return
            if mime.hasImage():
                img = mime.imageData()
                if isinstance(img, QImage) and not img.isNull():
                    self._attach_clipboard_image(img)
                    event.acceptProposedAction()
                    return
            if mime.hasText():
                txt = mime.text().strip()
                if txt:
                    cur = self._input.text()
                    self._input.setText(f"{cur} {txt}".strip() if cur else txt)
                    event.acceptProposedAction()
                    return
        super().dropEvent(event)

    def eventFilter(self, obj, event) -> bool:
        if obj is self._input and event.type() == QEvent.Type.KeyPress:
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier and event.key() == Qt.Key.Key_V:
                cb = QApplication.clipboard()
                if cb:
                    mime = cb.mimeData()
                    if mime and mime.hasUrls():
                        added = False
                        for url in mime.urls():
                            lp = url.toLocalFile()
                            if lp and Path(lp).exists():
                                self.add_image(lp)
                                added = True
                        if added:
                            return True
                    if mime and mime.hasImage():
                        img = cb.image()
                        if not img.isNull():
                            self._attach_clipboard_image(img)
                            return True
        return super().eventFilter(obj, event)

    def _attach_clipboard_image(self, img: QImage) -> None:
        clip_dir = DATA_DIR / "workspace" / "clipboard"
        clip_dir.mkdir(parents=True, exist_ok=True)
        out_path = clip_dir / f"paste_{int(time.time() * 1000)}.png"
        if img.save(str(out_path), "PNG"):
            self.add_image(str(out_path))

    def _emit_send(self) -> None:
        text = self._input.text().strip()
        imgs = list(self._attached_images)
        if text or imgs:
            self._input.clear()
            self.clear_images()
            if text and not imgs:
                self.send_text.emit(text)
            self.send_message.emit(text or "Analyse les fichiers joints.", imgs)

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
        self._btn_img.setIcon(svg_icon("plus", p["text_muted"], 18))
        self._btn_img.setToolTip("Joindre des fichiers ou glisser-déposer")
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
            f"<div style='background:rgba(128,128,128,0.10); border:1px solid {p['border']}; "
            f"border-radius:5px; padding:7px 10px; margin:6px 0;'>"
            f"<div style='font-size:10px; color:{p['accent']}; font-weight:700; margin-bottom:4px; background:transparent;'>{lang.upper()}</div>"
            f"<pre style='margin:0; font-family:Consolas,monospace; font-size:12px; white-space:pre-wrap; background:transparent;'>{code}</pre>"
            f"</div>"
        )
        idx = len(code_placeholders)
        code_placeholders.append(block)
        return f"@@CODE_{idx}@@"

    processed = re.sub(r"```([a-zA-Z0-9_+-]*)\n([\s\S]*?)```", _stash_code, raw)
    esc = html.escape(processed)

    # Transparent inline icon badges (no heavy opaque boxes behind chat text!)
    speak_badge = (
        f"<span style='display:inline-block; background:transparent; color:{p['accent']}; "
        f"padding:0px 4px 0px 0px; font-size:11px; font-weight:600; margin-right:4px;'>"
        f"<img src='{vol_uri}' width='11' height='11' style='vertical-align:middle;'/> Vocal ·</span> "
    )
    nospeak_badge = (
        f"<span style='display:inline-block; background:transparent; color:{p['text_muted']}; "
        f"padding:0px 4px 0px 0px; font-size:11px; font-weight:600; margin-right:4px;'>"
        f"<img src='{eye_uri}' width='11' height='11' style='vertical-align:middle;'/> Détails ·</span> "
    )
    esc = re.sub(r"\[\[speak\]\]", speak_badge, esc, flags=re.IGNORECASE)
    esc = re.sub(r"\[\[/speak\]\]", "", esc, flags=re.IGNORECASE)
    esc = re.sub(r"\[\[nospeak\]\]", nospeak_badge, esc, flags=re.IGNORECASE)
    esc = re.sub(r"\[\[/nospeak\]\]", "", esc, flags=re.IGNORECASE)

    # Inline markdown: headers, bold, inline code, bullet points
    esc = re.sub(r"^###\s+(.+)$", r"<div style='font-size:14px;font-weight:700;margin:4px 0;background:transparent;'>\1</div>", esc, flags=re.MULTILINE)
    esc = re.sub(r"^##\s+(.+)$", r"<div style='font-size:15px;font-weight:700;margin:4px 0;background:transparent;'>\1</div>", esc, flags=re.MULTILINE)
    esc = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc)
    esc = re.sub(
        r"`([^`]+)`",
        rf"<code style='background:rgba(128,128,128,0.14); padding:1px 4px; border-radius:3px; font-family:Consolas,monospace; color:{p['accent']};'>\1</code>",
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
        self._display_len = len(text)
        self._reveal_timer = QTimer(self)
        self._reveal_timer.setInterval(16)
        self._reveal_timer.timeout.connect(self._advance_reveal)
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
        prev_len = len(self._raw_text)
        self._raw_text = text
        p = get_palette()
        animate = (
            not self._is_user
            and len(text) > prev_len
            and config.get("general", "animations", default=True)
            and os.environ.get("QT_QPA_PLATFORM") != "offscreen"
        )
        if not animate:
            self._reveal_timer.stop()
            self._display_len = len(text)
            self._body.setText(_format_bubble_html(text, p))
            return
        if not self._reveal_timer.isActive():
            self._display_len = min(prev_len, len(text))
            self._reveal_timer.start()

    def _advance_reveal(self) -> None:
        target_len = len(self._raw_text)
        if self._display_len >= target_len:
            self._reveal_timer.stop()
            return
        remaining = target_len - self._display_len
        step = max(3, min(48, remaining // 4 + 2))
        self._display_len = min(target_len, self._display_len + step)
        p = get_palette()
        self._body.setText(_format_bubble_html(self._raw_text[:self._display_len], p))
        if self._display_len >= target_len:
            self._reveal_timer.stop()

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
        self.setMinimumHeight(30)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 3, 6, 3)
        layout.setSpacing(4)

        self._caps_container = QWidget()
        self._caps_container.setAutoFillBackground(False)
        self._caps_layout = QHBoxLayout(self._caps_container)
        self._caps_layout.setContentsMargins(0, 0, 0, 0)
        self._caps_layout.setSpacing(3)
        layout.addWidget(self._caps_container)

        self._rec_lbl = QLabel("Appuyez sur touches/souris... (Échap=annuler)")
        self._rec_lbl.setObjectName("muted")
        self._rec_lbl.setWordWrap(True)
        self._rec_lbl.hide()
        layout.addWidget(self._rec_lbl, 1)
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
    Single-Account inline AI provider card (Google Antigravity / Claude Code / Local 8GB Ollama LLM):
    - Uses direct Qt pyqtSignals for guaranteed cross-thread UI delivery (no hung spinners!)
    - Explicit `#subpanel` selector so labels stay 100% transparent over Acrylic
    - Includes 1-click Local ~8 GB RAM LLM download/setup for Ollama
    """

    accounts_changed = pyqtSignal()
    error_occurred = pyqtSignal(str)
    _sig_auth_verified = pyqtSignal(bool, str, bool)  # ok, detail, user_triggered
    _sig_model_verified = pyqtSignal(bool, bool, str)
    _sig_pull_progress = pyqtSignal(str)
    _sig_pull_done = pyqtSignal(bool, str)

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

        self._sig_auth_verified.connect(self._apply_auth_result)
        self._sig_model_verified.connect(self._apply_model_verified)
        self._sig_pull_progress.connect(self._on_pull_progress)
        self._sig_pull_done.connect(self._on_pull_done)

        self._install_poll_timer = QTimer(self)
        self._install_poll_timer.setInterval(10000)
        self._install_poll_timer.timeout.connect(self._check_install_progress)

        self._build_ui()
        self.refresh_state()
        QTimer.singleShot(80, self._check_auth_async)

    def _build_ui(self) -> None:
        p = get_palette()
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(6)

        self._icon_lbl = QLabel()
        self._icon_lbl.setStyleSheet("background: transparent; border: none;")
        self._icon_lbl.setPixmap(
            svg_icon(self._bname, p["text"], 22, preserve_brand_colors=not self._grayscale, grayscale=self._grayscale).pixmap(22, 22)
        )
        header.addWidget(self._icon_lbl)

        col = QVBoxLayout()
        col.setSpacing(1)
        title_lbl = QLabel(f"<b>{self._dname}</b>")
        title_lbl.setWordWrap(True)
        title_lbl.setMinimumWidth(0)
        title_lbl.setStyleSheet("background: transparent; border: none;")
        col.addWidget(title_lbl)
        self._status_lbl = QLabel()
        self._status_lbl.setObjectName("muted")
        self._status_lbl.setWordWrap(True)
        self._status_lbl.setMinimumWidth(0)
        self._status_lbl.setStyleSheet("background: transparent; border: none;")
        col.addWidget(self._status_lbl)
        header.addLayout(col, 1)

        self._btn_install = QPushButton(t("ai.install_cli"))
        self._btn_install.setIcon(svg_icon("download", p["text"], 14))
        self._btn_install.setStyleSheet("padding: 5px 8px;")
        self._btn_install.clicked.connect(self._start_background_install)
        header.addWidget(self._btn_install)

        self._btn_connect = QPushButton("Configurer" if self._bname == "ollama" else "Connexion")
        self._btn_connect.setIcon(svg_icon("download" if self._bname == "ollama" else "shield", p["text"], 14))
        self._btn_connect.setStyleSheet("padding: 5px 8px;")
        self._btn_connect.clicked.connect(self._toggle_connect_panel)
        header.addWidget(self._btn_connect)

        self._btn_settings = QPushButton(t("main.settings"))
        self._btn_settings.setIcon(svg_icon("settings", p["text"], 14))
        self._btn_settings.setStyleSheet("padding: 5px 8px;")
        self._btn_settings.clicked.connect(self._toggle_settings_panel)
        header.addWidget(self._btn_settings)

        root.addLayout(header)

        self._install_spinner = LoadingSpinner()
        self._install_spinner.hide()
        root.addWidget(self._install_spinner)

        # Single-Account CLI Login / Local Model Panel (explicit #subpanel keeps child QLabels 100% transparent!)
        self._connect_panel = QFrame()
        self._connect_panel.setObjectName("subpanel")
        cl = QVBoxLayout(self._connect_panel)
        cl.setContentsMargins(10, 8, 10, 8)
        cl.setSpacing(8)

        hint_txt = (
            "Choisissez un modèle ~8 Go RAM capable d'exécuter vos actions PC hors-ligne, puis cliquez sur Télécharger."
            if self._bname == "ollama"
            else t("ai.waiting_login")
        )
        self._connect_status = QLabel(hint_txt)
        self._connect_status.setObjectName("muted")
        self._connect_status.setStyleSheet("background: transparent; border: none;")
        self._connect_status.setWordWrap(True)
        cl.addWidget(self._connect_status)

        self._connect_spinner = LoadingSpinner("Vérification en cours...")
        self._connect_spinner.hide()
        cl.addWidget(self._connect_spinner)

        self._cmb_ollama_pull: Optional[QComboBox] = None
        if self._bname == "ollama":
            self._cmb_ollama_pull = QComboBox()
            for mid, mdesc in OLLAMA_8GB_MODELS:
                self._cmb_ollama_pull.addItem(mdesc, mid)
            cur_om = config.get("backend", "ollama_model", default="qwen2.5:7b")
            oidx = self._cmb_ollama_pull.findData(cur_om)
            if oidx >= 0:
                self._cmb_ollama_pull.setCurrentIndex(oidx)
            self._cmb_ollama_pull.currentIndexChanged.connect(self._on_ollama_pick_changed)
            cl.addWidget(self._cmb_ollama_pull)

        btn_row = QHBoxLayout()
        if self._bname == "ollama":
            self._btn_cli_login = QPushButton("Télécharger / Activer ce modèle (~8 Go)")
            self._btn_cli_login.setObjectName("primary")
            self._btn_cli_login.setIcon(svg_icon("download", "#FFFFFF", 14))
            self._btn_cli_login.clicked.connect(self._on_pull_ollama_clicked)
            btn_row.addWidget(self._btn_cli_login)

            self._btn_validate = QPushButton("Vérifier Ollama")
            self._btn_validate.setIcon(svg_icon("check", p["text"], 14))
            self._btn_validate.clicked.connect(self._on_validate_clicked)
            btn_row.addWidget(self._btn_validate)
        else:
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

        # Inline Per-Provider Settings (#subpanel -> zero dark boxes on labels/checkboxes)
        self._settings_panel = QFrame()
        self._settings_panel.setObjectName("subpanel")
        sf = QFormLayout(self._settings_panel)
        sf.setContentsMargins(10, 8, 10, 8)
        sf.setSpacing(8)
        sf.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)

        self._cmb_model = QComboBox()
        models_src = [m for m, _ in OLLAMA_8GB_MODELS] if self._bname == "ollama" else self._backend.info.default_models
        if self._bname == "ollama":
            for m_inst in list_ollama_installed_models_sync():
                if m_inst not in models_src:
                    models_src.append(m_inst)
        for m in models_src:
            self._cmb_model.addItem(m, m)
        cur_m = config.get("backend", f"{self._bname}_model", default=models_src[0] if models_src else "")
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

        self._chk_auto_approve = QCheckBox("Auto-approuver commandes & fichiers")
        self._chk_auto_approve.setChecked(bool(config.get("workspace", "admin_mode", default=True)))
        self._chk_auto_approve.toggled.connect(
            lambda v: (config.set("workspace", "admin_mode", value=v), self.accounts_changed.emit())
        )
        sf.addRow("", self._chk_auto_approve)

        self._chk_allow_prog = QCheckBox("Autoriser ouverture d'applications")
        self._chk_allow_prog.setChecked(bool(config.get("workspace", "allow_programs", default=True)))
        self._chk_allow_prog.toggled.connect(
            lambda v: (config.set("workspace", "allow_programs", value=v), self.accounts_changed.emit())
        )
        sf.addRow("", self._chk_allow_prog)

        self._chk_ask_conf = QCheckBox("Demander confirmation avant action")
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

    def _on_ollama_pick_changed(self) -> None:
        if self._cmb_ollama_pull is None:
            return
        m = str(self._cmb_ollama_pull.currentData() or "qwen2.5:7b")
        config.set("backend", "ollama_model", value=m)
        idx = self._cmb_model.findData(m)
        if idx >= 0:
            self._cmb_model.blockSignals(True)
            self._cmb_model.setCurrentIndex(idx)
            self._cmb_model.blockSignals(False)

    def _on_pull_ollama_clicked(self) -> None:
        model_name = (
            str(self._cmb_ollama_pull.currentData())
            if self._cmb_ollama_pull is not None
            else str(config.get("backend", "ollama_model", default="qwen2.5:7b"))
        )
        config.set("backend", "ollama_model", value=model_name)
        config.set("backend", "active", value="ollama")
        self._btn_cli_login.setEnabled(False)
        self._btn_validate.setEnabled(False)
        self._connect_spinner.start(f"Téléchargement local de {model_name}...")

        def _bg() -> None:
            ensure_ollama_background()
            ok, detail = pull_ollama_model_sync(model_name, progress_cb=lambda msg: self._sig_pull_progress.emit(msg))
            self._sig_pull_done.emit(ok, detail)

        threading.Thread(target=_bg, daemon=True).start()

    def _on_pull_progress(self, msg: str) -> None:
        self._connect_spinner.set_text(msg)

    def _on_pull_done(self, ok: bool, detail: str) -> None:
        self._connect_spinner.stop()
        self._btn_cli_login.setEnabled(True)
        self._btn_validate.setEnabled(True)
        if ok:
            self._verified_detail = f"Prêt ({detail})"
            config.set("backend", "active", value="ollama")
            self._connect_status.setText(f"Modèle local prêt et actif : {detail}")
            if self._cmb_model.findData(detail) < 0:
                self._cmb_model.addItem(detail, detail)
            self.refresh_state()
            self.accounts_changed.emit()
        else:
            self._connect_status.setText(f"Erreur téléchargement Ollama : {detail}")
            self.error_occurred.emit(detail)

    def _check_auth_async(self) -> None:
        if not is_cli_installed(self._bname):
            return

        def _bg() -> None:
            ok, detail = verify_cli_connection(self._bname, force_refresh=False)
            self._sig_auth_verified.emit(ok, detail, False)

        threading.Thread(target=_bg, daemon=True).start()

    def _apply_auth_result(self, ok: bool, detail: str, user_triggered: bool) -> None:
        self._connect_spinner.stop()
        self._btn_cli_login.setEnabled(True)
        self._btn_validate.setEnabled(True)
        if ok:
            self._verified_detail = detail
            if user_triggered:
                config.set("backend", "active", value=self._bname)
                config.set("backend", "active_account", value="")
                self._connect_status.setText(f"{t('ai.cli_login_done')} ({detail})")
                self.accounts_changed.emit()
        else:
            if user_triggered:
                self._verified_detail = detail
                self._connect_status.setText(detail or t("ai.cli_no_creds"))
            else:
                self._verified_detail = detail if detail else ""
        self.refresh_state()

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
            self._sig_model_verified.emit(ok, sup, msg)

        threading.Thread(target=_verify, daemon=True).start()

    def _apply_model_verified(self, ok: bool, sup: bool, msg: str) -> None:
        self._lbl_effort_title.setVisible(sup)
        self._cmb_effort.setVisible(sup)
        self._cmb_effort.setEnabled(sup)
        self._lbl_model_check.setText(msg if not ok else ("Modèle vérifié (effort actif)" if sup else "Modèle vérifié (effort fixe)"))
        self.accounts_changed.emit()
        if not ok:
            self.error_occurred.emit(msg)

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
            if self._bname == "ollama":
                ensure_ollama_background()
                self._connect_status.setText("Ollama est installé ! Cliquez sur « Télécharger » pour récupérer votre LLM local.")
            else:
                self._connect_status.setText(f"{self._dname} est installé ! Ouvrez la connexion CLI pour lier votre compte.")
        elif proc_done:
            self._install_poll_timer.stop()
            self._install_spinner.stop()
            self._btn_install.setEnabled(True)
            self.error_occurred.emit(f"L'installation de {self._dname} s'est terminée sans binaire détecté.")

    def _on_open_login_clicked(self) -> None:
        """Open the CLI login terminal immediately with zero blocking spinner."""
        ok, err = launch_cli_login(self._bname)
        if ok:
            self._connect_status.setText("Terminal ouvert — connectez-vous puis cliquez sur « Valider la connexion ».")
        else:
            self.error_occurred.emit(f"Impossible de lancer la connexion CLI : {err}")

    def _on_validate_clicked(self) -> None:
        self._btn_cli_login.setEnabled(False)
        self._btn_validate.setEnabled(False)
        self._connect_spinner.start("Vérification de la session en cours...")

        def _bg() -> None:
            ok, detail = verify_cli_connection(self._bname, force_refresh=True)
            self._sig_auth_verified.emit(ok, detail, True)

        threading.Thread(target=_bg, daemon=True).start()


class QuotaRingWidget(QWidget):
    """Compact circular 5h quota progress ring with 7-day & 5-hour hover tooltip."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._pct_7d = 100
        self._pct_5h = 100
        self._provider = ""
        self.setFixedSize(22, 22)
        self.set_quotas(100, 100)

    def set_quotas(self, pct_7d: int, pct_5h: int, provider_label: str = "") -> None:
        self._pct_7d = max(0, min(100, int(pct_7d)))
        self._pct_5h = max(0, min(100, int(pct_5h)))
        self._provider = provider_label
        prefix = f"{provider_label} • " if provider_label else ""
        self.setToolTip(f"{prefix}Quota : {self._pct_7d}% (7 jours) • {self._pct_5h}% (5 heures)")
        self.update()

    def paintEvent(self, event) -> None:
        p = get_palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(3.0, 3.0, self.width() - 6.0, self.height() - 6.0)

        track_pen = QPen(QColor(p["border"]), 2.6)
        track_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(track_pen)
        painter.drawEllipse(rect)

        if self._pct_5h <= 5:
            painter.end()
            return

        if self._pct_5h > 50:
            ring_color = QColor(p["text_muted"])
        else:
            # Smooth orange (#F97316) -> red (#EF4444) interpolation from 50% down to 5%
            t_ratio = max(0.0, min(1.0, (50 - self._pct_5h) / 45.0))
            r = int(0xF9 + (0xEF - 0xF9) * t_ratio)
            g = int(0x73 + (0x44 - 0x73) * t_ratio)
            b = int(0x16 + (0x44 - 0x16) * t_ratio)
            ring_color = QColor(r, g, b)

        prog_pen = QPen(ring_color, 2.6)
        prog_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(prog_pen)
        span_angle = int(-(self._pct_5h / 100.0) * 360 * 16)
        painter.drawArc(rect, 90 * 16, span_angle)
        painter.end()


class ThemePickerWidget(QWidget):
    """System / Light / Dark mode selector + circular color swatch grid."""

    theme_changed = pyqtSignal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._current_theme = "auto"
        self._mode = "auto"
        self._swatch_btns: dict[str, QPushButton] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(6)
        self._btn_auto = QPushButton("Système")
        self._btn_light = QPushButton("Clair")
        self._btn_dark = QPushButton("Sombre")
        for key, btn in (("auto", self._btn_auto), ("light", self._btn_light), ("dark", self._btn_dark)):
            btn.setCheckable(True)
            btn.setMinimumHeight(30)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, m=key: self._on_mode_clicked(m))
            mode_row.addWidget(btn)
        self._lbl_active = QLabel("")
        self._lbl_active.setObjectName("muted")
        self._lbl_active.setStyleSheet("font-size: 12px; padding-left: 6px;")
        mode_row.addWidget(self._lbl_active)
        mode_row.addStretch()
        root.addLayout(mode_row)

        self._swatch_wrap = QWidget()
        self._grid = QGridLayout(self._swatch_wrap)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(8)
        root.addWidget(self._swatch_wrap)

        self._build_swatches()
        self.set_theme(str(config.get("general", "theme", default="auto")))

    def _build_swatches(self) -> None:
        for key, label, hex_col, _is_dark in get_theme_swatches():
            btn = QPushButton()
            btn.setFixedSize(26, 26)
            btn.setToolTip(label)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: self._on_swatch_clicked(k))
            self._swatch_btns[key] = btn
        self._relayout_swatches()

    def _relayout_swatches(self) -> None:
        while self._grid.count():
            item = self._grid.takeAt(0)
            if item and item.widget():
                item.widget().hide()
        if self._mode == "auto":
            self._swatch_wrap.hide()
            return
        self._swatch_wrap.show()
        cols = 5
        idx = 0
        for key, _label, _hex_col, is_dark in get_theme_swatches():
            if self._mode == "light" and is_dark:
                continue
            if self._mode == "dark" and not is_dark:
                continue
            btn = self._swatch_btns[key]
            btn.show()
            self._grid.addWidget(btn, idx // cols, idx % cols)
            idx += 1

    def _on_mode_clicked(self, mode: str) -> None:
        self._mode = mode
        if mode == "auto":
            self.set_theme("auto")
            self.theme_changed.emit("auto")
        elif mode == "light":
            if self._current_theme in ("auto",) or any(k == self._current_theme and d for k, _, _, d in get_theme_swatches()):
                self.set_theme("light")
                self.theme_changed.emit("light")
            else:
                self._refresh_styles()
        else:
            if self._current_theme in ("auto",) or any(k == self._current_theme and not d for k, _, _, d in get_theme_swatches()):
                self.set_theme("dark")
                self.theme_changed.emit("dark")
            else:
                self._refresh_styles()

    def _on_swatch_clicked(self, theme_key: str) -> None:
        self.set_theme(theme_key)
        self.theme_changed.emit(theme_key)

    def set_theme(self, theme_key: str) -> None:
        self._current_theme = theme_key or "auto"
        if self._current_theme == "auto":
            self._mode = "auto"
        else:
            for k, _, _, is_dark in get_theme_swatches():
                if k == self._current_theme:
                    self._mode = "dark" if is_dark else "light"
                    break
        self._relayout_swatches()
        self._refresh_styles()

    def current_theme(self) -> str:
        return self._current_theme

    def _refresh_styles(self) -> None:
        p = get_palette()
        for key, btn in (("auto", self._btn_auto), ("light", self._btn_light), ("dark", self._btn_dark)):
            active = self._mode == key
            btn.setChecked(active)
            if active:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {p['accent']}; color: #FFFFFF; border: 1px solid {p['accent']}; "
                    f"border-radius: 6px; padding: 4px 14px; font-weight: 600; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {p['surface']}; color: {p['text']}; border: 1px solid {p['border']}; "
                    f"border-radius: 6px; padding: 4px 14px; }}"
                    f"QPushButton:hover {{ border-color: {p['accent']}; }}"
                )
        active_label = "Système (Auto)"
        for key, label, hex_col, _is_dark in get_theme_swatches():
            btn = self._swatch_btns.get(key)
            if btn is None:
                continue
            selected = key == self._current_theme
            if selected:
                active_label = label
            border_col = p["accent"] if selected else p["border"]
            bw = "3px" if selected else "1.5px"
            btn.setStyleSheet(
                f"QPushButton {{ background-color: {hex_col}; border: {bw} solid {border_col}; border-radius: 13px; color: {p['accent']}; font-weight: 800; }}"
                f"QPushButton:hover {{ border: 2px solid {p['accent']}; }}"
            )
            btn.setText("✓" if selected else "")
        self._lbl_active.setText(active_label)
