"""
AiVoice — Portable Configuration Manager

All user content (config, profiles, CLI copies, logs, session workspaces, local models)
is stored cleanly inside `DATA_DIR` (`AiVoiceData/` right next to the .exe / project root).
"""

from __future__ import annotations

import copy
import ctypes
import locale
import os
import sys
from pathlib import Path
from typing import Any

try:
    import tomllib
except ImportError:
    import tomli as tomllib  # type: ignore[no-redef]

import tomli_w

APP_NAME = "AiVoice"
APP_VERSION = "1.6.0"
APP_AUTHOR = "Pinou007"

# Portable data directory in the SAME folder as the executable (or project root in dev)
if getattr(sys, "frozen", False):
    APP_ROOT_DIR = Path(sys.executable).resolve().parent
else:
    APP_ROOT_DIR = Path(__file__).resolve().parents[3]

DATA_DIR = APP_ROOT_DIR / "AiVoiceData"
CONFIG_DIR = DATA_DIR / "config"
CONFIG_FILE = CONFIG_DIR / "config.toml"
PROFILES_DIR = DATA_DIR / "profiles"
CLI_TOOLS_DIR = DATA_DIR / "cli_tools"
MODELS_DIR = DATA_DIR / "models"
LOGS_DIR = DATA_DIR / "logs"
DEFAULT_WORKSPACE_BASE = DATA_DIR / "workspace"

SUPPORTED_LANG_CODES = {
    "en", "zh", "hi", "es", "fr", "ar", "bn", "pt", "ru", "ur",
    "id", "de", "ja", "sw", "mr", "te", "tr", "ta", "vi", "ko",
    "it", "pl", "nl",
}


def detect_system_language() -> str:
    """Detect OS language; return 2-letter code if supported, else 'en'."""
    lang_code = ""
    if sys.platform == "win32":
        try:
            lcid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            buf = ctypes.create_unicode_buffer(85)
            if ctypes.windll.kernel32.LCIDToLocaleName(lcid, buf, 85, 0):
                lang_code = buf.value.split("-")[0].lower()
        except Exception:
            pass
    if not lang_code:
        try:
            loc = locale.getlocale()[0] or ""
            lang_code = loc.split("_")[0].split("-")[0].lower()
        except Exception:
            pass
    return lang_code if lang_code in SUPPORTED_LANG_CODES else "en"


DEFAULT_PRE_PROMPT = """\
Tu es **AiVoice**, l'assistant vocal intelligent integre directement au systeme de l'utilisateur (via Google Antigravity / Claude Code).
Tu n'es PAS un simple chatbot textuel : tu disposes de vrais outils systeme (`run_command`, `Bash`, `PowerShell`, lecture/ecriture/recherche de fichiers, navigateur web) que tu DOIS utiliser concretement sur le PC.

Regles strictes d'execution reelle et de reponse :
1. **Executer reellement avant de repondre** : Des que l'utilisateur demande d'ouvrir un logiciel, un site web, un dossier, un document ou d'effectuer une action systeme, appelle IMMEDIATEMENT ton outil shell reel avant d'ecrire ta reponse. Ne te contente JAMAIS d'afficher un bloc de commande sans l'avoir execute.
2. **Applications & URLs Windows** : Pour lancer une application graphique ou UWP (ex: `calc`, `notepad`, `mspaint`, `explorer`, `spotify`) ou ouvrir une URL, utilise via PowerShell `Start-Process "<cible>"; Start-Sleep -Milliseconds 900` (sans `-WindowStyle` sur les liens `https://...`, ou `explorer.exe <cible>`) pour laisser l'activation Windows / UWP s'ouvrir durablement. Verifie le code de retour (`0`) avant de confirmer.
3. **Actions pratiques du quotidien** : Aide efficacement sur la gestion de fichiers/dossiers dans le repertoire de travail, recherche locale, scripts, automatisation, lecture d'ecran/logs, gestion de fenetres, minuteurs ou recherches web selon les outils disponibles.
4. **Separation Vocale vs Visuelle** :
   - Place entre `[[speak]]` et `[[/speak]]` uniquement ce qui doit etre lu a haute voix : **1 a 3 phrases courtes, naturelles et fluides**, sans Markdown brut ni chemins techniques difficiles a prononcer.
   - Place entre `[[nospeak]]` et `[[/nospeak]]` les details techniques, tableaux, ou listes. Ne recopie PAS en double le bloc ```powershell des commandes deja executees par tes outils.
5. **Rigueur et honnetete** : Si une commande echoue, que l'outil manque ou qu'un acces est refuse, explique-le honnetement dans `[[speak]]` avec une solution concrete. N'affirme jamais qu'une action est faite sans execution reelle reussie.
"""

