"""
AiVoice — Single-Account CLI Discovery, Login & Model Catalog

- Exposes Google Antigravity (`agy`) & Anthropic Claude (`claude`) cleanly
- Single-account mode (uses real OS environment so Credential Manager, UWP apps,
  browsers, and `~/.gemini` / `~/.claude` sessions work seamlessly with zero duplication)
- Real auth checks via `agy models` and `claude auth status`
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from app.core.accounts import AccountProfile, account_manager
from app.core.config import CLI_TOOLS_DIR, config
from app.core.logger import conversation_logger

VISIBLE_BACKENDS: tuple[str, ...] = ("antigravity", "claude")

CLI_CANDIDATE_PATHS: dict[str, list[Path]] = {
    "antigravity": [
        Path.home() / "AppData" / "Local" / "agy" / "bin" / "agy.exe",
        CLI_TOOLS_DIR / "antigravity" / "agy.exe",
    ],
    "claude": [
        Path.home() / "AppData" / "Roaming" / "npm" / "claude.cmd",
        Path.home() / ".local" / "bin" / "claude.exe",
        Path.home() / "AppData" / "Roaming" / "npm" / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe",
        CLI_TOOLS_DIR / "claude" / "node_modules" / ".bin" / "claude.cmd",
        Path.home() / ".local" / "bin" / "claude",
    ],
    "codex": [
        Path.home() / "AppData" / "Roaming" / "npm" / "codex.cmd",
    ],
    "ollama": [
        Path.home() / "AppData" / "Local" / "Programs" / "Ollama" / "ollama.exe",
    ],
}

CLI_INSTALL_COMMANDS: dict[str, str] = {
    "antigravity": "winget install --id Google.Antigravity -e --accept-source-agreements --accept-package-agreements",
    "claude": "npm install -g @anthropic-ai/claude-code",
}

_AUTH_STATUS_CACHE: dict[str, tuple[bool, str]] = {}
_CACHED_AGY_MODELS: list[str] = []


def _no_window_flags() -> int:
    if sys.platform == "win32" and hasattr(subprocess, "CREATE_NO_WINDOW"):
        return subprocess.CREATE_NO_WINDOW
    return 0


def find_cli_executable(backend: str) -> Optional[str]:
    """Find installed CLI binary, preferring `.exe` / `.cmd` over `.ps1` or extensionless wrappers on Windows."""
    for candidate in CLI_CANDIDATE_PATHS.get(backend, []):
        if candidate.exists():
            return str(candidate)

    cmd_map = {"antigravity": "agy", "claude": "claude", "codex": "codex", "ollama": "ollama"}
    name = cmd_map.get(backend)
    if not name:
        return None
    if sys.platform == "win32":
        for ext in (".exe", ".cmd", ".bat"):
            found = shutil.which(f"{name}{ext}")
            if found:
                return found
    return shutil.which(name)


def prepare_isolated_cli_copy(backend: str) -> Optional[str]:
    """Single-account mode: return the installed CLI path directly without 246 MB duplication."""
    return find_cli_executable(backend)


def is_cli_installed(backend: str) -> bool:
    return find_cli_executable(backend) is not None


def build_isolated_env(
    backend: str,
    profile: Optional[AccountProfile] = None,
    clear_tokens: bool = False,
) -> dict[str, str]:
    """Return real OS environment so CLI credentials, browsers, and Windows UWP apps execute cleanly."""
    return dict(os.environ)


def create_isolated_profile(backend: str, label: str = "") -> AccountProfile:
    """Return or create the single default profile metadata for compatibility."""
    clean_name = (label or f"{backend.capitalize()}").strip()
    existing = account_manager.list_for_backend(backend)
    if existing:
        return existing[0]
    return AccountProfile(backend=backend, name=clean_name, display_name=clean_name)


def launch_cli_login(backend: str) -> tuple[bool, str]:
    """Open an interactive terminal running the provider's login flow using real OS environment."""
    exe = find_cli_executable(backend)
    if not exe:
        return (False, "CLI introuvable sur ce PC.")

    conversation_logger.log_event("AUTH", f"Opening CLI login terminal for {backend}", f"exe={exe}")
    try:
        if sys.platform == "win32":
            tools_dir = CLI_TOOLS_DIR / backend
            tools_dir.mkdir(parents=True, exist_ok=True)
            bat_path = tools_dir / f"login_{backend}.cmd"
            if backend == "antigravity":
                run_line = f'"{exe}"'
                hint = "Connectez-vous a votre compte Google (/login si besoin), puis revenez dans AiVoice."
            else:
                run_line = f'call "{exe}" auth login' if exe.lower().endswith((".cmd", ".bat")) else f'"{exe}" auth login'
                hint = "Terminez la connexion Claude dans votre navigateur, puis cliquez sur Verifier dans AiVoice."

            script = (
                "@echo off\r\n"
                "chcp 65001 >nul\r\n"
                f"title AiVoice - Connexion {backend.capitalize()}\r\n"
                f"echo {hint}\r\n"
                "echo.\r\n"
                f"{run_line}\r\n"
                "echo.\r\n"
                "pause\r\n"
            )
            bat_path.write_text(script, encoding="utf-8")
            subprocess.Popen(["cmd", "/c", "start", "", str(bat_path)])
        else:
            args = ["auth", "login"] if backend == "claude" else []
            subprocess.Popen([exe, *args], start_new_session=True)
        return (True, "launched")
    except Exception as e:
        conversation_logger.log_exception(f"launch_cli_login({backend})", e)
        return (False, str(e))


