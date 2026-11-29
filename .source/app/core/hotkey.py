"""
AiVoice — Global Multi-Device Shortcut Manager

Supports:
- Keyboard keys including AZERTY ² (VK 222), `, F1..F12, modifiers
- Mouse buttons (Mouse4 / X1, Mouse5 / X2, Middle Click)
- Multi-device simultaneous combos stored in config.toml
"""

from __future__ import annotations

import threading
from typing import Callable, Optional, Set

from pynput import keyboard as pynput_keyboard
from pynput import mouse as pynput_mouse

from app.core.config import config


def _token_to_input(part: str) -> object:
    p = (part or "").strip().lower()
    mod_map = {
        "ctrl": pynput_keyboard.Key.ctrl,
        "control": pynput_keyboard.Key.ctrl,
        "alt": pynput_keyboard.Key.alt,
        "shift": pynput_keyboard.Key.shift,
        "cmd": pynput_keyboard.Key.cmd,
        "super": pynput_keyboard.Key.cmd,
        "win": pynput_keyboard.Key.cmd,
        "²": "KEY_SUPERSCRIPT_2",
        "`": "KEY_SUPERSCRIPT_2",
        "oem_7": "KEY_SUPERSCRIPT_2",
        "mouse4": "MOUSE_X1",
        "x1": "MOUSE_X1",
        "mouse5": "MOUSE_X2",
        "x2": "MOUSE_X2",
        "mouse3": "MOUSE_MIDDLE",
        "mouse_middle": "MOUSE_MIDDLE",
        "middle": "MOUSE_MIDDLE",
    }
    if p in mod_map:
        return mod_map[p]
    if len(p) == 1:
        return pynput_keyboard.KeyCode.from_char(p)
    try:
        return pynput_keyboard.Key[p]
    except KeyError:
        return pynput_keyboard.KeyCode.from_char(p)


