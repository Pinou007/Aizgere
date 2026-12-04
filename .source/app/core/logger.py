"""
AiVoice — Conversation & Comprehensive Event Logger

Logs:
1. Conversation turns to Markdown session files (`*_session.md`)
2. Every app action (startup, button clicks, view switches, settings edits,
   installations, CLI executions, errors, crashes) to `actions.log`
   and an in-memory buffer for instant viewing in the Log tab.
"""

from __future__ import annotations

import json
import threading
import traceback
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from app.core.config import CONVERSATIONS_DIR, config

Speaker = Literal["USER", "ASSISTANT", "SYSTEM", "ACTION"]


class ConversationLogger:
    """Thread-safe conversation and full application event logger."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._session_file: Path | None = None
        self._actions_file: Path | None = None
        self._daily_file: Path | None = None
        self._last_logs_file: Path | None = None
        self._session_start: datetime | None = None
        self._recent_events: deque[str] = deque(maxlen=800)
        self._init_actions_file()

    def _init_actions_file(self) -> None:
        try:
            log_dir = Path(config.get("logging", "log_dir", default="logs/sessions"))
            log_dir.mkdir(parents=True, exist_ok=True)
            self._actions_file = log_dir / "actions.log"
            self._daily_file = log_dir / f"{datetime.now().strftime('%Y-%m-%d')}.log"
            self._last_logs_file = log_dir / "last_logs.log"
        except Exception:
            self._actions_file = None

    def start_session(self, backend: str, account: str = "") -> None:
        self._init_actions_file()
        if self._last_logs_file is not None:
            try:
                self._last_logs_file.write_text("", encoding="utf-8")
            except Exception:
                pass
        # Rich system & boot diagnostics
        import os, platform, sys
        uptime_str = "unknown"
        if sys.platform == "win32":
            try:
                import ctypes
                ms = ctypes.windll.kernel32.GetTickCount64()
                mins = int(ms // 60000)
                uptime_str = f"{mins // 60}h{mins % 60:02d}m"
            except Exception:
                pass
        self.log_event(
            "SYS",
            "Environment snapshot",
            f"os={platform.system()} {platform.release()} | host={platform.node()} | "
            f"python={platform.python_version()} | cpus={os.cpu_count()} | pc_uptime={uptime_str} | "
            f"lang={config.get('general', 'language')} | theme={config.get('general', 'theme')}",
        )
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
            if config.get("logging", "log_actions", default=True):
                for fp in (self._actions_file, self._daily_file, self._last_logs_file):
                    if fp is None:
                        continue
                    try:
                        fp.parent.mkdir(parents=True, exist_ok=True)
                        with fp.open("a", encoding="utf-8") as fh:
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

    # ------------------------------------------------------------------
    # Structured Conversation History (Reload & Delete in UI / Settings)
    # ------------------------------------------------------------------

    @staticmethod
    def _conv_path(conv_id: str) -> Path:
        safe = "".join(c for c in conv_id if c.isalnum() or c in ("-", "_"))[:64] or "session"
        return CONVERSATIONS_DIR / f"{safe}.json"

    def save_conversation_message(
        self,
        conv_id: str,
        role: str,
        text: str,
        backend: str = "",
        quota: str = "",
        workspace_dir: str = "",
    ) -> None:
        if not conv_id or not text.strip():
            return
        try:
            CONVERSATIONS_DIR.mkdir(parents=True, exist_ok=True)
            path = self._conv_path(conv_id)
            now_iso = datetime.now(tz=timezone.utc).isoformat()
            with self._lock:
                if path.exists():
                    try:
                        data = json.loads(path.read_text(encoding="utf-8"))
                    except Exception:
                        data = {}
                else:
                    data = {}
                if not isinstance(data, dict):
                    data = {}
                msgs = list(data.get("messages", []))
                msgs.append({
                    "role": role,
                    "text": text,
                    "ts": now_iso,
                    "backend": backend,
                    "quota": quota,
                })
                title = str(data.get("title", "")).strip()
                if not title and role == "user":
                    clean_t = text.strip().replace("\n", " ")
                    title = (clean_t[:54] + "...") if len(clean_t) > 54 else clean_t
                payload = {
                    "id": conv_id,
                    "title": title or conv_id,
                    "backend": backend or data.get("backend", ""),
                    "workspace_dir": workspace_dir or data.get("workspace_dir", ""),
                    "created_at": data.get("created_at", now_iso),
                    "updated_at": now_iso,
                    "messages": msgs,
                }
                path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def list_conversations(self, limit: int = 80) -> list[dict]:
        if not CONVERSATIONS_DIR.exists():
            return []
        items: list[dict] = []
        for fp in CONVERSATIONS_DIR.glob("*.json"):
            try:
                data = json.loads(fp.read_text(encoding="utf-8", errors="ignore"))
                msgs = data.get("messages", [])
                if not msgs:
                    continue
                items.append({
                    "id": data.get("id", fp.stem),
                    "title": data.get("title", fp.stem),
                    "backend": data.get("backend", ""),
                    "workspace_dir": data.get("workspace_dir", ""),
                    "created_at": data.get("created_at", ""),
                    "updated_at": data.get("updated_at", ""),
                    "count": len(msgs),
                })
            except Exception:
                continue
        items.sort(key=lambda d: d.get("updated_at", ""), reverse=True)
        return items[:limit]

    def load_conversation(self, conv_id: str) -> dict | None:
        path = self._conv_path(conv_id)
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            return None

    def delete_conversation(self, conv_id: str) -> bool:
        path = self._conv_path(conv_id)
        try:
            if path.exists():
                path.unlink()
                return True
        except Exception:
            pass
        return False

    def delete_all_conversations(self) -> int:
        if not CONVERSATIONS_DIR.exists():
            return 0
        count = 0
        for fp in list(CONVERSATIONS_DIR.glob("*.json")):
            try:
                fp.unlink()
                count += 1
            except Exception:
                pass
        return count


conversation_logger = ConversationLogger()