def launch_isolated_cli_login(backend: str, profile: Optional[AccountProfile] = None) -> tuple[bool, str]:
    return launch_cli_login(backend)


def verify_cli_connection(backend: str, force_refresh: bool = False) -> tuple[bool, str]:
    """Verify real CLI authentication via `agy models` / `claude auth status`."""
    if not force_refresh and backend in _AUTH_STATUS_CACHE:
        return _AUTH_STATUS_CACHE[backend]

    exe = find_cli_executable(backend)
    if not exe:
        res = (False, "Non installé")
        _AUTH_STATUS_CACHE[backend] = res
        return res

    try:
        if backend == "claude":
            cmd = ["cmd", "/c", exe, "auth", "status"] if (sys.platform == "win32" and exe.lower().endswith((".cmd", ".bat"))) else [exe, "auth", "status"]
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=10,
                creationflags=_no_window_flags(),
            )
            raw = (proc.stdout or "") + "\n" + (proc.stderr or "")
            data = json.loads(proc.stdout.strip()) if proc.stdout and proc.stdout.strip().startswith("{") else {}
            if data.get("loggedIn"):
                exp_str = str(data.get("loginExpiresAt") or "").strip()
                if exp_str:
                    try:
                        exp_dt = datetime.fromisoformat(exp_str.replace("Z", "+00:00"))
                        if exp_dt <= datetime.now(timezone.utc):
                            _AUTH_STATUS_CACHE[backend] = (False, "Session expirée — reconnectez Claude")
                            return _AUTH_STATUS_CACHE[backend]
                    except Exception:
                        pass
                ident = data.get("email") or data.get("subscriptionType") or "Claude connecté"
                _save_single_account(backend, str(ident))
                res = (True, str(ident))
                _AUTH_STATUS_CACHE[backend] = res
                conversation_logger.log_event("AUTH", "Claude verified", ident)
                return res
            _AUTH_STATUS_CACHE[backend] = (False, "Non connecté")
            return _AUTH_STATUS_CACHE[backend]

        if backend == "antigravity":
            models = query_available_models_sync("antigravity", force_refresh=force_refresh)
            if models:
                ident = "Google Antigravity connecté"
                _save_single_account(backend, ident)
                res = (True, ident)
                _AUTH_STATUS_CACHE[backend] = res
                conversation_logger.log_event("AUTH", "Antigravity verified", f"{len(models)} models")
                return res
            res = (False, "Non connecté")
            _AUTH_STATUS_CACHE[backend] = res
            return res
    except Exception as e:
        conversation_logger.log_exception(f"verify_cli_connection({backend})", e)

    return (False, "Non vérifié")


def _save_single_account(backend: str, ident: str) -> None:
    existing = account_manager.list_for_backend(backend)
    if existing:
        existing[0].email = ident
        existing[0].active = True
        account_manager.save()
    else:
        prof = AccountProfile(backend=backend, name=backend.capitalize(), display_name=backend.capitalize(), email=ident)
        account_manager.add(prof)


