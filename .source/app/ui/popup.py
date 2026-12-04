"""
AiVoice — Unified Fast-Startup Single-Window Shell

- Top-left: AiVoice logo + title only (clean header)
- Center: Compact Markdown ChatBubbles (non-shifting Copy/Reply) + Slim Progress Bar + MorphBar
  - Live STT partial transcript preview inside MorphBar while speaking
  - Manual Stop keeps recognized text in the input bar instead of losing it
- Bottom-left: Flat compact grayscale AI icon + account | Model + Effort (auto-disabled if unsupported) + Credits % | clickable active folder
- Bottom-right: Borderless icon-only New Chat, Mute, Settings
- Headless MiniVoicePill mode: Ctrl+Alt+Space runs voice -> AI -> TTS without opening main window
"""

from __future__ import annotations

import asyncio
import inspect
import os
import re
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import (
    QEasingCurve,
    QObject,
    QPoint,
    QPropertyAnimation,
    QSequentialAnimationGroup,
    QSize,
    Qt,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import QAction, QCloseEvent, QColor, QDragEnterEvent, QDropEvent, QFontMetrics, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.core.audio_devices import play_sound_cue
from app.core.cli_auth import (
    get_account_display_and_credits,
    list_all_account_model_choices,
    model_supports_effort,
    query_quota_percentage_sync,
    verify_model_selection,
)
from app.core.cli_runner import get_backend
from app.core.config import DEFAULT_WORKSPACE_BASE, config
from app.core.i18n import t
from app.core.logger import conversation_logger
from app.core.win_taskbar import apply_win32_window_icons, update_windows_jump_list
from app.ui.theme import apply_windows_acrylic, get_palette, svg_icon
from app.ui.widgets import (
    AnimatedStack,
    ChatBubble,
    MiniVoicePill,
    MorphBar,
    QuotaRingWidget,
    ToastNotification,
    dispatch_to_main,
    init_main_dispatcher,
)

_BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).parent.parent.parent))
ASSETS_DIR = _BASE_DIR / "assets"


def init_session_workspace() -> str:
    """Create a timestamped working folder inside portable AiVoiceData/workspace when enabled."""
    base = Path(config.get("workspace", "base_dir", default=str(DEFAULT_WORKSPACE_BASE)))
    try:
        base.mkdir(parents=True, exist_ok=True)
    except Exception:
        base = DEFAULT_WORKSPACE_BASE
        base.mkdir(parents=True, exist_ok=True)

    if config.get("workspace", "auto_create_session_dir", default=True):
        stamp = datetime.now().strftime("Session_%Y-%m-%d_%H-%M-%S")
        session_dir = base / stamp
        session_dir.mkdir(parents=True, exist_ok=True)
        config.set("workspace", "current_dir", value=str(session_dir))
        conversation_logger.log_event("WORKSPACE", "Created session folder", str(session_dir))
        return str(session_dir)

    config.set("workspace", "current_dir", value=str(base))
    return str(base)


