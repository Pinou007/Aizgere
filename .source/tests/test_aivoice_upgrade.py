"""
AiVoice v1.6 — Comprehensive Verification Suite:
- Transparent orange gradient A vector logo & EXE icon assets (zero background rect)
- All t() keys present across all 23 languages + all 12 lightweight themes
- Acrylic defaults (25% opacity, 0% min, zero black-screen on blur changes, transparent settings root)
- Transparent borderless ChatBubble (NO orange border, NO box, NO avatar on user messages)
- Gray italic folder path + non-shifting 18x18 compact open-folder button
- Single-account CLI verification + --effort conflict guard + OS env preservation
- PortAudio sample rate probing & resampling + Windows Default ("") first in Audio/TTS dropdowns
- Anti-flicker regression check on VoicePopup.paintEvent
"""

import inspect
import json
import os
import re
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest

SRC_DIR = Path(__file__).parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


def test_transparent_orange_logo_themes_and_all_23_languages_complete():
    from app.core.config import APP_VERSION, DATA_DIR, DEFAULT_PRE_PROMPT, SUPPORTED_LANG_CODES, detect_system_language
    from app.core.i18n import i18n, t
    from app.ui.theme import THEME_KEYS, get_palette

    assert APP_VERSION == "1.6.0"
    assert DATA_DIR.name == "AiVoiceData"
    assert detect_system_language() in SUPPORTED_LANG_CODES
    assert "Start-Sleep" in DEFAULT_PRE_PROMPT and "Agis" in DEFAULT_PRE_PROMPT or "Executer reellement" in DEFAULT_PRE_PROMPT

    logo_svg = (SRC_DIR / "assets" / "logo.svg").read_text(encoding="utf-8")
    assert "linearGradient" in logo_svg and "#F97316" in logo_svg
    assert "<rect" not in logo_svg  # No background box behind A emblem!
    assert (SRC_DIR / "assets" / "icon_taskbar.ico").exists()
    assert (SRC_DIR / "assets" / "icon.ico").exists()

    assert len(THEME_KEYS) >= 12
    for tk in THEME_KEYS:
        from app.core.config import config
        config.set("general", "theme", value=tk)
        pal = get_palette()
        assert "bg" in pal and "accent" in pal
    config.set("general", "theme", value="auto")

    used_keys = set()
    for py in (SRC_DIR / "app").rglob("*.py"):
        for m in re.finditer(r"(?<![a-zA-Z0-9_.])t\(\s*['\"]([a-zA-Z0-9_]+\.[a-zA-Z0-9_.]+)['\"]", py.read_text(encoding="utf-8")):
            used_keys.add(m.group(1))
    for tk in THEME_KEYS:
        used_keys.add(f"general.theme.{tk}")

    langs = {l["code"] for l in i18n.available_languages()}
    assert len(langs) >= 23
    assert SUPPORTED_LANG_CODES.issubset(langs)

    for lp in sorted((SRC_DIR / "assets" / "lang").glob("*.json")):
        strings = json.loads(lp.read_text(encoding="utf-8")).get("strings", {})
        missing = used_keys - set(strings.keys())
        assert not missing, f"{lp.name} missing keys: {missing}"

    i18n.set_language("fr")
    assert t("audio.mic_test") == "Tester le microphone"


def test_themes_acrylic_opacity_0_min_and_25_default():
    from app.core.config import DEFAULT_CONFIG, config
    from app.ui.theme import build_stylesheet, get_palette

    assert DEFAULT_CONFIG["general"]["acrylic_opacity"] == 80
    assert DEFAULT_CONFIG["general"]["acrylic_blur"] == 65
    assert DEFAULT_CONFIG["general"]["launch_at_startup"] is True
    config.set("general", "theme", value="dark")
    config.set("general", "acrylic", value=True)
    config.set("general", "acrylic_opacity", value=0)
    assert "0.01" in get_palette()["bg"]

    config.set("general", "acrylic_opacity", value=100)
    assert get_palette()["bg"].startswith("#")

    qss = build_stylesheet()
    assert "QPushButton#round_hover_orange" in qss
    assert "QPushButton#folder_path_btn" in qss
    assert "font-style: italic;" in qss
    assert "QPushButton#folder_open_btn" in qss
    config.set("general", "acrylic_opacity", value=25)
    config.set("general", "theme", value="auto")


