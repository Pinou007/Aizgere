"""
AiVoice — Internationalization (i18n) Manager

Loads translation JSON files from assets/lang/*.json.
Each file contains a `_meta` header (code, name, native_name, author, version)
and a `strings` dictionary. New languages can be added simply by dropping
a new `<code >.json` file into `assets/lang/`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def _get_lang_dir() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).parent.parent.parent))
    return base / "assets" / "lang"


class I18nManager:
    """Singleton translation manager."""

    def __init__(self) -> None:
        self._lang_dir = _get_lang_dir()
        self._languages: dict[str, dict[str, Any]] = {}
        self._current_code: str = "fr"
        self.reload()

    def reload(self) -> None:
        """Scan assets/lang/*.json and load all valid language files."""
        self._languages.clear()
        if not self._lang_dir.exists():
            return
        for path in sorted(self._lang_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                meta = data.get("_meta", {})
                strings = data.get("strings", {})
                code = str(meta.get("code") or path.stem).strip().lower()
                if code and isinstance(strings, dict):
                    self._languages[code] = {
                        "meta": meta,
                        "strings": strings,
                        "path": path,
                    }
            except Exception as e:
                print(f"[i18n] Failed to load {path.name}: {e}")

    def available_languages(self) -> list[dict[str, str]]:
        """Return list of available language metadata dicts."""
        result = []
        for code, entry in self._languages.items():
            meta = entry.get("meta", {})
            result.append({
                "code": code,
                "name": str(meta.get("name", code)),
                "native_name": str(meta.get("native_name", meta.get("name", code))),
                "author": str(meta.get("author", "")),
                "version": str(meta.get("version", "")),
            })
        return result

    def set_language(self, code: str) -> None:
        norm = (code or "fr").strip().lower()
        if norm in self._languages:
            self._current_code = norm
        elif "en" in self._languages:
            self._current_code = "en"

    @property
    def current_language(self) -> str:
        return self._current_code

    def t(self, key: str, **kwargs: Any) -> str:
        """Translate key using current language, falling back to English then key."""
        cur_strings = self._languages.get(self._current_code, {}).get("strings", {})
        en_strings = self._languages.get("en", {}).get("strings", {})
        text = cur_strings.get(key) or en_strings.get(key) or key
        if kwargs:
            try:
                return str(text).format(**kwargs)
            except Exception:
                return str(text)
        return str(text)


i18n = I18nManager()


def t(key: str, **kwargs: Any) -> str:
    return i18n.t(key, **kwargs)
