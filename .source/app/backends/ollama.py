"""
VoiceAgent — Ollama Local Backend

Uses the Ollama REST API (localhost:11434) — no account needed.
"""

from __future__ import annotations

import json
import asyncio
from typing import AsyncIterator, Optional

import aiohttp

from app.backends.base import BaseBackend, BackendInfo
from app.core.accounts import AccountProfile

OLLAMA_BASE = "http://localhost:11434"


class OllamaInfo(BackendInfo):
    name = "ollama"
    display_name = "Ollama (Local)"
    cli_command = "ollama"
    install_url = "https://ollama.ai"
    supports_models = True
    supports_accounts = False
    default_models = ["llama3.2", "mistral", "phi4", "gemma3"]


class OllamaBackend(BaseBackend):
    info = OllamaInfo()

    def get_install_command(self) -> str:
        import sys
        if sys.platform == "win32":
            return "winget install Ollama.Ollama"
        elif sys.platform == "darwin":
            return "brew install ollama"
        return "curl -fsSL https://ollama.ai/install.sh | sh"

    async def list_models(self, profile: Optional[AccountProfile] = None) -> list[str]:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(f"{OLLAMA_BASE}/api/tags", timeout=aiohttp.ClientTimeout(total=5)) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return [m["name"] for m in data.get("models", [])]
        except Exception:
            pass
        return list(self.info.default_models)

    async def check_auth(self, profile: Optional[AccountProfile] = None) -> bool:
        """Check if Ollama is running locally."""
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
        model: str = "llama3.2",
        profile: Optional[AccountProfile] = None,
        stream: bool = True,
    ) -> AsyncIterator[str]:
        from app.core.cli_auth import ensure_ollama_background
        from app.core.config import config
        if not await self.check_auth():
            ensure_ollama_background()
            await asyncio.sleep(1.0)
        chosen_model = model or config.get("backend", "ollama_model", default="llama3.2:3b")

        messages = []
        if pre_prompt:
            messages.append({"role": "system", "content": pre_prompt})
        messages.append({"role": "user", "content": prompt})

        payload = {"model": chosen_model, "messages": messages, "stream": stream}

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{OLLAMA_BASE}/api/chat",
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=120),
                ) as resp:
                    async for line in resp.content:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            data = json.loads(line)
                            content = data.get("message", {}).get("content", "")
                            if content:
                                yield content
                            if data.get("done"):
                                break
                        except json.JSONDecodeError:
                            continue
        except Exception as e:
            yield f"[Ollama error: {e}]"
