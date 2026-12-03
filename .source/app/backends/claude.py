"""
AiVoice — Claude CLI Backend (Anthropic)

- Streams live JSON events (--output-format stream-json --verbose --include-partial-messages)
- Uses single-account OS credentials & `.cmd`/`.exe` Windows-safe resolution
- Executes real tools (`Bash`, `PowerShell`, `Edit`, `Write`) cleanly
"""

from __future__ import annotations

import asyncio
import json
import sys
from typing import AsyncIterator, Optional

from app.backends.antigravity import build_enriched_prompt
from app.backends.base import BaseBackend, BackendInfo
from app.core.accounts import AccountProfile
from app.core.cli_auth import (
    build_isolated_env,
    find_cli_executable,
    model_has_baked_effort,
    model_supports_effort,
)
from app.core.cli_runner import stream_process
from app.core.config import config


class ClaudeInfo(BackendInfo):
    name = "claude"
    display_name = "Claude (Anthropic)"
    cli_command = "claude"
    install_url = "https://docs.anthropic.com/en/docs/claude-code"
    supports_models = True
    supports_accounts = False
    default_models = [
        "claude-haiku-4-5",
        "claude-sonnet-4-5",
        "claude-opus-4-5",
        "claude-3-5-sonnet-20241022",
    ]


class ClaudeBackend(BaseBackend):
    info = ClaudeInfo()

    def get_install_command(self) -> str:
        return "npm install -g @anthropic-ai/claude-code"

    def _token_env_var(self) -> str:
        return "ANTHROPIC_API_KEY"

    def _config_home_env_var(self) -> str:
        return "CLAUDE_CONFIG_DIR"

    def build_env(self, profile: Optional[AccountProfile] = None) -> dict:
        return build_isolated_env("claude", profile)

    async def check_auth(self, profile: Optional[AccountProfile] = None) -> bool:
        from app.core.cli_auth import verify_cli_connection
        ok, _ = await asyncio.get_event_loop().run_in_executor(None, verify_cli_connection, "claude", False)
        return ok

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
        exe = find_cli_executable("claude") or ("claude.cmd" if sys.platform == "win32" else "claude")
        chosen_model = model or config.get("backend", "claude_model", default="claude-haiku-4-5")
        effort = config.get("backend", "claude_effort", default="low")
        admin_mode = bool(config.get("workspace", "admin_mode", default=True))
        ask_conf = bool(config.get("workspace", "ask_confirmation", default=False))
        cwd = config.get("workspace", "current_dir", default="")

        full_prompt = build_enriched_prompt(
            prompt,
            pre_prompt,
            image_paths=image_paths,
            is_first_turn=bool(pre_prompt and pre_prompt.strip()),
        )
        cmd = [
            exe,
            "--print",
            "--output-format", "stream-json",
            "--verbose",
            "--include-partial-messages",
        ]
        if chosen_model:
            cmd += ["--model", chosen_model]
        if effort and model_supports_effort("claude", chosen_model) and not model_has_baked_effort(chosen_model):
            cmd += ["--effort", effort]
        if admin_mode and not ask_conf:
            cmd += ["--dangerously-skip-permissions", "--permission-mode", "bypassPermissions"]
        else:
            cmd += ["--permission-mode", "acceptEdits"]
        cmd.append(full_prompt)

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

                ev_type = ev.get("type", "")
                if ev_type == "stream_event":
                    sub = ev.get("event", {})
                    if sub.get("type") == "content_block_delta":
                        delta = sub.get("delta", {})
                        if delta.get("type") == "text_delta":
                            txt = delta.get("text", "")
                            if txt:
                                emitted_any = True
                                yield txt
                elif ev_type == "assistant":
                    msg = ev.get("message", {})
                    if ev.get("is_api_error_message") or ev.get("error"):
                        texts = [b.get("text", "") for b in msg.get("content", []) if b.get("type") == "text"]
                        raise RuntimeError(" ".join(texts).strip() or str(ev.get("error")))
                    for blk in msg.get("content", []):
                        btype = blk.get("type", "")
                        if btype == "tool_use":
                            tname = blk.get("name", "tool")
                            tin = blk.get("input", {}) if isinstance(blk.get("input"), dict) else {}
                            cmd_txt = tin.get("command") or tin.get("CommandLine") or ""
                            if cmd_txt:
                                yield f"\n[[nospeak]]\n```powershell\n{cmd_txt}\n```\n[[/nospeak]]\n"
                        elif btype == "text" and not emitted_any:
                            txt = blk.get("text", "")
                            if txt:
                                emitted_any = True
                                yield txt
                elif ev_type == "result":
                    if ev.get("is_error"):
                        raise RuntimeError(str(ev.get("result") or "Erreur Claude Code CLI"))
                    if not emitted_any and ev.get("result"):
                        yield str(ev["result"])
