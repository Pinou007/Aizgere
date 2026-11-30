"""
VoiceAgent — Multi-Account Manager

Each CLI backend supports multiple named profiles.
Credentials are stored in the OS keychain (keyring).
Per-profile config dirs are isolated under CONFIG_DIR/profiles/<backend>/<profile_name>/
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

import keyring
import platformdirs

from app.core.config import APP_NAME, APP_AUTHOR, CONFIG_DIR, PROFILES_DIR as PORTABLE_PROFILES_DIR

PROFILES_DIR = PORTABLE_PROFILES_DIR
PROFILES_INDEX = CONFIG_DIR / "profiles_index.json"

KEYRING_SERVICE = "AiVoice"


@dataclass
class AccountProfile:
    """Represents a single authenticated account for a backend."""

    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = ""
    backend: str = ""
    email: str = ""
    display_name: str = ""
    config_dir: str = ""
    model: str = ""
    priority: int = 0
    credit_balance: Optional[float] = None
    auto_switch: bool = False
    active: bool = True
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "AccountProfile":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})

    @property
    def label(self) -> str:
        return self.display_name or self.name or self.email or self.id[:8]

    @property
    def profile_dir(self) -> Path:
        """Isolated per-profile config directory."""
        return Path(self.config_dir) if self.config_dir else PROFILES_DIR / self.backend / self.id

    def get_credential(self) -> Optional[str]:
        """Retrieve stored credential/token from OS keychain."""
        return keyring.get_password(KEYRING_SERVICE, self.id)

    def set_credential(self, token: str) -> None:
        """Store credential/token in OS keychain."""
        keyring.set_password(KEYRING_SERVICE, self.id, token)

    def delete_credential(self) -> None:
        """Remove credential from OS keychain."""
        try:
            keyring.delete_password(KEYRING_SERVICE, self.id)
        except keyring.errors.PasswordDeleteError:
            pass

    def ensure_profile_dir(self) -> Path:
        """Create and return the isolated profile directory."""
        d = self.profile_dir
        d.mkdir(parents=True, exist_ok=True)
        return d


class AccountManager:
    """Manages a list of account profiles, persisted as JSON."""

    def __init__(self) -> None:
        self._profiles: list[AccountProfile] = []
        self._load()

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    def add(self, profile: AccountProfile) -> AccountProfile:
        """Add a new profile and persist."""
        profile.ensure_profile_dir()
        self._profiles.append(profile)
        self._save()
        return profile

    def remove(self, profile_id: str) -> None:
        """Remove a profile by ID, also deleting its credential."""
        profile = self.get(profile_id)
        if profile:
            profile.delete_credential()
            self._profiles = [p for p in self._profiles if p.id != profile_id]
            self._save()

    def update(self, profile: AccountProfile) -> None:
        """Persist an updated profile."""
        for i, p in enumerate(self._profiles):
            if p.id == profile.id:
                self._profiles[i] = profile
                break
        self._save()

    def get(self, profile_id: str) -> Optional[AccountProfile]:
        """Get a profile by ID."""
        return next((p for p in self._profiles if p.id == profile_id), None)

    def list_for_backend(self, backend: str) -> list[AccountProfile]:
        """Return all profiles for a given backend, sorted by priority."""
        return sorted(
            [p for p in self._profiles if p.backend == backend],
            key=lambda p: p.priority,
        )

    def all(self) -> list[AccountProfile]:
        return list(self._profiles)

    def next_active(self, backend: str, current_id: str) -> Optional[AccountProfile]:
        """Return the next available account for auto-switching."""
        profiles = self.list_for_backend(backend)
        ids = [p.id for p in profiles if p.active]
        if current_id in ids:
            idx = ids.index(current_id)
            candidates = ids[idx + 1:] + ids[:idx]
            if candidates:
                return self.get(candidates[0])
        return None

    def reorder(self, backend: str, ordered_ids: list[str]) -> None:
        """Re-assign priorities based on a new ordered list of IDs."""
        for i, pid in enumerate(ordered_ids):
            profile = self.get(pid)
            if profile and profile.backend == backend:
                profile.priority = i
        self._save()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _load(self) -> None:
        if PROFILES_INDEX.exists():
            try:
                raw = json.loads(PROFILES_INDEX.read_text(encoding="utf-8"))
                self._profiles = [AccountProfile.from_dict(p) for p in raw]
            except Exception as exc:  # noqa: BLE001
                print(f"[AccountManager] Failed to load profiles: {exc}")
                self._profiles = []

    def save(self) -> None:
        self._save()

    def _save(self) -> None:
        PROFILES_DIR.mkdir(parents=True, exist_ok=True)
        PROFILES_INDEX.parent.mkdir(parents=True, exist_ok=True)
        PROFILES_INDEX.write_text(
            json.dumps([p.to_dict() for p in self._profiles], indent=2, default=str),
            encoding="utf-8",
        )


# Module-level singleton
account_manager = AccountManager()
