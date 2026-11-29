from app.core.config import config, DEFAULT_PRE_PROMPT
from app.core.accounts import AccountProfile, account_manager
from app.core.logger import conversation_logger
from app.core.cli_runner import get_backend
from app.backends.antigravity import AntigravityBackend
from app.backends.claude import ClaudeBackend
from app.backends.codex import CodexBackend
from app.backends.ollama import OllamaBackend

print("All imports OK")
print("Config path:", config.config_path)
print("Backend:", config.get("backend", "active"))
print("Pre-prompt length:", len(DEFAULT_PRE_PROMPT), "chars")
print("Accounts loaded:", len(account_manager.all()))

b = get_backend("antigravity")
print("Antigravity installed:", b.is_installed())
b2 = get_backend("ollama")
print("Ollama installed:", b2.is_installed())