class AIWorker(QObject):
    """Runs live STT -> Backend query -> Real-time Streaming TTS in an asyncio thread."""

    partial_transcript = pyqtSignal(str)
    transcript_to_input = pyqtSignal(str)
    transcript_ready = pyqtSignal(str)
    token_received = pyqtSignal(str)
    response_complete = pyqtSignal(str)
    error_occurred = pyqtSignal(str)
    status_changed = pyqtSignal(str)
    audio_level = pyqtSignal(float)

    def __init__(self) -> None:
        super().__init__()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._query_task: Optional[asyncio.Task] = None
        self._recorder = None
        self._cancelled = False
        self._manual_stop = False
        self._headless = False
        self._pre_prompt_sent = False

    def reset_session_prompt(self, sent: bool = False) -> None:
        self._pre_prompt_sent = sent

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def start_recording(self, headless: bool = False) -> None:
        self._headless = headless
        self._manual_stop = False
        if self._loop:
            asyncio.run_coroutine_threadsafe(self._record_and_transcribe(), self._loop)

    def stop_recording(self) -> None:
        self._manual_stop = True
        if self._recorder:
            self._recorder.stop()

    def submit_text(self, text: str, image_paths: Optional[list[str]] = None) -> None:
        if self._loop and (text.strip() or image_paths):
            pre_prompt = "" if self._pre_prompt_sent else config.get("prompt", "pre_prompt", default="")
            self._pre_prompt_sent = True
            self._query_task = asyncio.run_coroutine_threadsafe(
                self._run_query_and_speak(text.strip(), pre_prompt, image_paths=list(image_paths or [])),
                self._loop,
            )  # type: ignore[assignment]

    def cancel(self) -> None:
        self._cancelled = True
        self._manual_stop = False
        if self._recorder:
            self._recorder.stop()
        if self._query_task and not self._query_task.done():
            self._query_task.cancel()
        if self._loop:
            asyncio.run_coroutine_threadsafe(self._cancel_tts(), self._loop)
        self.status_changed.emit("idle")

    async def _cancel_tts(self) -> None:
        from app.core.tts import tts_player

        await tts_player.cancel()

    async def _record_and_transcribe(self) -> None:
        import numpy as np
        from app.core.stt import AudioRecorder, transcribe

        self._cancelled = False
        self._manual_stop = False
        self.status_changed.emit("listening")
        play_sound_cue("ping_start")

        def _on_chunk(chunk) -> None:
            rms = float(np.sqrt(np.mean(chunk ** 2))) if len(chunk) else 0.0
            self.audio_level.emit(min(1.0, rms * 8.0))

        self._recorder = AudioRecorder(on_audio_chunk=_on_chunk)
        try:
            self._recorder.start()
        except Exception as e:
            conversation_logger.log_exception("AudioRecorder.start", e)
            self.error_occurred.emit(f"Microphone error: {e}")
            self.status_changed.emit("error")
            return

        # Live partial transcript updates while recording is active
        last_len = 0

        async def _live_preview_loop() -> None:
            nonlocal last_len
            while self._recorder and getattr(self._recorder, "is_recording", False) and not self._cancelled:
                await asyncio.sleep(1.6)
                if not self._recorder or not getattr(self._recorder, "is_recording", False) or self._cancelled:
                    break
                cur_audio = self._recorder.get_audio_array()
                if len(cur_audio) >= 6400 and len(cur_audio) > last_len + 3200:
                    last_len = len(cur_audio)
                    try:
                        partial = await transcribe(cur_audio)
                        if partial and not self._cancelled:
                            self.partial_transcript.emit(partial)
                    except Exception:
                        pass

        preview_task = asyncio.create_task(_live_preview_loop())
        await asyncio.get_event_loop().run_in_executor(
            None, self._recorder.wait_until_stopped, 45.0
        )
        preview_task.cancel()
        play_sound_cue("ping_stop")

        if self._cancelled:
            self.status_changed.emit("idle")
            return

        audio = self._recorder.get_audio_array()
        if len(audio) < 1600:
            self.status_changed.emit("idle")
            return

        self.status_changed.emit("processing")
        if not self._manual_stop:
            play_sound_cue("thinking")

        try:
            transcript = await transcribe(audio)
            conversation_logger.log_event("STT", "Transcribed", f"chars={len(transcript)} manual_stop={self._manual_stop}")
            if not transcript:
                self.status_changed.emit("idle")
                return

            auto_send = bool(config.get("stt", "auto_send_after_speech", default=True))
            if (self._manual_stop or not auto_send) and not self._headless:
                # Place recognized text in MorphBar input box instead of auto-sending
                self.transcript_to_input.emit(transcript)
                self.status_changed.emit("idle")
                return

            self.transcript_ready.emit(transcript)
            pre_prompt = "" if self._pre_prompt_sent else config.get("prompt", "pre_prompt", default="")
            self._pre_prompt_sent = True
            await self._run_query_and_speak(transcript, pre_prompt)
        except Exception as e:
            conversation_logger.log_exception("STT.transcribe", e)
            self.error_occurred.emit(f"STT error: {e}")
            self.status_changed.emit("error")

    async def _run_query_and_speak(
        self, text: str, pre_prompt: str, image_paths: Optional[list[str]] = None
    ) -> None:
        from app.core.accounts import account_manager
        from app.core.tts import tts_player

        self._cancelled = False
        self.status_changed.emit("processing")
        play_sound_cue("thinking")

        backend_name = config.get("backend", "active", default="antigravity")
        account_id = config.get("backend", "active_account", default="")
        profile = account_manager.get(account_id) if account_id else None
        if profile is None:
            actives = [a for a in account_manager.list_for_backend(backend_name) if a.active]
            profile = actives[0] if actives else None

        model = str(config.get("backend", f"{backend_name}_model", default=""))

        try:
            backend = get_backend(backend_name)
        except ValueError as e:
            self.error_occurred.emit(str(e))
            self.status_changed.emit("error")
            return

        tts_queue: asyncio.Queue[Optional[str]] = asyncio.Queue()

        async def _tts_consumer() -> None:
            while True:
                sentence = await tts_queue.get()
                if sentence is None or self._cancelled:
                    break
                if not tts_player.is_muted:
                    self.status_changed.emit("speaking")
                    try:
                        await tts_player.speak(sentence, interrupt_current=False)
                    except Exception as te:
                        conversation_logger.log_event("TTS", "Sentence TTS skip", str(te), level="WARN")

        consumer_task = asyncio.create_task(_tts_consumer())
        full_response: list[str] = []
        pending_speech = ""

        try:
            q_kwargs: dict = {
                "prompt": text,
                "pre_prompt": pre_prompt,
                "model": model,
                "profile": profile,
                "stream": config.get("backend", "streaming", default=True),
            }
            if image_paths and "image_paths" in inspect.signature(backend.query).parameters:
                q_kwargs["image_paths"] = image_paths

            async for chunk in backend.query(**q_kwargs):
                if self._cancelled:
                    break
                self.token_received.emit(chunk)
                full_response.append(chunk)
                pending_speech += chunk

                # Never split mid-tag while [[nospeak]] or ``` code blocks remain unclosed
                low_buf = pending_speech.lower()
                unclosed_nospeak = low_buf.count("[[nospeak]]") > low_buf.count("[[/nospeak]]")
                unclosed_speak = low_buf.count("[[speak]]") > low_buf.count("[[/speak]]")
                unclosed_code = (pending_speech.count("```") % 2) == 1
                if unclosed_nospeak or unclosed_speak or unclosed_code:
                    continue

                # If [[/speak]] just closed, flush cleanly in one natural spoken phrase
                if "[[/speak]]" in low_buf:
                    cleaned = pending_speech.strip()
                    if cleaned:
                        await tts_queue.put(cleaned)
                    pending_speech = ""
                    continue

                parts = re.split(r"(?<=[.!?\n])\s+", pending_speech)
                if len(parts) > 1:
                    for complete_sent in parts[:-1]:
                        if complete_sent.strip():
                            await tts_queue.put(complete_sent.strip())
                    pending_speech = parts[-1]
        except asyncio.CancelledError:
            pass
        except Exception as e:
            conversation_logger.log_exception("backend.query", e)
            self.error_occurred.emit(f"{e}")
            self.status_changed.emit("error")
        finally:
            if pending_speech.strip() and not self._cancelled:
                await tts_queue.put(pending_speech.strip())
            await tts_queue.put(None)
            await consumer_task

        complete_text = "".join(full_response).strip()
        self.response_complete.emit(complete_text)
        if not self._cancelled:
            self.status_changed.emit("muted" if tts_player.is_muted else "idle")


