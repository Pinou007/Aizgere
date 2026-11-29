"""
AiVoice — Conversation & Comprehensive Event Logger

Logs:
1. Conversation turns to Markdown session files (`*_session.md`)
2. Every app action (startup, button clicks, view switches, settings edits,
   installations, CLI executions, errors, crashes) to `actions.log`
   and an in-memory buffer for instant viewing in the Log tab.
"""

from __future__ import annotations

import threading
import traceback
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from app.core.config import config

Speaker = Literal["USER", "ASSISTANT", "SYSTEM", "ACTION"]


class ConversationLogger:
    """Thread-safe conversation and full application event logger."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._session_file: Path | None = None
        self._actions_file: Path | None = None
        self._session_start: datetime | None = None
        self._recent_events: deque[str] = deque(maxlen=500)
        self._init_actions_file()

    def _init_actions_file(self) -> None:
        try:
            log_dir = Path(config.get("logging", "log_dir", default="logs/sessions"))
            log_dir.mkdir(parents=True, exist_ok=True)
            self._actions_file = log_dir / "actions.log"
        except Exception:
            self._actions_file = None

    def start_session(self, backend: str, account: str = "") -> None:
        self._init_actions_file()
        self.log_event("APP", "Session started", f"backend={backend} account={account or 'default'}")
        if not config.get("logging", "enabled", default=True):
            return
        try:
            log_dir = Path(config.get("logging", "log_dir", default="logs/sessions"))
            log_dir.mkdir(parents=True, exist_ok=True)

            now = datetime.now(tz=timezone.utc)
            self._session_start = now
            stamp = now.strftime("%Y-%m-%d_%H-%M-%S")
            self._session_file = log_dir / f"{stamp}_session.md"

            header = (
                f"# AiVoice Session — {now.strftime('%Y-%m-%d %H:%M:%S UTC')}\n"
                f"**Backend**: {backend}\n"
                f"**Account**: {account or 'default'}\n\n"
                f"---\n\n"
            )
            self._session_file.write_text(header, encoding="utf-8")
        except Exception as e:
            self.log_event("ERROR", "Failed to create session log", str(e), level="ERROR")

    def log(self, speaker: Speaker, text: str, metadata: dict | None = None) -> None:
        self.log_event("CHAT", f"{speaker} message", f"len={len(text)}")
        if not config.get("logging", "enabled", default=True) or self._session_file is None:
            return
        now = datetime.now(tz=timezone.utc).strftime("%H:%M:%S")
        lines = [f"### [{speaker}] `{now}`\n", f"{text}\n"]
        if metadata:
            lines.append(f"\n> *{metadata}*\n")
        lines.append("\n")

        try:
            with self._lock:
                with self._session_file.open("a", encoding="utf-8") as fh:
                    fh.writelines(lines)
        except Exception:
            pass

    def log_event(
        self,
        category: str,
        action: str,
        details: str = "",
        level: str = "INFO",
    ) -> None:
        """Record any application event (UI click, CLI run, install, error, crash)."""
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{ts}] [{level}] [{category}] {action}"
        if details:
            line += f" — {details}"
        with self._lock:
            self._recent_events.append(line)
            if self._actions_file is not None and config.get("logging", "log_actions", default=True):
                try:
                    self._actions_file.parent.mkdir(parents=True, exist_ok=True)
                    with self._actions_file.open("a", encoding="utf-8") as fh:
                        fh.write(line + "\n")
                except Exception:
                    pass

    def log_action(self, action: str, details: str = "", success: bool = True) -> None:
        self.log_event("ACTION", action, details, level="OK" if success else "FAIL")

    def log_exception(self, context: str, exc: BaseException) -> None:
        tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        self.log_event("CRASH", context, f"{exc}\n{tb.strip()}", level="ERROR")

    def get_recent_logs_text(self) -> str:
        with self._lock:
            if self._recent_events:
                return "\n".join(self._recent_events)
        if self._actions_file and self._actions_file.exists():
            try:
                return self._actions_file.read_text(encoding="utf-8", errors="replace")[-12000:]
            except Exception:
                pass
        return ""

    def clear_recent_logs(self) -> None:
        with self._lock:
            self._recent_events.clear()

    def end_session(self) -> None:
        self.log_event("APP", "Session ended")
        if self._session_file is None:
            return
        if self._session_start:
            elapsed = (datetime.now(tz=timezone.utc) - self._session_start).seconds
            footer = f"\n---\n*Session duration: {elapsed}s*\n"
            try:
                with self._lock:
                    with self._session_file.open("a", encoding="utf-8") as fh:
                        fh.write(footer)
            except Exception:
                pass
        self._session_file = None


conversation_logger = ConversationLogger()