def validate_and_finalize_profile(backend: str, profile: Optional[AccountProfile] = None) -> tuple[bool, str]:
    """Validate single-account CLI authentication cleanly."""
    return verify_cli_connection(backend, force_refresh=True)


def start_silent_installer(backend: str) -> Optional[subprocess.Popen]:
    install_cmd = CLI_INSTALL_COMMANDS.get(backend)
    if not install_cmd:
        return None
    CLI_TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    conversation_logger.log_event("CLI", f"Starting silent installer for {backend}")
    try:
        if sys.platform == "win32":
            return subprocess.Popen(
                ["cmd", "/c", install_cmd],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                creationflags=_no_window_flags(),
            )
        return subprocess.Popen(
            ["bash", "-lc", install_cmd],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    except Exception as e:
        conversation_logger.log_exception(f"start_silent_installer({backend})", e)
        return None


def ensure_ollama_background() -> None:
    pass


def model_has_baked_effort(model_id: str) -> bool:
    """Return True if the model ID itself already encodes the effort level suffix (-low/-medium/-high/-xhigh)."""
    m = (model_id or "").lower()
    return any(m.endswith(f"-{s}") for s in ("low", "medium", "high", "xhigh", "max"))


def model_supports_effort(backend: str, model_id: str) -> bool:
    m = (model_id or "").lower()
    if backend == "antigravity":
        return "gemini-" in m
    if backend == "claude":
        return "opus" in m or "sonnet" in m
    return False


def query_available_models_sync(backend: str, force_refresh: bool = False) -> list[str]:
    global _CACHED_AGY_MODELS
    if backend == "antigravity":
        if _CACHED_AGY_MODELS and not force_refresh:
            return list(_CACHED_AGY_MODELS)
        exe = find_cli_executable("antigravity")
        if exe:
            try:
                res = subprocess.run(
                    [exe, "models"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="ignore",
                    timeout=10,
                    creationflags=_no_window_flags(),
                )
                models = []
                for line in (res.stdout or "").splitlines():
                    part = line.strip().split("\t")[0].strip()
                    if part and not part.startswith("Fetching") and " " not in part:
                        models.append(part)
                if models:
                    _CACHED_AGY_MODELS = models
                    return list(models)
            except Exception:
                pass
    return []


def verify_model_selection(backend: str, model_id: str) -> tuple[bool, bool, str]:
    supports_eff = model_supports_effort(backend, model_id)
    if backend == "antigravity":
        models = query_available_models_sync(backend)
        if models and model_id not in models:
            return (False, supports_eff, f"Modèle '{model_id}' non disponible dans agy models.")
    return (True, supports_eff, "OK")


def get_account_display_and_credits(backend: str) -> tuple[str, str]:
    if not is_cli_installed(backend):
        return ("Non installé", "À installer")
    accs = account_manager.list_for_backend(backend)
    if accs:
        ident = accs[0].email or f"{backend.capitalize()}"
        return (ident, "Connecté")
    return (f"{backend.capitalize()} CLI", "Prêt")


def _pretty_model_label(backend: str, model_id: str) -> tuple[str, str]:
    low = model_id.lower()
    effort_labels = {"low": "Rapide", "medium": "Moyen", "high": "Puissant", "xhigh": "Max"}
    for suff, fr_lbl in effort_labels.items():
        if low.endswith(f"-{suff}"):
            base = model_id[: -(len(suff) + 1)].replace("-", " ").title()
            return (f"{backend.capitalize()} • {base} ({fr_lbl})", suff)
    base = model_id.replace("-", " ").title()
    return (f"{backend.capitalize()} • {base}", "")


def list_all_account_model_choices() -> list[dict[str, str]]:
    """Build clean single-account model entries for visible backends (`antigravity`, `claude`)."""
    from app.core.cli_runner import get_backend

    entries: list[dict[str, str]] = []
    for bname in VISIBLE_BACKENDS:
        try:
            backend = get_backend(bname)
        except Exception:
            continue
        if not is_cli_installed(bname) and not account_manager.list_for_backend(bname):
            continue

        models = list(backend.info.default_models)
        if bname == "antigravity":
            live = query_available_models_sync("antigravity")
            if live:
                models = live

        for m in models:
            pretty, eff = _pretty_model_label(bname, m)
            entries.append({
                "label": pretty,
                "backend": bname,
                "account_id": "",
                "model": m,
                "effort": eff,
                "usage": "Connecté",
            })
    return entries
