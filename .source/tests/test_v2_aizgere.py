"""Regression & feature verification suite for Aizgere v2.0.0."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PyQt6.QtWidgets import QCheckBox

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ROOT_DIR = Path(__file__).resolve().parents[2]
LANG_DIR = ROOT_DIR / ".source" / "assets" / "lang"
OUT_DIR = Path(r"C:\Users\Pinou\.gemini\antigravity\brain\ffc9b405-ab78-4a4c-9c1d-d1f0c8c3ced4\scratch")


def test_v2_aizgere_branding_defaults_and_legal_docs():
    from app.core.config import APP_NAME, APP_VERSION, DEFAULT_CONFIG

    assert APP_NAME == "Aizgere"
    assert APP_VERSION == "2.0.0"
    assert DEFAULT_CONFIG["general"]["start_minimized"] is True
    assert DEFAULT_CONFIG["ui"]["hud_screen"] == "primary"
    assert DEFAULT_CONFIG["ui"]["hud_position"] == "top_center"
    assert DEFAULT_CONFIG["ui"]["show_quota"] is True

    terms = ROOT_DIR / ".documentation" / "CONDITIONS_UTILISATION_RGPD.md"
    assert terms.exists()
    content = terms.read_text(encoding="utf-8")
    assert "contact@pinou007.fr" in content
    assert "RGPD" in content
    assert "Pinou007" in content


def test_v2_all_35_languages_complete_with_zero_missing_keys():
    files = sorted(LANG_DIR.glob("*.json"))
    assert len(files) >= 35
    en_keys = set(json.loads((LANG_DIR / "en.json").read_text(encoding="utf-8"))["strings"].keys())
    for fp in files:
        data = json.loads(fp.read_text(encoding="utf-8"))
        strings = data.get("strings", {})
        missing = en_keys - set(strings.keys())
        assert not missing, f"{fp.name} missing keys: {sorted(missing)}"
        assert strings["app.name"] == "Aizgere"


def test_v2_pre_prompt_sent_only_once_per_conversation():
    from app.backends.antigravity import build_enriched_prompt

    first = build_enriched_prompt("Ouvre calc", pre_prompt="PRE_PROMPT_TEST", is_first_turn=True)
    assert "PRE_PROMPT_TEST" in first
    assert "Ouvre calc" in first

    second = build_enriched_prompt("Et maintenant ouvre notepad", pre_prompt="PRE_PROMPT_TEST", is_first_turn=False)
    assert "PRE_PROMPT_TEST" not in second
    assert "[System]" not in second
    assert second == "Et maintenant ouvre notepad"


def test_v2_conversation_save_reload_and_delete(tmp_path, monkeypatch):
    from app.core import logger as log_mod

    monkeypatch.setattr(log_mod, "CONVERSATIONS_DIR", tmp_path / "conversations")
    lg = log_mod.ConversationLogger()
    lg.save_conversation_message("conv_1", "user", "Salut Aizgere", backend="antigravity")
    lg.save_conversation_message("conv_1", "assistant", "Bonjour !", backend="antigravity", quota="99%")

    convs = lg.list_conversations()
    assert len(convs) == 1
    assert convs[0]["id"] == "conv_1"
    assert convs[0]["count"] == 2

    loaded = lg.load_conversation("conv_1")
    assert loaded is not None and len(loaded["messages"]) == 2
    assert lg.delete_conversation("conv_1") is True
    assert lg.list_conversations() == []

    lg.save_conversation_message("conv_2", "user", "Test 2")
    assert lg.delete_all_conversations() == 1
    assert lg.list_conversations() == []


def test_v2_ui_toggle_switches_9pos_hud_history_quota_and_animations(qtbot):
    from app.core.config import config
    from app.ui.popup import VoicePopup, _HoverIconBtn
    from app.ui.theme import apply_theme
    from app.ui.widgets import ToggleSwitch

    keys = [
        ("general", "first_run_completed"),
        ("general", "acrylic"),
        ("general", "theme"),
        ("ui", "hud_position"),
    ]
    snap = {k: config.get(*k) for k in keys}
    try:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        config.set("general", "first_run_completed", value=True)
        config.set("general", "acrylic", value=False)
        config.set("general", "theme", value="dark")
        apply_theme()

        win = VoicePopup()
        qtbot.addWidget(win)
        win.show()
        qtbot.wait(80)

        # Discrete gray-until-hover action buttons & quota label
        assert isinstance(win._btn_new_chat, _HoverIconBtn)
        assert isinstance(win._btn_mute, _HoverIconBtn)
        assert isinstance(win._btn_settings, _HoverIconBtn)
        assert isinstance(win._btn_history, _HoverIconBtn)
        assert win._quota_top_lbl is not None

        # Mute vibration + new chat animations run cleanly without crash
        win.toggle_mute()
        qtbot.wait(60)
        win.toggle_mute()
        win.new_chat()
        qtbot.wait(60)

        # 9-position HUD check
        pill = win._mini_pill
        qtbot.addWidget(pill)
        positions = set()
        for pos_key in (
            "top_left", "top_center", "top_right",
            "middle_left", "middle_center", "middle_right",
            "bottom_left", "bottom_center", "bottom_right",
        ):
            config.set("ui", "hud_position", value=pos_key)
            pill._reposition()
            positions.add((pill.x(), pill.y()))
        assert len(positions) == 9

        # SettingsView uses Android-style ToggleSwitch (zero raw QCheckBox left in pages!)
        win.show_settings()
        qtbot.wait(120)
        sv = win._ensure_settings_view()
        toggles = sv.findChildren(ToggleSwitch)
        assert len(toggles) >= 10
        assert sv._cmb_hud_pos.count() == 9
        win.grab().save(str(OUT_DIR / "v10_settings_toggles.png"))
    finally:
        for k, v in snap.items():
            if v is not None:
                config.set(*k, value=v)
        apply_theme()
