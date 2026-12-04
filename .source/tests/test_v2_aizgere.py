"""Regression, showcase screenshot generation & feature verification for Aizgere v2.1.0."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PyQt6.QtWidgets import QMessageBox

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ROOT_DIR = Path(__file__).resolve().parents[2]
LANG_DIR = ROOT_DIR / ".source" / "assets" / "lang"
DOCS_IMG_DIR = ROOT_DIR / ".documentation" / "images"


def test_v2_aizgere_branding_defaults_and_legal_docs():
    from app.core.config import APP_NAME, APP_VERSION, DEFAULT_CONFIG

    assert APP_NAME == "Aizgere"
    assert APP_VERSION == "2.2.0"
    assert DEFAULT_CONFIG["general"]["start_minimized"] is True
    assert DEFAULT_CONFIG["ui"]["hud_screen"] == "primary"
    assert DEFAULT_CONFIG["ui"]["hud_position"] == "top_center"
    assert DEFAULT_CONFIG["ui"]["show_quota"] is True
    assert "open_history" in DEFAULT_CONFIG["hotkey"]
    assert "toggle_hud" in DEFAULT_CONFIG["hotkey"]
    assert "copy_last" in DEFAULT_CONFIG["hotkey"]

    terms = ROOT_DIR / ".documentation" / "CONDITIONS_UTILISATION_RGPD.md"
    assert terms.exists()
    content = terms.read_text(encoding="utf-8")
    assert "contact@pinou007.fr" in content
    assert "RGPD" in content
    assert "Pinou007" in content


def test_v2_all_44_languages_complete_with_zero_missing_keys():
    files = sorted(LANG_DIR.glob("*.json"))
    assert len(files) >= 44
    en_keys = set(json.loads((LANG_DIR / "en.json").read_text(encoding="utf-8"))["strings"].keys())
    for fp in files:
        data = json.loads(fp.read_text(encoding="utf-8"))
        strings = data.get("strings", {})
        missing = en_keys - set(strings.keys())
        assert not missing, f"{fp.name} missing keys: {sorted(missing)}"
        assert strings["app.name"] == "Aizgere"


def test_v2_paired_themes_and_aliases():
    from app.core.config import config
    from app.ui.theme import THEME_KEYS, get_palette, resolve_theme_name

    for pair in ("nord", "aurora", "ocean", "sepia", "slate", "forest", "lavender"):
        assert f"{pair}_light" in THEME_KEYS
        assert f"{pair}_dark" in THEME_KEYS
    assert "ultra_light" in THEME_KEYS and "ultra_dark" in THEME_KEYS

    old_theme = config.get("general", "theme")
    try:
        config.set("general", "theme", value="oled")
        assert resolve_theme_name() == "ultra_dark"
        for tk in THEME_KEYS:
            config.set("general", "theme", value=tk)
            pal = get_palette()
            assert pal and "accent" in pal and "bg_solid" in pal
    finally:
        if old_theme is not None:
            config.set("general", "theme", value=old_theme)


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
    lg.save_conversation_message("conv_1", "assistant", "Bonjour !", backend="antigravity", quota="73%")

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


def test_v2_onboarding_warnings_ui_toggles_hud_grid_and_showcase_renders(qtbot, monkeypatch):
    from app.core.accounts import account_manager
    from app.core import cli_auth
    from app.core.config import config
    from app.ui.popup import VoicePopup, _HoverIconBtn
    from app.ui.theme import apply_theme
    from app.ui.widgets import HudPositionGrid, ToggleSwitch

    keys = [
        ("general", "first_run_completed"),
        ("general", "acrylic"),
        ("general", "theme"),
        ("ui", "hud_position"),
    ]
    snap = {k: config.get(*k) for k in keys}
    try:
        DOCS_IMG_DIR.mkdir(parents=True, exist_ok=True)
        config.set("general", "first_run_completed", value=True)
        config.set("general", "acrylic", value=False)
        config.set("general", "theme", value="dark")
        apply_theme()

        win = VoicePopup()
        qtbot.addWidget(win)
        win.resize(920, 640)
        win.show()
        qtbot.wait(80)

        # No duplicate quota badge on top bar; single quota badge bottom-left beside gray-until-hover model box
        assert not hasattr(win, "_quota_top_lbl")
        assert win._cmb_quick_model.objectName() == "quick_model_cmb"
        assert isinstance(win._btn_new_chat, _HoverIconBtn)
        assert isinstance(win._btn_mute, _HoverIconBtn)
        assert isinstance(win._btn_settings, _HoverIconBtn)
        assert isinstance(win._btn_history, _HoverIconBtn)

        win._add_bubble("You", "Open Windows Calculator and check remaining quota.", is_user=True)
        win._add_bubble(
            "Aizgere",
            "[[speak]]Calculator is now open.[[/speak]]\n"
            "[[nospeak]]`Start-Process \"calc\"; Start-Sleep -Milliseconds 900`[[/nospeak]]",
            is_user=False,
        )
        qtbot.wait(90)
        win.grab().save(str(DOCS_IMG_DIR / "preview_chat_dark.png"))

        # Shake on mute + pulse on new chat
        win.toggle_mute()
        qtbot.wait(50)
        win.toggle_mute()

        # Onboarding Step 2 validation warning guard
        win.show_onboarding()
        qtbot.wait(120)
        ov = win._ensure_onboarding_view()
        ov._stack.setCurrentIndex(1)
        monkeypatch.setattr(cli_auth, "is_cli_installed", lambda b: False)
        monkeypatch.setattr(account_manager, "list_for_backend", lambda b: [])
        warn_calls = []
        monkeypatch.setattr(QMessageBox, "warning", lambda *a, **kw: (warn_calls.append(a[2]), QMessageBox.StandardButton.No)[1])
        ov._go_next()
        assert len(warn_calls) == 1
        assert ov._stack.currentIndex() == 1  # Blocked advancing without confirmation!

        # 9-position HUD placement check + Appearance & Interactive 3x3 Square HUD picker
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

        win.show_settings()
        sv = win._ensure_settings_view()
        toggles = sv.findChildren(ToggleSwitch)
        assert len(toggles) >= 10
        assert sv.findChild(HudPositionGrid) is not None

        sv.select_page_by_key("settings.tab.appearance")
        qtbot.wait(140)
        win.grab().save(str(DOCS_IMG_DIR / "preview_appearance_hud.png"))

        sv.select_page_by_key("settings.tab.sources")
        qtbot.wait(140)
        win.grab().save(str(DOCS_IMG_DIR / "preview_credits.png"))

        config.set("general", "theme", value="nord_light")
        apply_theme()
        win.refresh_ui()
        qtbot.wait(90)
        win.grab().save(str(DOCS_IMG_DIR / "preview_nord_light.png"))
    finally:
        for k, v in snap.items():
            if v is not None:
                config.set(*k, value=v)
        apply_theme()


def test_v2_2_quota_ring_theme_picker_stt_and_session_workspace(qtbot, tmp_path):
    import numpy as np
    from app.core.logger import conversation_logger
    from app.core.stt import AudioRecorder, preprocess_audio
    from app.ui.widgets import MorphBar, QuotaRingWidget, ThemePickerWidget

    ring = QuotaRingWidget()
    ring.set_quotas(86, 64, "Antigravity")
    assert "86% (7 jours)" in ring.toolTip()
    assert "64% (5 heures)" in ring.toolTip()

    picker = ThemePickerWidget()
    picker.set_theme("ocean_dark")
    assert picker.current_theme() == "ocean_dark"

    bar = MorphBar()
    f = tmp_path / "notes.txt"
    f.write_text("hello", encoding="utf-8")
    bar.add_image(str(f))
    assert len(bar._attached_images) == 1
    assert "fichier" in bar._img_chip.text()

    # Vectorized preprocess_audio keeps speech energy without 12x noise spike
    t_arr = np.linspace(0, 0.5, 8000, dtype=np.float32)
    sine = 0.05 * np.sin(2 * np.pi * 440 * t_arr)
    cleaned = preprocess_audio(sine, src_rate=16000, target_rate=16000)
    assert cleaned.shape == sine.shape
    assert float(np.max(np.abs(cleaned))) <= 0.91

    rec = AudioRecorder()
    assert rec.PRE_ROLL_FRAMES == 14
    assert rec.HANGOVER_FRAMES == 6

    cid = "test_v22_ws_conv"
    ws = str(tmp_path / "Session_test")
    conversation_logger.save_conversation_message(cid, "user", "Bonjour", backend="antigravity", workspace_dir=ws)
    loaded = conversation_logger.load_conversation(cid)
    assert loaded is not None
    assert loaded.get("workspace_dir") == ws
    conversation_logger.delete_conversation(cid)


def test_v2_2_1_pill_double_click_tts_clean_and_terms_44(qtbot):
    from app.core.tts import clean_markdown_for_speech
    from app.ui.widgets import MiniVoicePill

    pill = MiniVoicePill()
    opened = []
    pill.open_main_requested.connect(lambda: opened.append(True))
    qtbot.mouseDClick(pill, __import__("PyQt6.QtCore").QtCore.Qt.MouseButton.LeftButton)
    assert opened == [True]
    assert hasattr(pill, "_watchdog_timer")

    spoken = clean_markdown_for_speech("[[speak]]Bonjour ![[/speak]] [[nospeak]]https://example.com/secret[[/nospeak]]")
    assert spoken == "Bonjour !"

    terms_data = json.loads((ROOT_DIR / ".source" / "assets" / "terms_i18n.json").read_text(encoding="utf-8"))
    assert len(terms_data) >= 44
    assert "fr" in terms_data and "en" in terms_data
    assert (ROOT_DIR / "index.html").exists()
    assert (ROOT_DIR / "CNAME").exists()
    assert (ROOT_DIR / "404.html").exists()