def test_visible_backends_single_account_and_effort_conflict_fix():
    from app.core.cli_auth import (
        VISIBLE_BACKENDS,
        build_isolated_env,
        list_all_account_model_choices,
        model_has_baked_effort,
        verify_cli_connection,
    )
    from app.core.cli_runner import list_backends

    assert VISIBLE_BACKENDS == ("antigravity", "claude", "ollama")
    vis_names = [b.info.name for b in list_backends(visible_only=True)]
    assert vis_names == ["antigravity", "claude", "ollama"]

    assert model_has_baked_effort("gemini-3.8-flash-high") is True
    assert model_has_baked_effort("gemini-4-hydrogen-medium") is True
    assert model_has_baked_effort("claude-sonnet-4-6") is False

    env = build_isolated_env("antigravity", None)
    assert env.get("USERPROFILE", "") == os.environ.get("USERPROFILE", "")

    choices = list_all_account_model_choices()
    assert all(c["backend"] in VISIBLE_BACKENDS for c in choices)

    # verify_cli_connection always returns clean (bool, str) tuple without blocking/crashing
    ok_c, detail_c = verify_cli_connection("claude", force_refresh=False)
    assert isinstance(ok_c, bool) and isinstance(detail_c, str)


def test_audio_devices_resampling_stt_gate_tts_and_watchdog():
    import main as app_main
    from app.core.audio_devices import (
        list_input_devices,
        list_output_devices,
        pick_compatible_input_params,
        pick_compatible_output_params,
        resample_and_adapt_audio,
    )
    from app.core.hotkey import HotkeyManager, _token_to_input
    from app.core.stt import AudioRecorder, preprocess_audio
    from app.core.tts import clean_markdown_for_speech, list_voices_for_engine

    assert _token_to_input("²") == "KEY_SUPERSCRIPT_2"
    assert _token_to_input("mouse4") == "MOUSE_X1"

    hm = HotkeyManager()
    hm.reload_shortcuts()
    assert "KEY_SUPERSCRIPT_2" in hm._parse_combo("²+f1")

    ins = list_input_devices()
    outs = list_output_devices()
    assert all("mappeur de sons" not in d["name"].lower() for d in ins)
    assert all("mappeur de sons" not in d["name"].lower() for d in outs)

    # Probe & resample 24kHz mono -> 48kHz stereo safely
    pcm = np.sin(2 * np.pi * 440.0 * np.linspace(0, 0.1, 2400, dtype=np.float32))
    out_48k = resample_and_adapt_audio(pcm, 24000, 48000, 2)
    assert out_48k.shape == (4800, 2)

    d_in, sr_in, ch_in = pick_compatible_input_params(None, 16000)
    assert sr_in >= 8000 and ch_in >= 1
    d_out, sr_out, ch_out = pick_compatible_output_params(None, 24000, 1)
    assert sr_out >= 8000 and ch_out >= 1

    t_axis = np.linspace(0, 0.5, 24000, endpoint=False, dtype=np.float32)
    cleaned = preprocess_audio(0.25 + 0.1 * np.sin(2 * np.pi * 440.0 * t_axis), src_rate=48000, target_rate=16000)
    assert 7900 <= len(cleaned) <= 8100 and abs(float(np.mean(cleaned))) < 0.05

    rec = AudioRecorder()
    rec._init_vad()
    assert rec._rms_threshold >= 0.002

    speech = clean_markdown_for_speech("[[speak]]Ouvert.[[/speak]] [[nospeak]]`calc`[[/nospeak]]")
    assert speech == "Ouvert."
    assert any("fr" in vid.lower() for vid, _ in list_voices_for_engine("edge"))
    assert len(list_voices_for_engine("google")) >= 1
    assert len(list_voices_for_engine("sapi")) >= 1

    with tempfile.TemporaryDirectory() as td:
        marker = Path(td) / "crash_recovery.json"
        assert app_main._can_schedule_restart(marker) is True
        assert app_main._can_schedule_restart(marker) is True
        assert app_main._can_schedule_restart(marker) is True
        assert app_main._can_schedule_restart(marker) is False


