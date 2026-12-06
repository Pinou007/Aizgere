"""
AiVoice — Single-Account CLI Discovery, Local 8 GB LLM (Ollama) & Model Catalog

- Exposes Google Antigravity (`agy`), Anthropic Claude (`claude`), AND Local LLM (`ollama`)
- Auto-installs / starts Ollama locally and pulls curated ~8 GB RAM tool-calling models
- Real auth/readiness verification via `agy models`, `claude auth status`, and Ollama `/api/tags`
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from app.core.accounts import AccountProfile, account_manager
from app.core.config import CLI_TOOLS_DIR, config
from app.core.logger import conversation_logger

VISIBLE_BACKENDS: tuple[str, ...] = ("antigravity", "claude")

OLLAMA_8GB_MODELS: list[tuple[str, str]] = [
    ("qwen2.5:7b", "Qwen 2.5 7B (~6 Go RAM, Outils PC natifs) ★"),
    ("llama3.1:8b", "Llama 3.1 8B (~7.5 Go RAM, Outils PC natifs)"),
    ("qwen3:8b", "Qwen 3 8B (~7.5 Go RAM, Raisonnement & Outils)"),
    ("mistral:7b", "Mistral 7B (~6 Go RAM, Rapide local)"),
]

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
        Path(r"C:\Program Files\Ollama\ollama.exe"),
        CLI_TOOLS_DIR / "ollama" / "ollama.exe",
    ],
}

CLI_INSTALL_COMMANDS: dict[str, str] = {
    "antigravity": "winget install --id Google.Antigravity -e --silent --accept-source-agreements --accept-package-agreements",
    "claude": "npm install -g @anthropic-ai/claude-code --no-audit --no-fund",
    "ollama": (
        "winget install --id Ollama.Ollama -e --silent --accept-source-agreements --accept-package-agreements"
        if sys.platform == "win32"
        else "curl -fsSL https://ollama.com/install.sh | sh"
    ),
}

_AUTH_STATUS_CACHE: dict[str, tuple[bool, str]] = {}
_CACHED_AGY_MODELS: list[str] = []
_CACHED_QUOTA: dict[str, str] = {}


def query_quota_percentage_sync(backend: str, force: bool = False) -> str:
    """Query real account quota percentage (e.g. '73% (5h) • 89% (7j)' via `agy usage`)."""
    if not force and backend in _CACHED_QUOTA:
        return _CACHED_QUOTA[backend]
    if backend == "antigravity":
        exe = find_cli_executable("antigravity")
        if exe:
            try:
                profs = account_manager.list_for_backend("antigravity")
                env = build_isolated_env("antigravity", profs[0] if profs else None)
                res = subprocess.run(
                    [exe, "usage"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="ignore",
                    env=env,
                    timeout=8,
                    creationflags=_no_window_flags(),
                )
                import re as _re
                pcts = []
                for line in (res.stdout or "").splitlines():
                    m = _re.search(r"(\d{1,3})%", line)
                    if m:
                        low = line.lower()
                        tag = "5h" if "five" in low else ("7j" if "week" in low else "")
                        pcts.append(f"{m.group(1)}% ({tag})" if tag else f"{m.group(1)}%")
                if pcts:
                    val = " • ".join(pcts[:2])
                    _CACHED_QUOTA[backend] = val
                    return val
            except Exception:
                pass
    return _CACHED_QUOTA.get(backend, "")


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
    clean_name = (label or f"{backend.capitalize()}").strip()
    existing = account_manager.list_for_backend(backend)
    if existing:
        return existing[0]
    return AccountProfile(backend=backend, name=clean_name, display_name=clean_name)


def ensure_ollama_background() -> bool:
    """Ensure local Ollama daemon is listening on localhost:11434 without blocking UI."""
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=1.5) as resp:
            if resp.status == 200:
                return True
    except Exception:
        pass

    exe = find_cli_executable("ollama")
    if not exe:
        return False
    try:
        env = dict(os.environ)
        env["OLLAMA_FLASH_ATTENTION"] = "1"
        kwargs: dict = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "env": env}
        if sys.platform == "win32":
            kwargs["creationflags"] = _no_window_flags()
        else:
            kwargs["start_new_session"] = True
        subprocess.Popen([exe, "serve"], **kwargs)
        return True
    except Exception as e:
        conversation_logger.log_exception("ensure_ollama_background", e)
        return False


def list_ollama_installed_models_sync() -> list[str]:
    """Return locally downloaded Ollama model tags."""
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=2.0) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                return [str(m.get("name", "")) for m in data.get("models", []) if m.get("name")]
    except Exception:
        pass
    return []


def pull_ollama_model_sync(
    model_name: str,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> tuple[bool, str]:
    """Install Ollama daemon if needed and stream-pull the selected local (~8 GB RAM) LLM."""
    ensure_ollama_background()
    payload = json.dumps({"name": model_name, "stream": True}).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:11434/api/pull",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=1800) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="ignore").strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if ev.get("error"):
                    return (False, str(ev["error"]))
                status = str(ev.get("status", ""))
                total = ev.get("total") or 0
                comp = ev.get("completed") or 0
                if progress_cb:
                    if total > 0:
                        pct = int(min(100, (comp * 100) / total))
                        progress_cb(f"{model_name} : {status} ({pct}%)")
                    elif status:
                        progress_cb(f"{model_name} : {status}")
        _AUTH_STATUS_CACHE["ollama"] = (True, f"Modèle local prêt ({model_name})")
        conversation_logger.log_event("OLLAMA", "Model pulled", model_name)
        return (True, model_name)
    except Exception as e:
        conversation_logger.log_exception(f"pull_ollama_model({model_name})", e)
        return (False, str(e))


def launch_cli_login(backend: str) -> tuple[bool, str]:
    """Open an interactive terminal running the provider's login flow using real OS environment."""
    if backend == "ollama":
        ok = ensure_ollama_background()
        return (ok, "Ollama démarré en local" if ok else "Installez Ollama d'abord.")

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
                hint = "Connectez-vous a votre compte Google (/login si besoin), puis fermez et validez dans AiVoice."
            else:
                run_line = f'call "{exe}" auth login' if exe.lower().endswith((".cmd", ".bat")) else f'"{exe}" auth login'
                hint = "Terminez la connexion Claude dans votre navigateur, puis validez dans AiVoice."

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
    """Verify real CLI authentication or local Ollama readiness."""
    if not force_refresh and backend in _AUTH_STATUS_CACHE:
        return _AUTH_STATUS_CACHE[backend]

    if backend == "ollama":
        installed = is_cli_installed("ollama")
        if not installed:
            _AUTH_STATUS_CACHE["ollama"] = (False, "Ollama non installé")
            return _AUTH_STATUS_CACHE["ollama"]
        ensure_ollama_background()
        tags = list_ollama_installed_models_sync()
        if tags:
            chosen = str(config.get("backend", "ollama_model", default="qwen2.5:7b"))
            detail = f"Prêt ({chosen})" if chosen in tags else f"Prêt ({tags[0]})"
            _save_single_account("ollama", detail)
            _AUTH_STATUS_CACHE["ollama"] = (True, detail)
            return _AUTH_STATUS_CACHE["ollama"]
        _AUTH_STATUS_CACHE["ollama"] = (False, "Ollama prêt — téléchargez un modèle (~8 Go RAM)")
        return _AUTH_STATUS_CACHE["ollama"]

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
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=_no_window_flags(),
            )
        return subprocess.Popen(
            ["bash", "-lc", install_cmd],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except Exception as e:
        conversation_logger.log_exception(f"start_silent_installer({backend})", e)
        return None


def model_has_baked_effort(model_id: str) -> bool:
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
    elif backend == "ollama":
        installed = list_ollama_installed_models_sync()
        rec = [m for m, _ in OLLAMA_8GB_MODELS]
        merged = list(installed)
        for m in rec:
            if m not in merged:
                merged.append(m)
        return merged
    return []


def verify_model_selection(backend: str, model_id: str) -> tuple[bool, bool, str]:
    supports_eff = model_supports_effort(backend, model_id)
    if backend == "antigravity":
        models = query_available_models_sync(backend)
        if models and model_id not in models:
            return (False, supports_eff, f"Modèle '{model_id}' non disponible dans agy models.")
    return (True, supports_eff, "OK")


def get_account_display_and_credits(backend: str, fetch_live: bool = False) -> tuple[str, str]:
    if not is_cli_installed(backend):
        return ("", "--%")
    accs = account_manager.list_for_backend(backend)
    ident = accs[0].email if (accs and accs[0].email) else f"{backend.capitalize()}"
    quota = query_quota_percentage_sync(backend, force=fetch_live) if (fetch_live or backend in _CACHED_QUOTA) else _CACHED_QUOTA.get(backend, "")
    return (ident, quota or ("--%" if not accs else "100%"))


def _pretty_model_label(backend: str, model_id: str) -> tuple[str, str]:
    low = model_id.lower()
    if backend == "ollama":
        return (f"Local (Ollama) • {model_id}", "")
    effort_labels = {"low": "Rapide", "medium": "Moyen", "high": "Puissant", "xhigh": "Max"}
    for suff, fr_lbl in effort_labels.items():
        if low.endswith(f"-{suff}"):
            base = model_id[: -(len(suff) + 1)].replace("-", " ").title()
            return (f"{backend.capitalize()} • {base} ({fr_lbl})", suff)
    base = model_id.replace("-", " ").title()
    return (f"{backend.capitalize()} • {base}", "")


def list_all_account_model_choices() -> list[dict[str, str]]:
    """Build clean single-account model entries for visible backends (antigravity, claude, ollama)."""
    from app.core.cli_runner import get_backend

    entries: list[dict[str, str]] = []
    for bname in VISIBLE_BACKENDS:
        try:
            backend = get_backend(bname)
        except Exception:
            continue
        if bname == "ollama":
            models = list_ollama_installed_models_sync() or [m for m, _ in OLLAMA_8GB_MODELS[:1]]
        else:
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
                "usage": "Local" if bname == "ollama" else "Connecté",
            })
    return entries