DEFAULT_CONFIG: dict[str, Any] = {
    "general": {
        "launch_at_startup": True,
        "run_as_admin": False,
        "language": detect_system_language(),
        "theme": "auto",        # auto / light / dark / oled / nord / midnight / sepia / slate / forest / rose / ocean / ivory
        "acrylic": True,
        "acrylic_topbar": True,
        "acrylic_opacity": 80,  # 80% default opacity with 65% blur
        "acrylic_blur": 65,
        "animations": True,
        "open_dyslexic": False,
        "first_run_completed": False,
        "auto_update": True,
        "update_check_url": "https://raw.githubusercontent.com/Pinou007/AiVoice/main/version.json",
    },
    "workspace": {
        "base_dir": str(DEFAULT_WORKSPACE_BASE),
        "auto_create_session_dir": True,
        "current_dir": str(DEFAULT_WORKSPACE_BASE),
        "admin_mode": True,         # Auto-approve CLI commands (--dangerously-skip-permissions)
        "allow_programs": True,     # Allow opening apps & files on desktop
        "ask_confirmation": False,  # Prompt user before risky commands
    },
    "hotkey": {
        "combo": "²+f1",
        "mini_voice": "²+f2",       # Headless floating mini-mic mode
        "new_chat": "²+f3",
        "text_input": "²+f4",
        "stop_speaking": "²+f5",
        "mute_ai": "²+f6",
        "toggle_window": "ctrl+alt+w",
        "open_settings": "ctrl+alt+p",
        "clear_history": "ctrl+l",
        "push_to_talk": False,
    },
    "stt": {
        "engine": "google",     # google / vosk / whisper / windows_sapi
        "model": "small",       # tiny / base / small / medium / large-v3
        "language": detect_system_language(),
        "device": "auto",
        "mic_device": "",
        "silence_timeout_ms": 2600,
        "vad_enabled": True,
        "vad_threshold": 0.012,
        "auto_send_after_speech": True,
        "noise_reduction": True,
    },
    "tts": {
        "engine": "edge",       # edge / piper / sapi / windows_onecore / google
        "voice": "fr-FR-DeniseNeural" if detect_system_language() == "fr" else "en-US-AriaNeural",
        "rate": "+25%",
        "pitch": "+0Hz",
        "volume": 100,
        "output_device": "",
        "muted": False,
        "sound_effects": True,
    },
    "backend": {
        "active": "antigravity",
        "active_account": "",
        "auto_switch_on_credit_exhaustion": True,
        "streaming": True,
        "timeout_seconds": 60,
        "antigravity_model": "gemini-3.8-flash-low",
        "antigravity_effort": "low",
        "claude_model": "claude-haiku-4-5",
        "claude_effort": "low",
        "codex_model": "o4-mini",
        "codex_effort": "low",
        "ollama_model": "qwen2.5:7b",
    },
    "prompt": {
        "pre_prompt": DEFAULT_PRE_PROMPT,
        "enrich_system_context": True,
        "max_history_turns": 10,
    },
    "logging": {
        "enabled": True,
        "log_dir": str(LOGS_DIR),
        "log_actions": True,
    },
    "ui": {
        "popup_width": 1060,
        "popup_height": 720,
        "always_on_top": False,
        "show_waveform": True,
        "max_history_display": 12,
    },
}