class HotkeyManager:
    """Manages multiple configurable keyboard & mouse global hotkeys."""

    def __init__(self, on_trigger: Optional[Callable[[], None]] = None) -> None:
        self._callbacks: dict[str, Callable[[], None]] = {}
        if on_trigger is not None:
            self._callbacks["voice_input"] = on_trigger
        self._shortcuts: dict[str, Set] = {}
        self._kb_listener: Optional[pynput_keyboard.Listener] = None
        self._mouse_listener: Optional[pynput_mouse.Listener] = None
        self._current_inputs: Set = set()
        self._running = False
        self._lock = threading.Lock()

    def register_action(self, action_id: str, callback: Callable[[], None]) -> None:
        self._callbacks[action_id] = callback

    def _parse_combo(self, combo: str) -> Set:
        result: Set = set()
        for part in (combo or "").lower().split("+"):
            part = part.strip()
            if part:
                result.add(_token_to_input(part))
        return result

    def _normalize_key(self, key) -> object:
        try:
            if key in (pynput_keyboard.Key.ctrl_l, pynput_keyboard.Key.ctrl_r, pynput_keyboard.Key.ctrl):
                return pynput_keyboard.Key.ctrl
            if key in (
                pynput_keyboard.Key.alt_l,
                pynput_keyboard.Key.alt_r,
                pynput_keyboard.Key.alt,
                pynput_keyboard.Key.alt_gr,
            ):
                return pynput_keyboard.Key.alt
            if key in (pynput_keyboard.Key.shift_l, pynput_keyboard.Key.shift_r, pynput_keyboard.Key.shift):
                return pynput_keyboard.Key.shift
            vk = getattr(key, "vk", None)
            ch = getattr(key, "char", None)
            if vk in (222, 192) or ch in ("²", "`"):
                return "KEY_SUPERSCRIPT_2"
            if ch:
                return pynput_keyboard.KeyCode.from_char(ch.lower())
        except Exception:
            pass
        return key

    def _normalize_mouse_button(self, button) -> Optional[object]:
        if button == pynput_mouse.Button.middle:
            return "MOUSE_MIDDLE"
        x1 = getattr(pynput_mouse.Button, "x1", None)
        x2 = getattr(pynput_mouse.Button, "x2", None)
        if x1 is not None and button == x1:
            return "MOUSE_X1"
        if x2 is not None and button == x2:
            return "MOUSE_X2"
        return None

    def reload_shortcuts(self) -> None:
        mapping = {
            "voice_input": config.get("hotkey", "combo", default="²+f1"),
            "mini_voice": config.get("hotkey", "mini_voice", default="²+f2"),
            "new_chat": config.get("hotkey", "new_chat", default="²+f3"),
            "text_input": config.get("hotkey", "text_input", default="²+f4"),
            "stop_speaking": config.get("hotkey", "stop_speaking", default="²+f5"),
            "mute_ai": config.get("hotkey", "mute_ai", default="²+f6"),
            "toggle_window": config.get("hotkey", "toggle_window", default="ctrl+alt+w"),
            "open_settings": config.get("hotkey", "open_settings", default="ctrl+alt+p"),
            "toggle_fullscreen": config.get("hotkey", "toggle_fullscreen", default="f11"),
            "clear_history": config.get("hotkey", "clear_history", default="ctrl+l"),
        }
        with self._lock:
            self._shortcuts = {
                aid: self._parse_combo(combo)
                for aid, combo in mapping.items()
                if combo and combo.strip()
            }

    def _handle_press_token(self, token: object) -> None:
        if token is None:
            return
        triggered: Optional[Callable[[], None]] = None
        with self._lock:
            self._current_inputs.add(token)
            # Match longest combo first so ²+F1 beats shorter overlaps
            for aid, key_set in sorted(self._shortcuts.items(), key=lambda kv: len(kv[1]), reverse=True):
                if key_set and key_set.issubset(self._current_inputs):
                    cb = self._callbacks.get(aid)
                    if cb is not None:
                        self._current_inputs.clear()
                        triggered = cb
                        break
        if triggered is not None:
            try:
                triggered()
            except Exception as e:
                print(f"[Hotkey] Callback error: {e}")

    def _handle_release_token(self, token: object) -> None:
        if token is None:
            return
        with self._lock:
            self._current_inputs.discard(token)

    def start(self, combo: Optional[str] = None) -> None:
        if combo is not None:
            config.set("hotkey", "combo", value=combo)
        self.reload_shortcuts()
        self.stop()
        self._running = True
        self._current_inputs = set()

        def on_press(key) -> None:
            self._handle_press_token(self._normalize_key(key))

        def on_release(key) -> None:
            self._handle_release_token(self._normalize_key(key))

        def on_click(x, y, button, pressed: bool) -> None:
            tok = self._normalize_mouse_button(button)
            if tok is not None:
                if pressed:
                    self._handle_press_token(tok)
                else:
                    self._handle_release_token(tok)

        try:
            self._kb_listener = pynput_keyboard.Listener(on_press=on_press, on_release=on_release)
            self._kb_listener.daemon = True
            self._kb_listener.start()
        except Exception as e:
            print(f"[Hotkey] Keyboard listener error: {e}")

        try:
            self._mouse_listener = pynput_mouse.Listener(on_click=on_click)
            self._mouse_listener.daemon = True
            self._mouse_listener.start()
        except Exception as e:
            print(f"[Hotkey] Mouse listener error: {e}")

    def stop(self) -> None:
        self._running = False
        if self._kb_listener:
            try:
                self._kb_listener.stop()
            except Exception:
                pass
            self._kb_listener = None
        if self._mouse_listener:
            try:
                self._mouse_listener.stop()
            except Exception:
                pass
            self._mouse_listener = None

    def update_combo(self, new_combo: str) -> None:
        config.set("hotkey", "combo", value=new_combo)
        self.reload_shortcuts()
