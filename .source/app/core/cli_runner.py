"""
AiVoice — Async CLI Process Runner & Extensible Backend Registry

Supports working directory (`cwd`), silent Windows execution (`CREATE_NO_WINDOW`),
and extensible provider registration.
"""

from __future__ import annotations

import asyncio
import subprocess
import sys
from pathlib import Path
from typing import AsyncIterator, Optional, Type

from app.backends.base import BaseBackend
from app.core.logger import conversation_logger

BACKEND_REGISTRY: dict[str, Type[BaseBackend]] = {}


def register_backend(name: str, cls: Type[BaseBackend]) -> None:
    BACKEND_REGISTRY[name.strip().lower()] = cls


def _ensure_builtin_backends() -> None:
    if BACKEND_REGISTRY:
        return
    from app.backends.antigravity import AntigravityBackend
    from app.backends.claude import ClaudeBackend
    from app.backends.codex import CodexBackend
    from app.backends.ollama import OllamaBackend

    register_backend("antigravity", AntigravityBackend)
    register_backend("claude", ClaudeBackend)
    register_backend("codex", CodexBackend)
    register_backend("ollama", OllamaBackend)


def list_backends(visible_only: bool = False) -> list[BaseBackend]:
    _ensure_builtin_backends()
    if visible_only:
        from app.core.cli_auth import VISIBLE_BACKENDS
        return [BACKEND_REGISTRY[k]() for k in VISIBLE_BACKENDS if k in BACKEND_REGISTRY]
    return [cls() for cls in BACKEND_REGISTRY.values()]


def get_backend(name: str) -> BaseBackend:
    _ensure_builtin_backends()
    key = (name or "").strip().lower()
    cls = BACKEND_REGISTRY.get(key)
    if cls is None:
        raise ValueError(f"Unknown backend: {name!r}. Valid: {list(BACKEND_REGISTRY)}")
    return cls()


async def stream_process(
    cmd: list[str],
    env: dict | None = None,
    timeout: float = 120.0,
    cwd: Optional[str] = None,
) -> AsyncIterator[str]:
    """Execute a subprocess with shell=False and stream stdout chunks."""
    if not cmd:
        raise ValueError("cmd must be a non-empty list")

    work_dir: Optional[str] = None
    if cwd:
        try:
            Path(cwd).mkdir(parents=True, exist_ok=True)
            work_dir = cwd
        except Exception:
            work_dir = None

    if sys.platform == "win32" and str(cmd[0]).lower().endswith((".cmd", ".bat")):
        cmd = ["cmd", "/c", *cmd]

    kwargs: dict = {}
    if sys.platform == "win32" and hasattr(subprocess, "CREATE_NO_WINDOW"):
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    if work_dir:
        kwargs["cwd"] = work_dir

    conversation_logger.log_event("CLI", f"Exec {Path(cmd[0]).name}", f"cwd={work_dir or '.'}")

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            env=env,
            **kwargs,
        )
    except FileNotFoundError:
        msg = f"[Error: '{cmd[0]}' not found.]"
        conversation_logger.log_event("CLI", "Command not found", cmd[0], level="ERROR")
        yield msg
        return
    except Exception as e:
        conversation_logger.log_exception("stream_process", e)
        yield f"[Error: {e}]"
        return

    assert proc.stdout is not None

    try:
        while True:
            try:
                chunk = await asyncio.wait_for(proc.stdout.read(256), timeout=timeout)
            except asyncio.TimeoutError:
                conversation_logger.log_event("CLI", "Timeout", cmd[0], level="WARN")
                yield "\n[Timeout]"
                proc.kill()
                break
            if not chunk:
                break
            yield chunk.decode("utf-8", errors="replace")
    finally:
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
        await proc.wait()


async def run_command_capture(
    cmd: list[str],
    env: dict | None = None,
    timeout: float = 30.0,
) -> tuple[int, str, str]:
    if sys.platform == "win32" and str(cmd[0]).lower().endswith((".cmd", ".bat")):
        cmd = ["cmd", "/c", *cmd]

    kwargs: dict = {}
    if sys.platform == "win32" and hasattr(subprocess, "CREATE_NO_WINDOW"):
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
            **kwargs,
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            return (-1, "", "Timeout")
        return (
            proc.returncode or 0,
            stdout.decode("utf-8", errors="replace"),
            stderr.decode("utf-8", errors="replace"),
        )
    except FileNotFoundError:
        return (-1, "", f"Command not found: {cmd[0]}")
