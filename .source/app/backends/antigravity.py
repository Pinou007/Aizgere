"""
AiVoice — Google Antigravity CLI Backend (agy)

- Streams live JSON events (--output-format stream-json) for smooth token reveal
  and structured code blocks for real executed commands.
- Uses isolated profile HOME/APPDATA via build_isolated_env() + copied CLI in AiVoiceData/cli_tools/.
- Passes --dangerously-skip-permissions / --mode based on user AI permission settings.
"""

from __future__ import annotations

import asyncio
import json
import platform
from datetime import datetime
from typing import AsyncIterator, Optional

from app.backends.base import BaseBackend, BackendInfo
from app.core.accounts import AccountProfile
from app.core.cli_auth import (
    build_isolated_env,
    find_cli_executable,
    model_has_baked_effort,
    model_supports_effort,
    prepare_isolated_cli_copy,
    query_available_models_sync,
)
from app.core.cli_runner import stream_process
from app.core.config import config


def build_enriched_prompt(prompt: str, pre_prompt: str = "", image_paths: Optional[list[str]] = None) -> str:
    """Optionally prepend system diagnostics (PC, OS, time, CWD) + pre_prompt + image refs."""
    sections: list[str] = []
    if pre_prompt:
        sections.append(pre_prompt.strip())
    if config.get("prompt", "enrich_system_context", default=True):
        cwd = config.get("workspace", "current_dir", default=".")
        allow_prog = config.get("workspace", "allow_programs", default=True)
        ask_conf = config.get("workspace", "ask_confirmation", default=False)
        ctx = (
            f"[System Context] Host={platform.node()} | OS={platform.platform()} "
            f"| Time={datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | CWD={cwd} "
            f"| AllowLaunchPrograms={allow_prog} | AskConfirmation={ask_conf}"
        )
        if allow_prog and platform.system() == "Windows":
            ctx += (
                "\n[Windows GUI Launch Rule] To open any Windows/UWP app or URL (`calc`, `notepad`, browser URL, folder), "
                "execute via shell tool: `Start-Process \"<target>\"; Start-Sleep -Milliseconds 1200` "
                "(NO `-WindowStyle` on URLs; the 1.2s sleep is mandatory so Windows UWP/DCOM activation completes cleanly)."
            )
        sections.append(ctx)
    if image_paths:
        imgs = "\n".join(f"- Image jointe: {p}" for p in image_paths)
        sections.append(f"[Attached Images]\n{imgs}")
    sections.append(f"User: {prompt}")
    return "\n\n".join(sections)


class AntigravityInfo(BackendInfo):
    name = "antigravity"
    display_name = "Google Antigravity (agy)"
    cli_command = "agy"
    install_url = "https://antigravity.google.com"
    supports_models = True
    supports_accounts = False
    default_models = [
        "gemini-3.8-flash-low",
        "gemini-3.8-flash-medium",
        "gemini-3.8-flash-high",
        "gemini-4-hydrogen-low",
        "gemini-4-hydrogen-medium",
        "gemini-4-hydrogen-high",
        "gemini-4-hydrogen-xhigh",
        "claude-sonnet-4-6",
        "claude-opus-4-6-thinking",
        "gpt-oss-120b-medium",
    ]


class AntigravityBackend(BaseBackend):
    info = AntigravityInfo()

    def get_install_command(self) -> str:
        return "winget install Google.Antigravity"

    def build_env(self, profile: Optional[AccountProfile]) -> dict:
        return build_isolated_env("antigravity", profile)

    async def check_auth(self, profile: AccountProfile) -> bool:
        exe = find_cli_executable("antigravity")
        if not exe:
            return False
        env = self.build_env(profile)
        try:
            proc = await asyncio.create_subprocess_exec(
                exe,
                "--version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
            )
            await proc.communicate()
            return proc.returncode == 0
        except Exception:
            return False

    async def query(
        self,
        prompt: str,
        pre_prompt: str = "",
        model: str = "",
        profile: Optional[AccountProfile] = None,
        stream: bool = True,
        image_paths: Optional[list[str]] = None,
    ) -> AsyncIterator[str]:
        env = self.build_env(profile)
        exe = find_cli_executable("antigravity") or "agy"
        chosen_model = model or config.get("backend", "antigravity_model", default="gemini-3.8-flash-low")
        effort = config.get("backend", "antigravity_effort", default="low")
        admin_mode = bool(config.get("workspace", "admin_mode", default=True))
        ask_conf = bool(config.get("workspace", "ask_confirmation", default=False))
        cwd = config.get("workspace", "current_dir", default="")

        full_prompt = build_enriched_prompt(prompt, pre_prompt, image_paths=image_paths)
        cmd = [exe, "--output-format", "stream-json"]
        if chosen_model:
            cmd += ["--model", chosen_model]
        if effort and model_supports_effort("antigravity", chosen_model) and not model_has_baked_effort(chosen_model):
            cmd += ["--effort", effort]
        if admin_mode and not ask_conf:
            cmd += ["--dangerously-skip-permissions"]
        else:
            cmd += ["--mode", "accept-edits"]
        cmd += ["--print", full_prompt]

        buf = ""
        emitted_any = False
        async for raw_chunk in stream_process(cmd, env=env, cwd=cwd):
            buf += raw_chunk
            while "\n" in buf:
                line, buf = buf.split("\n", 1)
                line = line.strip()
                if not line:
                    continue
                if not line.startswith("{"):
                    if line.startswith("[Error:") or line.startswith("[Timeout]"):
                        raise RuntimeError(line)
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    continue

                ev_type = ev.get("event", "")
                if ev_type == "step_update":
                    su = ev.get("step_update", {})
                    stype = su.get("step_type", "")
                    if stype == "agent_response":
                        delta = su.get("text_delta", "")
                        if delta:
                            emitted_any = True
                            yield delta
                    elif stype == "tool" and su.get("state") == "DONE":
                        info = su.get("tool_info", {})
                        params = info.get("parameters", {})
                        cmd_line = params.get("CommandLine") or params.get("command") or ""
                        if cmd_line:
                            yield f"\n[[nospeak]]\n```powershell\n{cmd_line}\n```\n[[/nospeak]]\n"
                elif ev_type == "result":
                    res = ev.get("result", {})
                    if res.get("status") == "ERROR":
                        raise RuntimeError(res.get("error") or res.get("response") or "Erreur CLI Antigravity")
                    if not emitted_any and res.get("response"):
                        yield str(res["response"])
                elif ev_type == "error":
                    raise RuntimeError(str(ev.get("error") or ev))

    async def list_models(self, profile: Optional[AccountProfile] = None) -> list[str]:
        loop = asyncio.get_event_loop()
        live = await loop.run_in_executor(None, query_available_models_sync, "antigravity")
        return live or list(self.info.default_models)
