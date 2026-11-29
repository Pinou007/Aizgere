"""
VoiceAgent — Abstract CLI Backend Base Class

All backends must implement this interface.
"""

from __future__ import annotations

import abc
import shutil
from typing import AsyncIterator, Optional

from app.core.accounts import AccountProfile


class BackendInfo:
    """Metadata about a backend."""
    name: str = ""
    display_name: str = ""
    cli_command: str = ""
    install_url: str = ""
    supports_models: bool = True
    supports_accounts: bool = True
    default_models: list[str] = []


class BaseBackend(abc.ABC):
    """Abstract base class for all CLI AI backends."""

    info: BackendInfo

    def __init__(self, profile: Optional[AccountProfile] = None) -> None:
        self.profile = profile

    # ------------------------------------------------------------------
    # Availability
    # ------------------------------------------------------------------

    def is_installed(self) -> bool:
        """Return True if the CLI binary is available on PATH or in known locations."""
        return shutil.which(self.info.cli_command) is not None

    def get_install_command(self) -> str:
        """Return a shell command to install this backend (platform-specific)."""
        raise NotImplementedError

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    async def login(self, profile: AccountProfile) -> bool:
        """Interactively log in and persist credentials. Return True on success."""
        return True

    async def logout(self, profile: AccountProfile) -> None:
        """Log out and clear credentials."""
        pass

    async def check_auth(self, profile: AccountProfile) -> bool:
        """Verify that an account is still authenticated."""
        return True

    # ------------------------------------------------------------------
    # Models
    # ------------------------------------------------------------------

    async def list_models(self, profile: Optional[AccountProfile] = None) -> list[str]:
        """Return list of available model IDs."""
        return list(self.info.default_models)

    # ------------------------------------------------------------------
    # Inference
    # ------------------------------------------------------------------

    @abc.abstractmethod
    async def query(
        self,
        prompt: str,
        pre_prompt: str = "",
        model: str = "",
        profile: Optional[AccountProfile] = None,
        stream: bool = True,
    ) -> AsyncIterator[str]:
        """Send a query and stream tokens back as an async iterator."""
        ...
        # Make this a valid async generator for type checking
        yield  # type: ignore[misc]

    # ------------------------------------------------------------------
    # Credit / usage (optional — backends may not support this)
    # ------------------------------------------------------------------

    async def get_credit_balance(self, profile: AccountProfile) -> Optional[float]:
        """Return remaining credit balance, or None if unavailable."""
        return None

    def build_env(self, profile: Optional[AccountProfile]) -> dict:
        """Build environment variables for subprocess invocation."""
        import os
        env = dict(os.environ)
        if profile:
            token = profile.get_credential()
            if token:
                env[self._token_env_var()] = token
            # Point config home at the profile's isolated directory
            profile_dir = profile.ensure_profile_dir()
            env[self._config_home_env_var()] = str(profile_dir)
        return env

    def _token_env_var(self) -> str:
        """Override to set the env var name for the API token."""
        return "API_TOKEN"

    def _config_home_env_var(self) -> str:
        """Override to set the env var name for the config directory."""
        return "XDG_CONFIG_HOME"