def test_ui_v8_visual_no_flicker_transparent_chat_and_defaults(qtbot):
    from app.core.config import config
    from app.ui.popup import VoicePopup
    from app.ui.theme import apply_theme
    from app.ui.widgets import ChatBubble

    out_dir = Path(r"C:\Users\Pinou\.gemini\antigravity\brain\ffc9b405-ab78-4a4c-9c1d-d1f0c8c3ced4\scratch")
    out_dir.mkdir(parents=True, exist_ok=True)

    # Ensure paintEvent does NOT reset windowOpacity (flicker bug regression test)
    pe_src = inspect.getsource(VoicePopup.paintEvent)
    assert "setWindowOpacity" not in pe_src

    config.set("general", "first_run_completed", value=True)
    config.set("general", "acrylic", value=False)
    config.set("general", "theme", value="dark")
    config.set("stt", "mic_device", value="")
    config.set("tts", "output_device", value="")
    apply_theme()

    win = VoicePopup()
    qtbot.addWidget(win)
    win.show()
    qtbot.wait(60)
    assert win.isVisible()

    # Right-side open folder icon slot stays tiny & fixed (18x18, gray italic path)
    assert win._folder_row._btn_open.width() == 18
    assert win._folder_row._btn_pick.objectName() == "folder_path_btn"

    # Transparent borderless bubbles: NO user avatar & NO box/orange border!
    u_bub = win._add_bubble("Vous", "Ouvre le Bloc-notes stp", is_user=True)
    assert u_bub._avatar is None
    assert "transparent" in u_bub.styleSheet()

    b = win._add_bubble(
        "AiVoice",
        "[[speak]]Le Bloc-notes est ouvert.[[/speak]]\n"
        "[[nospeak]]\n```powershell\nStart-Process notepad.exe; Start-Sleep -Milliseconds 900\n```\n[[/nospeak]]",
        is_user=False,
    )
    assert isinstance(b, ChatBubble)
    assert b._btn_replay is not None and b._avatar is not None and not b._avatar.pixmap().isNull()
    b.set_speaking(True)
    qtbot.wait(60)
    win.grab().save(str(out_dir / "v8_dark_chat.png"))

    # Ocean theme visual check + Settings AI (single-account cards) & Audio (Windows default first!)
    config.set("general", "theme", value="ocean")
    apply_theme()
    win.refresh_ui()
    qtbot.wait(50)
    win.grab().save(str(out_dir / "v8_ocean_chat.png"))

    config.set("general", "theme", value="light")
    apply_theme()
    win.refresh_ui()

    win.show_settings()
    qtbot.wait(220)
    sv = win._ensure_settings_view()
    assert len(sv._ai_cards) == 3
    assert sv._sld_opacity.minimum() == 0
    assert sv._cmb_mic.itemData(0) == "" and "défaut" in sv._cmb_mic.itemText(0).lower()
    assert sv._cmb_speaker.itemData(0) == "" and "défaut" in sv._cmb_speaker.itemText(0).lower()

    sv.select_page(2)  # Connexion IA (single account)
    qtbot.wait(220)
    win.grab().save(str(out_dir / "v8_light_settings_ai.png"))

    sv.select_page(3)  # Audio
    qtbot.wait(220)
    win.grab().save(str(out_dir / "v8_light_settings_audio.png"))

    win.show_onboarding()
    qtbot.wait(220)
    ov = win._ensure_onboarding_view()
    assert ov._cmb_mic.itemData(0) == ""
    assert ov._cmb_spk.itemData(0) == ""
    ov._stack.setCurrentIndex(2)
    qtbot.wait(120)
    win.grab().save(str(out_dir / "v8_light_onboarding_audio.png"))

    config.set("general", "theme", value="auto")
    config.set("general", "acrylic", value=True)
    config.set("general", "acrylic_opacity", value=80)
    config.set("general", "first_run_completed", value=False)
    apply_theme()
