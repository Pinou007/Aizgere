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


def build_enriched_prompt(
    prompt: str,
    pre_prompt: str = "",
    image_paths: Optional[list[str]] = None,
    is_first_turn: bool = True,
) -> str:
    """Inject pre-prompt & concise system context ONCE at conversation start, then natural prompt."""
    sections: list[str] = []
    if is_first_turn and pre_prompt and pre_prompt.strip():
        sections.append(pre_prompt.strip())
    if is_first_turn and config.get("prompt", "enrich_system_context", default=True):
        cwd = config.get("workspace", "current_dir", default=".")
        allow_prog = config.get("workspace", "allow_programs", default=True)
        ctx = (
            f"[System] OS={platform.system()} | Host={platform.node()} "
            f"| Time={datetime.now().strftime('%Y-%m-%d %H:%M')} | CWD={cwd} | AllowApps={allow_prog}"
        )
        sections.append(ctx)
    if image_paths:
        imgs = "\n".join(f"- Image: {p}" for p in image_paths)
        sections.append(f"[Attached Images]\n{imgs}")
    if sections:
        sections.append(f"User: {prompt}")
        return "\n\n".join(sections)
    return prompt


class AntigravityInfo(BackendInfo):
    name = "antigravity"
    display_name = "Google Antigravity (agy)"
    cli_command = "agy"
    install_url = "https://antigravity.google.com"
    supports_models = True
    supports_accounts = False
    default_models = [
        "gemini-4-hydrogen-low",
        "gemini-4-hydrogen-medium",
        "gemini-4-hydrogen-high",
        "gemini-4-hydrogen-xhigh",
        "claude-sonnet-4-6",
        "claude-opus-4-6-thinking",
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
        chosen_model = model or config.get("backend", "antigravity_model", default="gemini-4-hydrogen-low")
        effort = config.get("backend", "antigravity_effort", default="low")
        admin_mode = bool(config.get("workspace", "admin_mode", default=True))
        ask_conf = bool(config.get("workspace", "ask_confirmation", default=False))
        cwd = config.get("workspace", "current_dir", default="")

        full_prompt = build_enriched_prompt(
            prompt,
            pre_prompt,
            image_paths=image_paths,
            is_first_turn=bool(pre_prompt and pre_prompt.strip()),
        )

        async def _run_once(m_name: str):
            cmd = [exe, "--output-format", "stream-json"]
            if m_name:
                cmd += ["--model", m_name]
            if effort and model_supports_effort("antigravity", m_name) and not model_has_baked_effort(m_name):
                cmd += ["--effort", effort]
            if admin_mode and not ask_conf:
                cmd += ["--dangerously-skip-permissions", "--mode", "auto"]
            else:
                cmd += ["--mode", "accept-edits"]
            if cwd:
                cmd += ["--add-dir", cwd]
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

        try:
            async for chunk in _run_once(chosen_model):
                yield chunk
        except RuntimeError as exc:
            err_low = str(exc).lower()
            if "invalid model selection" in err_low or "not recognized as a known model" in err_low:
                loop = asyncio.get_event_loop()
                live = await loop.run_in_executor(None, query_available_models_sync, "antigravity", True)
                fallback_m = live[0] if live else "gemini-4-hydrogen-low"
                if fallback_m and fallback_m != chosen_model:
                    config.set("backend", "antigravity_model", value=fallback_m)
                    async for chunk in _run_once(fallback_m):
                        yield chunk
                    return
            raise

    async def list_models(self, profile: Optional[AccountProfile] = None) -> list[str]:
        loop = asyncio.get_event_loop()
        live = await loop.run_in_executor(None, query_available_models_sync, "antigravity")
        return live or list(self.info.default_models)
