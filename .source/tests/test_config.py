"""
Tests for the configuration manager.
"""

import tempfile
import sys
from pathlib import Path

import pytest

# Add source dir to path
SRC = Path(__file__).parent.parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def test_config_deep_merge():
    """Deep merge should recursively override nested dicts."""
    from app.core.config import Config
    base = {"a": {"b": 1, "c": 2}, "d": 3}
    override = {"a": {"b": 99}, "e": 5}
    Config._deep_merge(base, override)
    assert base["a"]["b"] == 99
    assert base["a"]["c"] == 2  # preserved
    assert base["d"] == 3       # preserved
    assert base["e"] == 5       # new key added


def test_config_defaults_present():
    """All top-level sections should be present in defaults."""
    from app.core.config import DEFAULT_CONFIG
    required = {"general", "hotkey", "stt", "tts", "backend", "prompt", "logging", "ui"}
    assert required.issubset(set(DEFAULT_CONFIG.keys()))


def test_config_no_secrets_in_defaults():
    """No API keys or tokens should appear in the default config."""
    import json
    from app.core.config import DEFAULT_CONFIG
    serialized = json.dumps(DEFAULT_CONFIG)
    forbidden = ["sk-", "api_key", "secret", "password", "token"]
    for f in forbidden:
        assert f not in serialized.lower(), f"Forbidden string '{f}' found in defaults"


def test_account_profile_serialization():
    """AccountProfile should serialize and deserialize correctly."""
    from app.core.accounts import AccountProfile
    p = AccountProfile(
        name="Test",
        backend="claude",
        email="test@example.com",
        model="claude-sonnet-4-5",
    )
    d = p.to_dict()
    p2 = AccountProfile.from_dict(d)
    assert p2.name == "Test"
    assert p2.backend == "claude"
    assert p2.email == "test@example.com"
    assert p2.model == "claude-sonnet-4-5"
    assert p2.id == p.id  # UUID preserved


def test_backend_factory_valid():
    """get_backend should return correct backend instances."""
    from app.core.cli_runner import get_backend
    from app.backends.antigravity import AntigravityBackend
    from app.backends.claude import ClaudeBackend
    from app.backends.codex import CodexBackend
    from app.backends.ollama import OllamaBackend

    assert isinstance(get_backend("antigravity"), AntigravityBackend)
    assert isinstance(get_backend("claude"), ClaudeBackend)
    assert isinstance(get_backend("codex"), CodexBackend)
    assert isinstance(get_backend("ollama"), OllamaBackend)


def test_backend_factory_invalid():
    """get_backend should raise ValueError for unknown backends."""
    from app.core.cli_runner import get_backend
    with pytest.raises(ValueError):
        get_backend("nonexistent_backend")


def test_pre_prompt_contains_conciseness_rule():
    """The default pre-prompt must instruct the model to be concise."""
    from app.core.config import DEFAULT_PRE_PROMPT
    assert any(word in DEFAULT_PRE_PROMPT.lower() for word in ["court", "concis", "bref", "sentence", "1-3"])