class Config:
    """Singleton configuration manager."""

    _instance: "Config | None" = None
    _data: dict[str, Any]

    def __new__(cls) -> "Config":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._data = {}
            cls._instance._load()
        return cls._instance

    def get(self, *keys: str, default: Any = None) -> Any:
        node: Any = self._data
        for key in keys:
            if not isinstance(node, dict):
                return default
            node = node.get(key)
            if node is None:
                return default
        return node

    def set(self, *keys: str, value: Any) -> None:
        if not keys:
            return
        node = self._data
        for key in keys[:-1]:
            if key not in node or not isinstance(node[key], dict):
                node[key] = {}
            node = node[key]
        node[keys[-1]] = value
        self._save()

    def save(self) -> None:
        self._save()

    def all(self) -> dict[str, Any]:
        return copy.deepcopy(self._data)

    def reset_to_defaults(self) -> None:
        self._data = copy.deepcopy(DEFAULT_CONFIG)
        self._save()

    def _load(self) -> None:
        self._data = copy.deepcopy(DEFAULT_CONFIG)
        if CONFIG_FILE.exists():
            try:
                with open(CONFIG_FILE, "rb") as fh:
                    loaded = tomllib.load(fh)
                self._deep_merge(self._data, loaded)
                cur_pp = self._data.get("prompt", {}).get("pre_prompt", "")
                if (
                    cur_pp.strip().startswith("Tu es **AiVoice**, un assistant vocal rapide")
                    and "Regles strictes d'execution reelle" not in cur_pp
                ):
                    self._data["prompt"]["pre_prompt"] = DEFAULT_PRE_PROMPT
            except Exception as exc:
                print(f"[Config] Warning: could not parse {CONFIG_FILE}: {exc}")

    def _save(self) -> None:
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            with open(CONFIG_FILE, "wb") as fh:
                tomli_w.dump(self._data, fh)
        except Exception as exc:
            print(f"[Config] Warning: could not save {CONFIG_FILE}: {exc}")

    @staticmethod
    def _deep_merge(base: dict, override: dict) -> None:
        for k, v in override.items():
            if k in base and isinstance(base[k], dict) and isinstance(v, dict):
                Config._deep_merge(base[k], v)
            else:
                base[k] = v


config = Config()


def apply_startup_registration(enabled: bool) -> None:
    """Register or remove OS autostart entry for AiVoice (safe no-op during offscreen tests)."""
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return
    try:
        if sys.platform == "win32":
            import winreg

            key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
                if enabled:
                    if getattr(sys, "frozen", False):
                        cmd = f'"{Path(sys.executable).resolve()}"'
                    else:
                        main_py = (Path(__file__).resolve().parents[2] / "main.py").resolve()
                        pyw = Path(sys.executable).with_name("pythonw.exe")
                        runner = pyw if pyw.exists() else Path(sys.executable)
                        cmd = f'"{runner}" "{main_py}"'
                    winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
                else:
                    try:
                        winreg.DeleteValue(key, APP_NAME)
                    except FileNotFoundError:
                        pass
        elif sys.platform.startswith("linux"):
            desktop_dir = Path.home() / ".config" / "autostart"
            desktop_file = desktop_dir / "aivoice.desktop"
            if enabled:
                desktop_dir.mkdir(parents=True, exist_ok=True)
                exec_cmd = (
                    f'"{Path(sys.executable).resolve()}"'
                    if getattr(sys, "frozen", False)
                    else f'"{sys.executable}" "{(Path(__file__).resolve().parents[2] / "main.py").resolve()}"'
                )
                desktop_file.write_text(
                    "[Desktop Entry]\nType=Application\nName=AiVoice\nExec=" + exec_cmd + "\nX-GNOME-Autostart-enabled=true\n",
                    encoding="utf-8",
                )
            elif desktop_file.exists():
                desktop_file.unlink()
    except Exception as exc:
        print(f"[Startup] Warning: could not update autostart entry: {exc}")
