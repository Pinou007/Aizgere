"""
AiVoice — Ollama Local LLM Backend (~8 GB RAM) with Native Tool Calling

Uses Ollama's official REST API (`localhost:11434/api/chat`) and pre-built native JSON tool-calling:
- Auto-starts local `ollama serve` daemon silently if needed
- Supports curated ~8 GB RAM models (`qwen2.5:7b`, `llama3.1:8b`, `qwen3:8b`, `mistral:7b`)
- Executes real tools identically to Antigravity & Claude: open apps/URLs/folders,
  list/read/write files inside workspace, and run PowerShell / Bash commands.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from pathlib import Path
from typing import AsyncIterator, Optional

import aiohttp

from app.backends.antigravity import build_enriched_prompt
from app.backends.base import BaseBackend, BackendInfo
from app.core.accounts import AccountProfile
from app.core.config import DEFAULT_WORKSPACE_BASE, config
from app.core.logger import conversation_logger

OLLAMA_BASE = "http://127.0.0.1:11434"

_OLLAMA_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "open_app_or_url",
            "description": "Open a Windows/Linux application (calc, notepad, explorer, spotify...), a local folder, or a web URL (https://...).",
            "parameters": {
                "type": "object",
                "properties": {
                    "target": {"type": "string", "description": "App name, executable, folder path, or https URL"}
                },
                "required": ["target"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_shell",
            "description": "Execute a PowerShell (Windows) or Bash (Linux) command inside the active working directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Command line to execute"}
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List files and folders inside a directory (defaults to active working folder).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Directory path (optional)"}
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_text_file",
            "description": "Read up to 16 KB of a text file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path to file"}
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_text_file",
            "description": "Write or update a text file inside the active working directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative or absolute path"},
                    "content": {"type": "string", "description": "File text content"},
                },
                "required": ["path", "content"],
            },
        },
    },
]


def _execute_local_tool(name: str, args: dict, cwd: Path) -> tuple[str, str]:
    """Execute one Ollama tool call safely and return (cmd_preview_or_empty, json_result)."""
    allow_prog = bool(config.get("workspace", "allow_programs", default=True))
    admin_mode = bool(config.get("workspace", "admin_mode", default=True))
    ask_conf = bool(config.get("workspace", "ask_confirmation", default=False))
    flags = subprocess.CREATE_NO_WINDOW if (sys.platform == "win32" and hasattr(subprocess, "CREATE_NO_WINDOW")) else 0

    try:
        if name == "open_app_or_url":
            if not allow_prog:
                return ("", json.dumps({"ok": False, "error": "Ouverture de programmes désactivée dans les paramètres."}))
            target = str(args.get("target", "")).strip()
            if not target:
                return ("", json.dumps({"ok": False, "error": "Cible vide"}))
            if sys.platform == "win32":
                safe_sq = target.replace("'", "''")
                ps_cmd = f"Start-Process -FilePath '{safe_sq}'; Start-Sleep -Milliseconds 1200"
                res = subprocess.run(
                    ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
                    cwd=str(cwd),
                    capture_output=True,
                    text=True,
                    timeout=12,
                    creationflags=flags,
                )
                return (ps_cmd, json.dumps({"ok": res.returncode == 0, "returncode": res.returncode, "stderr": res.stderr.strip()}))
            else:
                subprocess.Popen(["xdg-open", target], start_new_session=True)
                return (f"xdg-open {target}", json.dumps({"ok": True}))

        if name == "run_shell":
            if not admin_mode or ask_conf:
                return ("", json.dumps({"ok": False, "error": "Exécution shell automatique désactivée (mode confirmation actif)."}))
            command = str(args.get("command", "")).strip()
            if not command:
                return ("", json.dumps({"ok": False, "error": "Commande vide"}))
            shell_cmd = (
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", command]
                if sys.platform == "win32"
                else ["bash", "-lc", command]
            )
            res = subprocess.run(
                shell_cmd,
                cwd=str(cwd),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=30,
                creationflags=flags,
            )
            out = (res.stdout or "")[:8000]
            err = (res.stderr or "")[:4000]
            return (command, json.dumps({"ok": res.returncode == 0, "returncode": res.returncode, "stdout": out, "stderr": err}))

        if name == "list_files":
            raw_p = str(args.get("path", "") or "").strip()
            target_dir = Path(raw_p) if raw_p else cwd
            if not target_dir.is_absolute():
                target_dir = (cwd / target_dir).resolve()
            if not target_dir.exists():
                return ("", json.dumps({"ok": False, "error": "Dossier introuvable"}))
            items = [f"{'[D] ' if p.is_dir() else ''}{p.name}" for p in sorted(target_dir.iterdir())[:100]]
            return ("", json.dumps({"ok": True, "path": str(target_dir), "items": items}))

        if name == "read_text_file":
            raw_p = str(args.get("path", "")).strip()
            fp = Path(raw_p) if Path(raw_p).is_absolute() else (cwd / raw_p).resolve()
            if not fp.exists() or not fp.is_file():
                return ("", json.dumps({"ok": False, "error": "Fichier introuvable"}))
            return ("", json.dumps({"ok": True, "content": fp.read_text(encoding="utf-8", errors="ignore")[:16000]}))

        if name == "write_text_file":
            raw_p = str(args.get("path", "")).strip()
            fp = (Path(raw_p) if Path(raw_p).is_absolute() else (cwd / raw_p)).resolve()
            # Keep writes bounded cleanly within workspace root unless admin_mode is enabled
            if not admin_mode and cwd.resolve() not in fp.parents:
                return ("", json.dumps({"ok": False, "error": "Écriture hors du dossier de travail refusée."}))
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text(str(args.get("content", "")), encoding="utf-8")
            return (f"# write {fp.name}", json.dumps({"ok": True, "path": str(fp)}))
    except Exception as e:
        return ("", json.dumps({"ok": False, "error": str(e)}))

    return ("", json.dumps({"ok": False, "error": f"Unknown tool: {name}"}))


class OllamaInfo(BackendInfo):
    name = "ollama"
    display_name = "LLM Local (Ollama ~8 Go RAM)"
    cli_command = "ollama"
    install_url = "https://ollama.com"
    supports_models = True
    supports_accounts = False
    default_models = ["qwen2.5:7b", "llama3.1:8b", "qwen3:8b", "mistral:7b"]


class OllamaBackend(BaseBackend):
    info = OllamaInfo()

    def get_install_command(self) -> str:
        if sys.platform == "win32":
            return "winget install --id Ollama.Ollama -e --accept-source-agreements --accept-package-agreements"
        if sys.platform == "darwin":
            return "brew install ollama"
        return "curl -fsSL https://ollama.com/install.sh | sh"

    async def list_models(self, profile: Optional[AccountProfile] = None) -> list[str]:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(f"{OLLAMA_BASE}/api/tags", timeout=aiohttp.ClientTimeout(total=4)) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        tags = [m["name"] for m in data.get("models", []) if m.get("name")]
                        if tags:
                            return tags
        except Exception:
            pass
        return list(self.info.default_models)

    async def check_auth(self, profile: Optional[AccountProfile] = None) -> bool:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(f"{OLLAMA_BASE}/api/tags", timeout=aiohttp.ClientTimeout(total=3)) as resp:
                    return resp.status == 200
        except Exception:
            return False

    async def query(
        self,
        prompt: str,
        pre_prompt: str = "",
        model: str = "qwen2.5:7b",
        profile: Optional[AccountProfile] = None,
        stream: bool = True,
        image_paths: Optional[list[str]] = None,
    ) -> AsyncIterator[str]:
        from app.core.cli_auth import ensure_ollama_background, list_ollama_installed_models_sync

        if not await self.check_auth():
            ensure_ollama_background()
            await asyncio.sleep(1.5)
            if not await self.check_auth():
                raise RuntimeError("Ollama local n'est pas installé ou ne répond pas. Installez-le dans Paramètres → Connexion IA.")

        installed = list_ollama_installed_models_sync()
        chosen_model = model or config.get("backend", "ollama_model", default="qwen2.5:7b")
        if installed and chosen_model not in installed:
            # Prefer an actually downloaded model when configured default isn't pulled yet
            chosen_model = installed[0]
        if not installed:
            raise RuntimeError(
                f"Aucun modèle local téléchargé dans Ollama. Cliquez sur « Télécharger » dans Connexion IA pour installer {chosen_model}."
            )

        cwd = Path(config.get("workspace", "current_dir", default=str(DEFAULT_WORKSPACE_BASE)))
        cwd.mkdir(parents=True, exist_ok=True)
        enriched = build_enriched_prompt(prompt, pre_prompt, image_paths=image_paths)
        messages: list[dict] = [{"role": "user", "content": enriched}]
        loop = asyncio.get_running_loop()

        async with aiohttp.ClientSession() as session:
            # Up to 6 tool turns, then final user-visible response
            for _step in range(6):
                payload = {
                    "model": chosen_model,
                    "messages": messages,
                    "tools": _OLLAMA_TOOLS,
                    "stream": False,
                }
                async with session.post(
                    f"{OLLAMA_BASE}/api/chat",
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=180),
                ) as resp:
                    if resp.status != 200:
                        err_txt = await resp.text()
                        raise RuntimeError(f"Erreur Ollama ({resp.status}) : {err_txt[:300]}")
                    data = await resp.json()

                msg = data.get("message", {})
                tool_calls = msg.get("tool_calls") or []
                content = str(msg.get("content") or "")

                if tool_calls:
                    messages.append(msg)
                    for tc in tool_calls:
                        fn = tc.get("function", {})
                        tname = str(fn.get("name", ""))
                        targs = fn.get("arguments") or {}
                        if isinstance(targs, str):
                            try:
                                targs = json.loads(targs)
                            except json.JSONDecodeError:
                                targs = {}
                        conversation_logger.log_event("OLLAMA_TOOL", tname, str(targs)[:180])
                        cmd_preview, result_json = await loop.run_in_executor(
                            None, _execute_local_tool, tname, targs, cwd
                        )
                        if cmd_preview:
                            yield f"\n[[nospeak]]\n```powershell\n{cmd_preview}\n```\n[[/nospeak]]\n"
                        messages.append({"role": "tool", "name": tname, "content": result_json})
                    continue

                if content:
                    yield content
                break
