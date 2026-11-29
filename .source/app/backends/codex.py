"""
AiVoice — OpenAI Codex CLI Backend
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import AsyncIterator, Optional

from app.backends.base import BaseBackend, BackendInfo
from app.core.accounts import AccountProfile
from app.core.cli_runner import stream_process


def _find_codex_executable() -> str:
    found = shutil.which("codex")
    if found:
        return found
    win_candidate = Path.home() / "AppData" / "Local" / "Programs" / "OpenAI" / "Codex" / "bin" / "codex.exe"
    if win_candidate.exists():
        return str(win_candidate)
    return "codex"


class CodexInfo(BackendInfo):
    name = "codex"
    display_name = "OpenAI Codex"
    cli_command = "codex"
    install_url = "https://github.com/openai/codex"
    supports_models = True
    supports_accounts = True
    default_models = [
        "o4-mini",
        "o3",
        "gpt-4o",
        "gpt-4o-mini",
    ]


class CodexBackend(BaseBackend):
    info = CodexInfo()

    def get_install_command(self) -> str:
        return "winget install OpenAI.Codex"

    def _token_env_var(self) -> str:
        return "OPENAI_API_KEY"

    def _config_home_env_var(self) -> str:
        return "OPENAI_CONFIG_DIR"

    async def check_auth(self, profile: AccountProfile) -> bool:
        token = profile.get_credential() if profile else None
        return bool(token) or (profile.profile_dir.exists() and any(profile.profile_dir.iterdir()))

    async def query(
        self,
        prompt: str,
        pre_prompt: str = "",
        model: str = "",
        profile: Optional[AccountProfile] = None,
        stream: bool = True,
    ) -> AsyncIterator[str]:
        from app.core.config import config
        env = self.build_env(profile)
        exe = _find_codex_executable()
        chosen_model = model or config.get("backend", "codex_model", default="o4-mini")
        cwd = config.get("workspace", "current_dir", default="")
        full_prompt = f"{pre_prompt}\n\nUser: {prompt}" if pre_prompt else prompt
        cmd = [exe, "exec"]
        if chosen_model:
            cmd += ["--model", chosen_model]
        cmd += [full_prompt]

        async for chunk in stream_process(cmd, env=env, cwd=cwd):
            yield chunk