class _HoverFolderBar(QWidget):
    """Bottom working directory bar: gray italic path + tiny fixed-size hover folder icon (0 layout shift)."""

    def __init__(self, on_open, on_pick, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._path = ""
        self.setAutoFillBackground(False)
        hl = QHBoxLayout(self)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(4)

        self._btn_pick = QPushButton()
        self._btn_pick.setObjectName("folder_path_btn")
        self._btn_pick.setFixedHeight(18)
        self._btn_pick.setIconSize(QSize(11, 11))
        self._btn_pick.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_pick.clicked.connect(on_pick)
        hl.addWidget(self._btn_pick)

        self._btn_open = QPushButton()
        self._btn_open.setObjectName("folder_open_btn")
        self._btn_open.setFixedSize(18, 18)
        self._btn_open.setIconSize(QSize(12, 12))
        self._btn_open.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_open.setToolTip("Ouvrir directement ce dossier")
        self._btn_open.clicked.connect(on_open)
        self._open_eff = QGraphicsOpacityEffect(self._btn_open)
        self._open_eff.setOpacity(0.0)
        self._btn_open.setGraphicsEffect(self._open_eff)
        hl.addWidget(self._btn_open)

    def set_path(self, path_str: str) -> None:
        self._path = path_str
        p = get_palette()
        self._btn_open.setIcon(svg_icon("folder-open", p["accent"], 12))
        self._btn_pick.setIcon(svg_icon("file-text", p["text_muted"], 11))
        elided = QFontMetrics(self._btn_pick.font()).elidedText(path_str, Qt.TextElideMode.ElideMiddle, 310)
        self._btn_pick.setText(elided)
        self._btn_pick.setToolTip(f"Dossier actif : {path_str} (cliquer pour changer)")

    def enterEvent(self, event) -> None:
        self._open_eff.setOpacity(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._open_eff.setOpacity(0.0)
        super().leaveEvent(event)


class _HoverIconBtn(QPushButton):
    """Discrete gray icon button that reveals full color/accent & border on mouse hover."""

    def __init__(self, icon_name: str, size: int = 17, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self._icon_size = size
        self._hovered = False
        self._active_color: Optional[str] = None
        self.setObjectName("ghost_icon")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_icon()

    def set_icon_spec(self, icon_name: str, active_color: Optional[str] = None) -> None:
        self._icon_name = icon_name
        self._active_color = active_color
        self.refresh_icon()

    def refresh_icon(self) -> None:
        p = get_palette()
        if self._active_color:
            col = self._active_color
        elif self._hovered:
            col = p["accent"]
        else:
            col = p["text_muted"]
        self.setIcon(svg_icon(self._icon_name, col, self._icon_size))

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.refresh_icon()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.refresh_icon()
        super().leaveEvent(event)


class VoicePopup(QMainWindow):
    """Unified Aizgere window with flat aesthetic, true Acrylic, and MiniVoicePill."""

    status_changed = pyqtSignal(str)
    shortcuts_updated = pyqtSignal()
    history_changed = pyqtSignal()
    _sig_quick_choices = pyqtSignal(list)
    _sig_quota_updated = pyqtSignal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        init_main_dispatcher()
        self.setWindowTitle(t("app.name"))
        self.resize(
            max(640, int(config.get("ui", "popup_width", default=1020))),
            max(500, int(config.get("ui", "popup_height", default=700))),
        )
        self.setMinimumSize(420, 440)
        self.setAcceptDrops(True)
        # Set WA_TranslucentBackground before show() so DWM Acrylic toggles opacity cleanly without black frames
        if sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        taskbar_icon = ASSETS_DIR / "icon_taskbar.ico"
        if not taskbar_icon.exists():
            taskbar_icon = ASSETS_DIR / "icon_taskbar.png"
        if taskbar_icon.exists():
            self.setWindowIcon(QIcon(str(taskbar_icon)))

        self._status = "idle"
        self._has_messages = False
        self._headless_mode = False
        self._conv_id = datetime.now().strftime("conv_%Y%m%d_%H%M%S_%f")
        self._reply_context = ""
        self._current_bubble: Optional[ChatBubble] = None
        self._bubbles: list[ChatBubble] = []
        self._startup_anim: Optional[QPropertyAnimation] = None
        self._shake_anim = None
        self._pulse_anim = None
        self._settings_view = None
        self._onboarding_view = None
        self._toast: Optional[ToastNotification] = None
        self._mini_pill = MiniVoicePill()
        self._mini_pill.stop_clicked.connect(self.stop_speaking)
        self._mini_pill.open_main_requested.connect(self.show_with_animation)
        self._sig_quick_choices.connect(self._apply_quick_choices)
        self._sig_quota_updated.connect(self._apply_quota_text)

        init_session_workspace()

        self._loop = asyncio.new_event_loop()
        self._bg_thread = threading.Thread(target=self._run_loop, daemon=True)
        self._bg_thread.start()

        self._worker = AIWorker()
        self._worker.set_loop(self._loop)
        self._worker.partial_transcript.connect(self._on_partial_transcript)
        self._worker.transcript_to_input.connect(self._on_transcript_to_input)
        self._worker.transcript_ready.connect(self._on_transcript)
        self._worker.token_received.connect(self._on_token)
        self._worker.response_complete.connect(self._on_response_complete)
        self._worker.error_occurred.connect(self._on_error)
        self._worker.status_changed.connect(self._on_status_changed)
        self._worker.audio_level.connect(self._on_audio_level)

        self._build_ui()
        self.refresh_ui()
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            QTimer.singleShot(650, self._prewarm_settings)

    def _prewarm_settings(self) -> None:
        try:
            self._ensure_settings_view()
        except Exception:
            pass

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("central_root")
        self.setCentralWidget(central)

        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._root_stack = AnimatedStack()
        outer.addWidget(self._root_stack)

        # View 0: Main Chat View
        self._chat_view = self._build_chat_view()
        self._root_stack.addWidget(self._chat_view)

        # View 1 & 2 placeholders (lazy-built on demand for fast startup!)
        self._settings_slot = QWidget()
        self._settings_slot_l = QVBoxLayout(self._settings_slot)
        self._settings_slot_l.setContentsMargins(0, 0, 0, 0)
        self._root_stack.addWidget(self._settings_slot)

        self._onboarding_slot = QWidget()
        self._onboarding_slot_l = QVBoxLayout(self._onboarding_slot)
        self._onboarding_slot_l.setContentsMargins(0, 0, 0, 0)
        self._root_stack.addWidget(self._onboarding_slot)

        if not config.get("general", "first_run_completed", default=False):
            self._ensure_onboarding_view()
            self._root_stack.setCurrentIndex(2)
        else:
            self._root_stack.setCurrentIndex(0)

    def _ensure_settings_view(self):
        if self._settings_view is None:
            from app.ui.settings import SettingsView

            self._settings_view = SettingsView()
            self._settings_view.close_requested.connect(self.show_chat)
            self._settings_view.settings_changed.connect(self._on_settings_changed)
            self._settings_view.onboarding_requested.connect(self.show_onboarding)
            self._settings_slot_l.addWidget(self._settings_view)
        return self._settings_view

    def _ensure_onboarding_view(self):
        if self._onboarding_view is None:
            from app.ui.onboarding import OnboardingView

            self._onboarding_view = OnboardingView()
            self._onboarding_view.completed.connect(self._on_onboarding_done)
            self._onboarding_view.language_changed.connect(self.refresh_ui)
            self._onboarding_slot_l.addWidget(self._onboarding_view)
        return self._onboarding_view

    def _build_chat_view(self) -> QWidget:
        outer_wrap = QWidget()
        outer_wrap.setStyleSheet("background: transparent;")
        outer_hbox = QHBoxLayout(outer_wrap)
        outer_hbox.setContentsMargins(0, 0, 0, 0)
        outer_hbox.setSpacing(0)

        w = QWidget()
        w.setStyleSheet("background: transparent;")
        root = QVBoxLayout(w)
        root.setContentsMargins(24, 14, 24, 14)
        root.setSpacing(8)

        # Top-Left: Aizgere logo + title | Top-Right: Quota badge + History picker
        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)
        logo_lbl = QLabel()
        lp = ASSETS_DIR / "icon.png"
        if lp.exists():
            logo_lbl.setPixmap(
                QPixmap(str(lp)).scaled(24, 24, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
        top_bar.addWidget(logo_lbl)
        self._brand_lbl = QLabel(t("app.name"))
        self._brand_lbl.setObjectName("section_title")
        top_bar.addWidget(self._brand_lbl)
        top_bar.addStretch()

        self._btn_history = _HoverIconBtn("book", 16)
        self._btn_history.clicked.connect(self._open_history_menu)
        top_bar.addWidget(self._btn_history)
        root.addLayout(top_bar)

        self._hero_top_spacer = QWidget()
        self._hero_top_spacer.setStyleSheet("background: transparent;")
        root.addWidget(self._hero_top_spacer, 1)

        # Scrollable Markdown Chat Area
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.hide()
        self._chat_container = QWidget()
        self._chat_container.setStyleSheet("background: transparent;")
        self._chat_layout = QVBoxLayout(self._chat_container)
        self._chat_layout.setContentsMargins(0, 2, 0, 2)
        self._chat_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._chat_layout.setSpacing(6)
        self._scroll.setWidget(self._chat_container)
        root.addWidget(self._scroll, 1)

        # Reply Context Banner
        self._reply_banner = QFrame()
        self._reply_banner.setObjectName("card")
        rbl = QHBoxLayout(self._reply_banner)
        rbl.setContentsMargins(10, 4, 8, 4)
        self._reply_lbl = QLabel()
        self._reply_lbl.setObjectName("muted")
        rbl.addWidget(self._reply_lbl, 1)
        btn_cancel_reply = QPushButton()
        btn_cancel_reply.setObjectName("ghost_icon")
        btn_cancel_reply.setIcon(svg_icon("close", get_palette()["text"], 14))
        btn_cancel_reply.clicked.connect(self._clear_reply_context)
        rbl.addWidget(btn_cancel_reply)
        self._reply_banner.hide()
        root.addWidget(self._reply_banner)

        # Slim Centered Progress bar when thinking
        prog_row = QHBoxLayout()
        prog_row.addStretch()
        self._progress = QProgressBar()
        self._progress.setRange(0, 0)
        self._progress.setTextVisible(False)
        self._progress.setFixedWidth(220)
        self._progress.setFixedHeight(2)
        self._progress.hide()
        prog_row.addWidget(self._progress)
        prog_row.addStretch()
        root.addLayout(prog_row)

        # Full-Width Responsive MorphBar
        self._morph_bar = MorphBar()
        self._morph_bar.setMinimumWidth(260)
        self._morph_bar.send_message.connect(self._on_send_message)
        self._morph_bar.start_voice.connect(self.trigger_voice)
        self._morph_bar.stop_voice.connect(self.stop_speaking)
        root.addWidget(self._morph_bar)

        self._hero_bottom_spacer = QWidget()
        self._hero_bottom_spacer.setStyleSheet("background: transparent;")
        root.addWidget(self._hero_bottom_spacer, 1)

        # Bottom Controls:
        # Left: single wider unified selector with brand icons inside + right-hover folder bar
        # Right: borderless icon-only New Chat, Mute, Settings
        bottom_bar = QHBoxLayout()
        bottom_bar.setSpacing(10)

        left_col = QVBoxLayout()
        left_col.setContentsMargins(0, 0, 0, 0)
        left_col.setSpacing(3)

        model_row = QHBoxLayout()
        model_row.setContentsMargins(0, 0, 0, 0)
        model_row.setSpacing(8)

        self._cmb_quick_model = QComboBox()
        self._cmb_quick_model.setObjectName("quick_model_cmb")
        self._cmb_quick_model.setMinimumWidth(160)
        self._cmb_quick_model.setMaximumWidth(320)
        self._cmb_quick_model.setFixedHeight(28)
        self._cmb_quick_model.currentIndexChanged.connect(self._on_quick_model_changed)
        model_row.addWidget(self._cmb_quick_model)

        self._quota_ring = QuotaRingWidget()
        model_row.addWidget(self._quota_ring)

        self._credit_lbl = QLabel()
        self._credit_lbl.setObjectName("muted")
        self._credit_lbl.setStyleSheet("font-size: 11px;")
        model_row.addWidget(self._credit_lbl)
        model_row.addStretch()
        left_col.addLayout(model_row)

        self._folder_row = _HoverFolderBar(
            on_open=self._open_working_folder,
            on_pick=self._pick_working_folder,
        )
        left_col.addWidget(self._folder_row, alignment=Qt.AlignmentFlag.AlignLeft)

        bottom_bar.addLayout(left_col)
        bottom_bar.addStretch()

        self._btn_new_chat = _HoverIconBtn("plus-chat", 17)
        self._btn_new_chat.clicked.connect(self.new_chat)
        bottom_bar.addWidget(self._btn_new_chat, alignment=Qt.AlignmentFlag.AlignBottom)

        self._btn_mute = _HoverIconBtn("volume", 17)
        self._btn_mute.setCheckable(True)
        self._btn_mute.clicked.connect(self.toggle_mute)
        bottom_bar.addWidget(self._btn_mute, alignment=Qt.AlignmentFlag.AlignBottom)

        self._btn_settings = _HoverIconBtn("settings", 17)
        self._btn_settings.clicked.connect(self.show_settings)
        bottom_bar.addWidget(self._btn_settings, alignment=Qt.AlignmentFlag.AlignBottom)

        root.addLayout(bottom_bar)
        outer_hbox.addWidget(w, 1)

        # Slide-out Right History Drawer (never cropped, hover actions Open/Copy/Delete)
        self._history_drawer = QFrame()
        self._history_drawer.setObjectName("subpanel")
        self._history_drawer.setMaximumWidth(0)
        self._history_drawer.setMinimumWidth(0)
        self._history_drawer_open = False
        hd_l = QVBoxLayout(self._history_drawer)
        hd_l.setContentsMargins(12, 14, 12, 14)
        hd_l.setSpacing(8)

        hd_top = QHBoxLayout()
        self._hd_title = QLabel(t("main.history_tooltip"))
        self._hd_title.setStyleSheet("font-weight: 700; font-size: 13px; background: transparent;")
        hd_top.addWidget(self._hd_title, 1)
        btn_hd_close = _HoverIconBtn("close", 14)
        btn_hd_close.clicked.connect(self._toggle_history_drawer)
        hd_top.addWidget(btn_hd_close)
        hd_l.addLayout(hd_top)

        self._hd_scroll = QScrollArea()
        self._hd_scroll.setWidgetResizable(True)
        self._hd_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._hd_list_wrap = QWidget()
        self._hd_list_wrap.setStyleSheet("background: transparent;")
        self._hd_list_l = QVBoxLayout(self._hd_list_wrap)
        self._hd_list_l.setContentsMargins(0, 0, 2, 0)
        self._hd_list_l.setSpacing(6)
        self._hd_list_l.addStretch()
        self._hd_scroll.setWidget(self._hd_list_wrap)
        hd_l.addWidget(self._hd_scroll, 1)

        outer_hbox.addWidget(self._history_drawer)
        return outer_wrap

    def _open_working_folder(self) -> None:
        cur = Path(config.get("workspace", "current_dir", default=str(DEFAULT_WORKSPACE_BASE)))
        cur.mkdir(parents=True, exist_ok=True)
        try:
            if sys.platform == "win32":
                os.startfile(str(cur))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(cur)])
        except Exception as e:
            self._show_error_dialog(f"Impossible d'ouvrir le dossier : {e}")

    def _pick_working_folder(self) -> None:
        cur = config.get("workspace", "current_dir", default=str(DEFAULT_WORKSPACE_BASE))
        chosen = QFileDialog.getExistingDirectory(self, "Dossier de travail actif", cur)
        if chosen:
            config.set("workspace", "current_dir", value=chosen)
            conversation_logger.log_event("WORKSPACE", "Changed active folder", chosen)
            self.refresh_ui()

    def _populate_quick_selectors(self) -> None:
        bname = config.get("backend", "active", default="antigravity")
        cur_m = str(config.get("backend", f"{bname}_model", default=""))
        fallback_choices = []
        try:
            backend = get_backend(bname)
            for m in backend.info.default_models:
                fallback_choices.append({"label": f"{bname.capitalize()} • {m}", "backend": bname, "account_id": "", "model": m, "effort": "", "usage": "Actif"})
        except Exception:
            pass
        if self._cmb_quick_model.count() == 0 and fallback_choices:
            self._apply_quick_choices(fallback_choices, cur_m=cur_m, bname=bname)

        def _bg() -> None:
            try:
                choices = list_all_account_model_choices()
                if choices:
                    self._sig_quick_choices.emit(choices)
            except Exception:
                pass

        threading.Thread(target=_bg, daemon=True).start()

    def _apply_quick_choices(self, choices: list, cur_m: str = "", bname: str = "") -> None:
        p = get_palette()
        bname = bname or config.get("backend", "active", default="antigravity")
        cur_acc = config.get("backend", "active_account", default="")
        cur_m = cur_m or str(config.get("backend", f"{bname}_model", default=""))

        self._cmb_quick_model.blockSignals(True)
        self._cmb_quick_model.clear()
        sel_idx = 0
        for i, entry in enumerate(choices):
            eb = entry["backend"]
            ic = svg_icon(eb, p["text"], 15, grayscale=True)
            self._cmb_quick_model.addItem(ic, entry["label"], entry)
            if (
                eb == bname
                and entry["model"] == cur_m
                and (not cur_acc or not entry["account_id"] or entry["account_id"] == cur_acc)
            ):
                sel_idx = i
        if self._cmb_quick_model.count() > 0:
            self._cmb_quick_model.setCurrentIndex(sel_idx)
        self._cmb_quick_model.blockSignals(False)

    def _on_quick_model_changed(self) -> None:
        data = self._cmb_quick_model.currentData()
        if isinstance(data, dict):
            bname = str(data.get("backend") or config.get("backend", "active", default="antigravity"))
            val = str(data.get("model") or "")
            eff_val = str(data.get("effort") or "")
            acc_id = str(data.get("account_id") or "")
        else:
            bname = config.get("backend", "active", default="antigravity")
            val = str(data or "")
            eff_val = ""
            acc_id = ""
        if not val:
            return

        config.set("backend", "active", value=bname)
        if acc_id:
            config.set("backend", "active_account", value=acc_id)
        config.set("backend", f"{bname}_model", value=val)
        if eff_val:
            config.set("backend", f"{bname}_effort", value=eff_val)
        conversation_logger.log_event("BACKEND", f"Quick model -> {bname}:{val} (effort={eff_val or 'fixed'})")

        _, pct_txt = get_account_display_and_credits(bname)
        self._apply_quota_text(pct_txt)
        self._refresh_quota_async(force=True)

        def _bg_verify() -> None:
            ok, _eff, msg = verify_model_selection(bname, val)
            if not ok:
                dispatch_to_main(lambda: self._show_error_dialog(msg))

        threading.Thread(target=_bg_verify, daemon=True).start()

    def show_toast(self, title: str, message: str) -> None:
        if self._toast is not None:
            self._toast.close()
        self._toast = ToastNotification(title, message)
        self._toast.show()

    def _show_error_dialog(self, message: str) -> None:
        conversation_logger.log_event("ERROR", "Error dialog shown", message, level="ERROR")
        if "invalid model" in message.lower() or "not recognized as a known model" in message.lower():
            self._populate_quick_selectors()
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            self.show_toast("Une erreur est survenue", message)
            return
        from PyQt6.QtWidgets import QDialog
        p = get_palette()
        dlg = QDialog(self)
        dlg.setWindowTitle("Une erreur est survenue")
        dlg.setWindowFlags(dlg.windowFlags() | Qt.WindowType.FramelessWindowHint)
        dlg.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        dlg.setMinimumWidth(420)
        dlg.setMaximumWidth(560)

        outer = QVBoxLayout(dlg)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame()
        card.setStyleSheet(
            f"QFrame {{ background-color: {p['surface']}; border: 1px solid {p['border']}; border-radius: 12px; }}"
        )
        cl = QVBoxLayout(card)
        cl.setContentsMargins(20, 18, 20, 16)
        cl.setSpacing(12)

        hdr = QHBoxLayout()
        hdr.setSpacing(10)
        ic = QLabel()
        ic.setPixmap(svg_icon("shield", p["danger"], 20).pixmap(20, 20))
        ic.setStyleSheet("background: transparent; border: none;")
        hdr.addWidget(ic)
        title_lbl = QLabel("<b>Une erreur est survenue</b>")
        title_lbl.setStyleSheet(f"color: {p['text']}; font-size: 14px; background: transparent; border: none;")
        hdr.addWidget(title_lbl, 1)
        cl.addLayout(hdr)

        body = QLabel(message)
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.setStyleSheet(f"color: {p['text_muted']}; font-size: 12px; line-height: 1.45; background: transparent; border: none;")
        cl.addWidget(body)

        brow = QHBoxLayout()
        brow.addStretch()
        btn_ok = QPushButton("OK")
        btn_ok.setObjectName("primary")
        btn_ok.setMinimumWidth(88)
        btn_ok.clicked.connect(dlg.accept)
        brow.addWidget(btn_ok)
        cl.addLayout(brow)
        outer.addWidget(card)
        dlg.exec()

    def refresh_ui(self) -> None:
        p = get_palette()
        self.setWindowTitle(t("app.name"))
        self._brand_lbl.setText(t("app.name"))

        backend_name = config.get("backend", "active", default="antigravity")
        _, pct_txt = get_account_display_and_credits(backend_name)
        self._apply_quota_text(pct_txt)
        self._refresh_quota_async()

        self._populate_quick_selectors()

        cwd = Path(config.get("workspace", "current_dir", default=str(DEFAULT_WORKSPACE_BASE)))
        self._folder_row.set_path(str(cwd))

        hk_new = str(config.get("hotkey", "new_chat", default="²+f3")).upper()
        hk_mute = str(config.get("hotkey", "mute_ai", default="²+f6")).upper()
        hk_set = str(config.get("hotkey", "open_settings", default="ctrl+alt+p")).upper()

        self._btn_history.set_icon_spec("book")
        self._btn_history.setToolTip(t("main.history_tooltip"))

        self._btn_new_chat.set_icon_spec("plus-chat")
        self._btn_new_chat.setToolTip(f"{t('main.new_chat')} ({hk_new})")

        from app.core.tts import tts_player

        is_muted = tts_player.is_muted
        self._btn_mute.setChecked(is_muted)
        self._btn_mute.set_icon_spec("volume-x" if is_muted else "volume", p["danger"] if is_muted else None)
        self._btn_mute.setToolTip(f"{t('main.unmute_ai') if is_muted else t('main.mute_ai')} ({hk_mute})")

        self._btn_settings.set_icon_spec("settings")
        self._btn_settings.setToolTip(f"{t('main.settings')} ({hk_set})")

        self._morph_bar.refresh_ui()
        if self._settings_view is not None:
            self._settings_view.refresh_labels()
        if self._onboarding_view is not None:
            self._onboarding_view.refresh_labels()

        for b in self._bubbles:
            b.apply_palette()

        apply_windows_acrylic(self)
        self.update()

    def paintEvent(self, event) -> None:
        """Clear DWM alpha channel cleanly for Windows Acrylic, or paint solid base when opaque/clear-opacity."""
        from app.ui.theme import resolve_theme_name
        is_offscreen = os.environ.get("QT_QPA_PLATFORM") == "offscreen"
        acrylic_on = (
            sys.platform == "win32"
            and not is_offscreen
            and bool(config.get("general", "acrylic", default=True))
            and resolve_theme_name() != "oled"
        )
        opacity_pct = max(0, min(100, int(config.get("general", "acrylic_opacity", default=80))))
        blur_pct = max(0, min(100, int(config.get("general", "acrylic_blur", default=65))))
        p = get_palette()
        h = p["bg_solid"].lstrip("#")
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        if acrylic_on and opacity_pct < 100 and blur_pct >= 15:
            alpha = min(254, max(1, int(opacity_pct * 1.95)))
        else:
            alpha = 255
        painter = QPainter(self)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), QColor(r, g, b, alpha))
        painter.end()

    def _set_conversation_active(self, active: bool) -> None:
        self._has_messages = active
        self._hero_top_spacer.setVisible(not active)
        self._hero_bottom_spacer.setVisible(not active)
        self._scroll.setVisible(active)

    def _add_bubble(self, sender: str, text: str, is_user: bool, image_paths: Optional[list[str]] = None) -> ChatBubble:
        if not self._has_messages:
            self._set_conversation_active(True)
        bname = config.get("backend", "active", default="antigravity")
        bubble = ChatBubble(sender, text, is_user, image_paths=image_paths, backend_name=bname)
        bubble.reply_requested.connect(self._on_reply_requested)
        bubble.replay_requested.connect(self._on_replay_bubble)
        self._bubbles.append(bubble)
        self._chat_layout.addWidget(bubble)
        QTimer.singleShot(
            20,
            lambda: self._scroll.verticalScrollBar().setValue(self._scroll.verticalScrollBar().maximum()),
        )
        return bubble

    def _on_replay_bubble(self, raw_text: str) -> None:
        from app.core.tts import tts_player
        if self._loop and raw_text.strip():
            asyncio.run_coroutine_threadsafe(tts_player.speak(raw_text, bypass_mute=True), self._loop)

    def _on_reply_requested(self, quoted: str) -> None:
        snippet = quoted.replace("\n", " ").strip()[:120]
        self._reply_context = quoted
        self._reply_lbl.setText(f"Réponse à : « {snippet}... »")
        self._reply_banner.show()
        self._morph_bar.focus_input()
        conversation_logger.log_event("UI", "Reply selected", f"chars={len(quoted)}")

    def _clear_reply_context(self) -> None:
        self._reply_context = ""
        self._reply_banner.hide()

    # ------------------------------------------------------------------
    # View Switching
    # ------------------------------------------------------------------

    def show_chat(self) -> None:
        self._root_stack.setCurrentIndexAnimated(0)

    def show_settings(self) -> None:
        sv = self._ensure_settings_view()
        sv.load_values()
        conversation_logger.log_event("NAV", "Opened Settings view")
        self._root_stack.setCurrentIndexAnimated(1)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        show_q = bool(config.get("ui", "show_quota", default=True)) and self.width() >= 640
        if hasattr(self, "_quota_ring"):
            self._quota_ring.setVisible(show_q)
        if hasattr(self, "_credit_lbl"):
            self._credit_lbl.setVisible(show_q and bool(self._credit_lbl.text()))

    def _animate_shake(self, widget: QWidget) -> None:
        if not config.get("general", "animations", default=True):
            return
        if self._shake_anim is not None:
            self._shake_anim.stop()
        orig = widget.pos()
        grp = QSequentialAnimationGroup(self)
        for dx in (-5, 5, -4, 4, -2, 0):
            step = QPropertyAnimation(widget, b"pos")
            step.setDuration(32)
            step.setEndValue(orig + QPoint(dx, 0))
            grp.addAnimation(step)
        self._shake_anim = grp
        grp.start()

    def _animate_pulse(self, widget: QWidget) -> None:
        if not config.get("general", "animations", default=True):
            return
        eff = widget.graphicsEffect()
        if not isinstance(eff, QGraphicsOpacityEffect):
            eff = QGraphicsOpacityEffect(widget)
            widget.setGraphicsEffect(eff)
        anim = QPropertyAnimation(eff, b"opacity", self)
        anim.setDuration(220)
        anim.setStartValue(0.35)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._pulse_anim = anim
        anim.start()

    def _apply_quota_text(self, pct_txt: str) -> None:
        show_q = bool(config.get("ui", "show_quota", default=True)) and self.width() >= 640
        self._quota_ring.setVisible(show_q)
        self._credit_lbl.setVisible(show_q)
        bname = str(config.get("backend", "active", default="antigravity")).capitalize()
        nums = [int(n) for n in re.findall(r"(\d+)\s*%", pct_txt or "")]
        pct_7d = nums[0] if len(nums) >= 1 else 100
        pct_5h = nums[1] if len(nums) >= 2 else pct_7d
        self._quota_ring.set_quotas(pct_7d, pct_5h, bname)
        if show_q and pct_txt:
            self._credit_lbl.setText(f"{pct_5h}%")
        else:
            self._credit_lbl.setText("")

    def _refresh_quota_async(self, force: bool = False) -> None:
        bname = config.get("backend", "active", default="antigravity")

        def _bg() -> None:
            q = query_quota_percentage_sync(bname, force=force)
            if q:
                self._sig_quota_updated.emit(q)

        threading.Thread(target=_bg, daemon=True).start()

    def _refresh_jump_list_async(self) -> None:
        def _bg() -> None:
            convs = conversation_logger.list_conversations(limit=8)
            cwd = str(config.get("workspace", "current_dir", default=""))
            ico = str(ASSETS_DIR / "icon.ico")
            update_windows_jump_list(convs, active_dir=cwd, ico_path=ico)

        threading.Thread(target=_bg, daemon=True).start()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        try:
            apply_win32_window_icons(int(self.winId()), ASSETS_DIR / "icon.ico")
        except Exception:
            pass

    def open_history_menu(self) -> None:
        if not self.isVisible():
            self.show_with_animation()
        self.show_chat()
        self._open_history_menu()

    def toggle_hud(self) -> None:
        if self._mini_pill.isVisible():
            self._mini_pill.hide()
        else:
            self._mini_pill.set_state("listening" if self._status == "listening" else "speaking")

    def copy_last_response(self) -> None:
        for b in reversed(self._bubbles):
            if not getattr(b, "_is_user", True):
                QApplication.clipboard().setText(b.text())
                self.show_toast(t("app.name"), t("main.copy"))
                return

    def _open_history_menu(self) -> None:
        self._toggle_history_drawer()

    def _toggle_history_drawer(self) -> None:
        self._history_drawer_open = not self._history_drawer_open
        if self._history_drawer_open:
            self._populate_history_drawer()
        target_w = 290 if self._history_drawer_open else 0
        if config.get("general", "animations", default=True) and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            anim = QPropertyAnimation(self._history_drawer, b"maximumWidth", self)
            anim.setDuration(190)
            anim.setStartValue(self._history_drawer.maximumWidth())
            anim.setEndValue(target_w)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._drawer_anim = anim
            anim.start()
        else:
            self._history_drawer.setMaximumWidth(target_w)

    def _copy_conversation_text(self, conv_id: str) -> None:
        data = conversation_logger.load_conversation(conv_id)
        if not data:
            return
        lines = []
        for m in data.get("messages", []):
            role = "Vous" if m.get("role") == "user" else "Aizgere"
            lines.append(f"{role}: {m.get('text', '')}")
        cb = QApplication.clipboard()
        if cb and lines:
            cb.setText("\n\n".join(lines))
            self.show_toast(t("app.name"), t("main.copy"))

    def _populate_history_drawer(self) -> None:
        p = get_palette()
        self._hd_title.setText(t("main.history_tooltip"))
        while self._hd_list_l.count():
            item = self._hd_list_l.takeAt(0)
            if item and item.widget():
                item.widget().deleteLater()

        convs = conversation_logger.list_conversations(limit=40)
        if not convs:
            empty = QLabel(t("main.history_empty"))
            empty.setObjectName("muted")
            empty.setWordWrap(True)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setContentsMargins(8, 24, 8, 24)
            self._hd_list_l.addWidget(empty)
            self._hd_list_l.addStretch()
            return

        for item in convs:
            row_card = QFrame()
            row_card.setObjectName("card")
            rc_l = QHBoxLayout(row_card)
            rc_l.setContentsMargins(8, 6, 6, 6)
            rc_l.setSpacing(4)

            btn_open = QPushButton(item["title"])
            btn_open.setToolTip(item["title"])
            btn_open.setStyleSheet(
                f"QPushButton {{ text-align: left; background: transparent; border: none; color: {p['text']}; font-weight: 500; padding: 2px; }}"
                f"QPushButton:hover {{ color: {p['accent']}; }}"
            )
            btn_open.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_open.clicked.connect(lambda _=False, cid=item["id"]: (self.load_conversation(cid), self._toggle_history_drawer()))
            rc_l.addWidget(btn_open, 1)

            actions_wrap = QWidget()
            actions_wrap.setStyleSheet("background: transparent;")
            aw_l = QHBoxLayout(actions_wrap)
            aw_l.setContentsMargins(0, 0, 0, 0)
            aw_l.setSpacing(2)

            b_open = QPushButton()
            b_open.setObjectName("ghost_icon")
            b_open.setFixedSize(22, 22)
            b_open.setToolTip("Ouvrir")
            b_open.setIcon(svg_icon("folder-open", p["text_muted"], 12))
            b_open.clicked.connect(lambda _=False, cid=item["id"]: (self.load_conversation(cid), self._toggle_history_drawer()))
            aw_l.addWidget(b_open)

            b_copy = QPushButton()
            b_copy.setObjectName("ghost_icon")
            b_copy.setFixedSize(22, 22)
            b_copy.setToolTip(t("main.copy"))
            b_copy.setIcon(svg_icon("copy", p["text_muted"], 12))
            b_copy.clicked.connect(lambda _=False, cid=item["id"]: self._copy_conversation_text(cid))
            aw_l.addWidget(b_copy)

            b_del = QPushButton()
            b_del.setObjectName("ghost_icon")
            b_del.setFixedSize(22, 22)
            b_del.setToolTip("Supprimer")
            b_del.setIcon(svg_icon("trash", p["text_muted"], 12))
            b_del.clicked.connect(
                lambda _=False, cid=item["id"], w=row_card: (conversation_logger.delete_conversation(cid), w.hide())
            )
            aw_l.addWidget(b_del)
            rc_l.addWidget(actions_wrap)
            self._hd_list_l.addWidget(row_card)
        self._hd_list_l.addStretch()

    def load_conversation(self, conv_id: str) -> None:
        data = conversation_logger.load_conversation(conv_id)
        if not data:
            return
        self._worker.cancel()
        self._clear_reply_context()
        self._bubbles.clear()
        while self._chat_layout.count():
            item = self._chat_layout.takeAt(0)
            if item and item.widget():
                item.widget().deleteLater()
        self._current_bubble = None
        self._conv_id = conv_id
        ws_dir = str(data.get("workspace_dir", "")).strip()
        if ws_dir:
            try:
                Path(ws_dir).mkdir(parents=True, exist_ok=True)
                config.set("workspace", "current_dir", value=ws_dir)
                self._folder_row.set_path(ws_dir)
            except Exception:
                pass
        msgs = data.get("messages", [])
        for msg in msgs:
            is_u = msg.get("role") == "user"
            sender = t("main.user_label") if is_u else t("main.ai_label")
            self._add_bubble(sender, msg.get("text", ""), is_user=is_u)
        self._set_conversation_active(bool(msgs))
        self._worker.reset_session_prompt(sent=bool(msgs))
        self.show_chat()
        conversation_logger.log_event("UI", "Loaded conversation", conv_id)

    def show_onboarding(self) -> None:
        self._ensure_onboarding_view()
        conversation_logger.log_event("NAV", "Opened Onboarding view")
        self._root_stack.setCurrentIndexAnimated(2)

    def _on_onboarding_done(self) -> None:
        self.refresh_ui()
        self.show_chat()

    def _on_settings_changed(self) -> None:
        self.refresh_ui()
        self.shortcuts_updated.emit()

    # ------------------------------------------------------------------
    # Window & Actions
    # ------------------------------------------------------------------

    def show_with_animation(self) -> None:
        self.setWindowState((self.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive)
        self.show()
        apply_windows_acrylic(self)
        self.update()
        self.raise_()
        self.activateWindow()
        if config.get("general", "animations", default=True):
            self.setWindowOpacity(0.0)
            self._startup_anim = QPropertyAnimation(self, b"windowOpacity")
            self._startup_anim.setDuration(220)
            self._startup_anim.setStartValue(0.0)
            self._startup_anim.setEndValue(1.0)
            self._startup_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._startup_anim.start()
        else:
            self.setWindowOpacity(1.0)

    def show_popup(self) -> None:
        self.show_with_animation()

    def toggle_visibility(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show_with_animation()

    def new_chat(self) -> None:
        self._animate_pulse(self._btn_new_chat)
        self._worker.cancel()
        self._worker.reset_session_prompt(sent=False)
        self._conv_id = datetime.now().strftime("conv_%Y%m%d_%H%M%S_%f")
        new_dir = init_session_workspace()
        self._folder_row.set_path(new_dir)
        self._clear_reply_context()
        self._bubbles.clear()
        while self._chat_layout.count():
            item = self._chat_layout.takeAt(0)
            if item and item.widget():
                item.widget().deleteLater()
        self._current_bubble = None
        self._set_conversation_active(False)
        self.show_chat()
        conversation_logger.log_event("UI", "New chat started", new_dir)

    def trigger_voice(self) -> None:
        self._headless_mode = False
        if self._status == "listening":
            self._worker.stop_recording()
        else:
            if not self.isVisible():
                self.show_with_animation()
            self.show_chat()
            self._morph_bar.set_live_preview("")
            self._worker.start_recording(headless=False)

    def trigger_mini_voice(self) -> None:
        """Headless discrete MiniVoicePill mode: never opens the main window."""
        if self._status == "listening":
            self._worker.stop_recording()
        else:
            self._headless_mode = True
            self._worker.start_recording(headless=True)

    def focus_text_input(self) -> None:
        if not self.isVisible():
            self.show_with_animation()
        self.show_chat()
        self._morph_bar.focus_input()

    def stop_speaking(self) -> None:
        if self._status == "listening":
            self._worker.stop_recording()
            conversation_logger.log_event("UI", "Stopped mic manually (text preserved)")
        else:
            self._worker.cancel()
            conversation_logger.log_event("UI", "Stopped AI speaking")

    def toggle_mute(self) -> None:
        from app.core.tts import tts_player

        self._animate_shake(self._btn_mute)
        new_state = not tts_player.is_muted
        tts_player.set_muted(new_state)
        self._on_status_changed("muted" if new_state else "idle")
        self.refresh_ui()

    def _on_send_text(self, text: str) -> None:
        self._on_send_message(text, [])

    def _on_send_message(self, text: str, image_paths: list[str]) -> None:
        display_text = text
        submit_text = text
        if self._reply_context:
            snippet = self._reply_context.replace("\n", " ").strip()[:160]
            display_text = f"> {t('main.reply_prefix')}: {snippet}\n\n{text}"
            submit_text = f"{t('main.reply_prefix')} (« {self._reply_context} ») :\n{text}"
            self._clear_reply_context()

        self._add_bubble(t("main.user_label"), display_text, is_user=True, image_paths=image_paths)
        conversation_logger.log("USER", display_text)
        bname = config.get("backend", "active", default="antigravity")
        ws_cur = str(config.get("workspace", "current_dir", default=""))
        conversation_logger.save_conversation_message(self._conv_id, "user", display_text, backend=bname, workspace_dir=ws_cur)
        self._current_bubble = self._add_bubble(t("main.ai_label"), "...", is_user=False)
        self._worker.submit_text(submit_text, image_paths=image_paths)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        for url in event.mimeData().urls():
            p = url.toLocalFile()
            if Path(p).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"):
                self._morph_bar.add_image(p)

    # ------------------------------------------------------------------
    # Worker Signals
    # ------------------------------------------------------------------

    def _on_partial_transcript(self, text: str) -> None:
        self._morph_bar.set_live_preview(text)
        if self._headless_mode and not self.isVisible():
            self._mini_pill.set_transcript(text)

    def _on_transcript_to_input(self, text: str) -> None:
        self._morph_bar.set_live_preview("")
        self._morph_bar.set_text(text)

    def _on_transcript(self, text: str) -> None:
        self._morph_bar.set_live_preview("")
        if self._headless_mode and not self.isVisible():
            self._mini_pill.set_transcript(text)
        self._add_bubble(t("main.user_label"), text, is_user=True)
        conversation_logger.log("USER", text)
        bname = config.get("backend", "active", default="antigravity")
        ws_cur = str(config.get("workspace", "current_dir", default=""))
        conversation_logger.save_conversation_message(self._conv_id, "user", text, backend=bname, workspace_dir=ws_cur)
        self._current_bubble = self._add_bubble(t("main.ai_label"), "...", is_user=False)

    def _on_token(self, chunk: str) -> None:
        if self._current_bubble is None:
            self._current_bubble = self._add_bubble(t("main.ai_label"), "", is_user=False)
        cur = self._current_bubble.text()
        if cur == "...":
            cur = ""
        updated = cur + chunk
        self._current_bubble.set_text(updated)
        if self._headless_mode and not self.isVisible():
            self._mini_pill.set_ai_text(updated)

    def _on_response_complete(self, full_text: str) -> None:
        if self._current_bubble is not None and full_text:
            self._current_bubble.set_text(full_text)
        if full_text:
            conversation_logger.log("ASSISTANT", full_text)
            bname = config.get("backend", "active", default="antigravity")
            _, pct_txt = get_account_display_and_credits(bname)
            ws_cur = str(config.get("workspace", "current_dir", default=""))
            conversation_logger.save_conversation_message(self._conv_id, "assistant", full_text, backend=bname, quota=pct_txt, workspace_dir=ws_cur)
            self._apply_quota_text(pct_txt)
            self._refresh_quota_async(force=True)
            self._refresh_jump_list_async()
            self.history_changed.emit()
            if self._headless_mode and not self.isVisible():
                self._mini_pill.set_ai_text(full_text)

    def _on_error(self, msg: str) -> None:
        if self._headless_mode:
            self.show_toast("Une erreur est survenue", msg)
        else:
            self._add_bubble(t("status.error"), f"**Une erreur est survenue**\n\n{msg}", is_user=False)
            self._show_error_dialog(msg)
        self._current_bubble = None

    def _on_status_changed(self, status: str) -> None:
        self._status = status
        self._morph_bar.set_listening(status == "listening")
        self._progress.setVisible(status == "processing")
        if self._current_bubble is not None:
            self._current_bubble.set_speaking(status == "speaking")
        if self._headless_mode and not self.isVisible():
            self._mini_pill.set_state(status)
        if status in ("idle", "muted", "error"):
            self._current_bubble = None
            if not self.isVisible() and self._headless_mode:
                self._mini_pill.set_state(status)
            self._headless_mode = False
        self.status_changed.emit(status)

    def _on_audio_level(self, level: float) -> None:
        self._morph_bar.push_audio_level(level)
        if self._headless_mode and not self.isVisible():
            self._mini_pill.push_level(level)

    def closeEvent(self, event: QCloseEvent) -> None:
        event.ignore()
        self.hide()
