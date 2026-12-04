"""Comprehensive regression and visual verification suite for AiVoice v1.6.0."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from PyQt6.QtCore import Qt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

OUT_DIR = Path(r"C:\Users\Pinou\.gemini\antigravity\brain\ffc9b405-ab78-4a4c-9c1d-d1f0c8c3ced4\scratch")


def test_v9_config_defaults_and_startup_registration(monkeypatch):
    import winreg
    from app.core.config import DEFAULT_CONFIG, apply_startup_registration

    assert DEFAULT_CONFIG["general"]["acrylic_opacity"] == 80
    assert DEFAULT_CONFIG["general"]["acrylic_blur"] == 65
    assert DEFAULT_CONFIG["general"]["launch_at_startup"] is True
    assert DEFAULT_CONFIG["backend"]["ollama_model"] == "qwen2.5:7b"

    recorded = {}

    class DummyKey:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    monkeypatch.setattr(winreg, "OpenKey", lambda root, subkey, reserved=0, access=0: DummyKey())
    monkeypatch.setattr(winreg, "SetValueEx", lambda key, name, reserved, typ, val: recorded.update({name: val}))
    monkeypatch.setattr(winreg, "DeleteValue", lambda key, name: recorded.pop(name, None))

    apply_startup_registration(True)
    assert "Aizgere" in recorded and len(recorded["Aizgere"]) > 0

    apply_startup_registration(False)
    assert "Aizgere" not in recorded


def test_v9_accounts_save_and_ollama_tools(tmp_path, monkeypatch):
    from app.core import accounts as acc_mod
    from app.core.cli_auth import OLLAMA_8GB_MODELS, VISIBLE_BACKENDS
    from app.backends.ollama import _OLLAMA_TOOLS, _execute_local_tool

    assert VISIBLE_BACKENDS == ("antigravity", "claude")
    assert any(mid == "qwen2.5:7b" for mid, _ in OLLAMA_8GB_MODELS)

    # Verify AccountManager.save() writes cleanly to isolated temp storage
    temp_index = tmp_path / "profiles" / "accounts.json"
    monkeypatch.setattr(acc_mod, "PROFILES_INDEX", temp_index)
    mgr = acc_mod.AccountManager()
    assert callable(getattr(mgr, "save", None))
    prof = acc_mod.AccountProfile(id="test_1", name="Local Qwen", backend="ollama", email="")
    mgr.add(prof)
    mgr.save()
    assert temp_index.exists()
    reloaded = acc_mod.AccountManager()
    assert reloaded.get("test_1") is not None
    assert reloaded.get("test_1").backend == "ollama"

    # Verify Ollama native tool definitions & sandboxed path containment
    tool_names = {t["function"]["name"] for t in _OLLAMA_TOOLS}
    assert {"open_app_or_url", "run_shell", "list_files", "read_text_file", "write_text_file"} <= tool_names

    status_w, _ = _execute_local_tool(
        "write_text_file", {"path": "note.txt", "content": "bonjour-v9"}, cwd=tmp_path
    )
    assert "erreur" not in status_w.lower()
    assert (tmp_path / "note.txt").read_text(encoding="utf-8") == "bonjour-v9"

    _, read_out = _execute_local_tool("read_text_file", {"path": "note.txt"}, cwd=tmp_path)
    assert "bonjour-v9" in read_out

    _, list_out = _execute_local_tool("list_files", {"path": "."}, cwd=tmp_path)
    assert "note.txt" in list_out

    # Path traversal outside workspace cwd must be rejected when admin_mode is disabled
    from app.core.config import config

    old_admin = config.get("workspace", "admin_mode")
    try:
        config.set("workspace", "admin_mode", value=False)
        status_esc, msg_esc = _execute_local_tool(
            "write_text_file", {"path": "../outside_escape.txt", "content": "nope"}, cwd=tmp_path
        )
        assert any(tok in (status_esc + " " + msg_esc).lower() for tok in ("refus", "hors", "erreur", "interdit"))
        assert not (tmp_path.parent / "outside_escape.txt").exists()
    finally:
        if old_admin is not None:
            config.set("workspace", "admin_mode", value=old_admin)


def test_v9_tts_repeated_multi_loop_engines(monkeypatch):
    from app.core import tts as tts_mod
    from app.core.config import config

    assert [vid for vid, _ in tts_mod.list_voices_for_engine("edge")]
    assert [vid for vid, _ in tts_mod.list_voices_for_engine("sapi")]
    assert [vid for vid, _ in tts_mod.list_voices_for_engine("google")]

    calls = []
    errors = []

    async def fake_edge(self, text):
        await asyncio.sleep(0.01)
        calls.append(("edge", id(asyncio.get_running_loop())))

    def fake_sapi(self, text):
        calls.append(("sapi", 0))

    def fake_google(self, text):
        calls.append(("google", 0))

    monkeypatch.setattr(tts_mod.TTSPlayer, "_speak_edge_async", fake_edge)
    monkeypatch.setattr(tts_mod.TTSPlayer, "_speak_sapi_sync", fake_sapi)
    monkeypatch.setattr(tts_mod.TTSPlayer, "_speak_google_sync", fake_google)

    old_engine = config.get("tts", "engine")
    old_enabled = config.get("tts", "muted")
    try:
        config.set("tts", "muted", value=False)
        player = tts_mod.TTSPlayer()
        player.on_error = lambda msg: errors.append(msg)

        for eng in ("edge", "sapi", "google", "edge"):
            config.set("tts", "engine", value=eng)
            loop = asyncio.new_event_loop()
            try:
                loop.run_until_complete(player.speak_test("Test vocal répété."))
            finally:
                loop.close()

        assert errors == [], f"Unexpected TTS errors across repeated clicks: {errors}"
        assert [c[0] for c in calls] == ["edge", "sapi", "google", "edge"]
        edge_loops = [lid for eng, lid in calls if eng == "edge"]
        assert len(edge_loops) == 2 and edge_loops[0] != edge_loops[1]
    finally:
        if old_engine is not None:
            config.set("tts", "engine", value=old_engine)
        if old_enabled is not None:
            config.set("tts", "muted", value=old_enabled)


def test_v9_theme_subpanel_hud_chat_onboarding_and_responsive_settings(qtbot, monkeypatch):
    from app.core.config import config
    from app.ui import widgets as widgets_mod
    from app.ui.popup import VoicePopup
    from app.ui.theme import apply_theme, build_stylesheet, get_palette
    from app.ui.widgets import InlineAIProviderCard, MorphBar, _format_bubble_html

    qss = build_stylesheet()
    assert "#subpanel" in qss

    pal = get_palette()
    html = _format_bubble_html(
        "[[speak]]Calculatrice lancée.[[/speak]]\n[[nospeak]]`calc.exe`[[/nospeak]]", pal
    )
    # Chat spans / inline code should stay transparent without dark/orange opaque pill boxes
    assert "background-color:#" not in html.replace(" ", "")

    keys_to_restore = [
        ("general", "first_run_completed"),
        ("general", "acrylic"),
        ("general", "theme"),
        ("general", "acrylic_opacity"),
        ("stt", "mic_device"),
        ("tts", "output_device"),
        ("tts", "engine"),
    ]
    snapshot = {k: config.get(*k) for k in keys_to_restore}

    try:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        config.set("general", "first_run_completed", value=True)
        config.set("general", "acrylic", value=False)
        config.set("general", "theme", value="dark")
        config.set("stt", "mic_device", value="")
        config.set("tts", "output_device", value="")
        apply_theme()

        win = VoicePopup()
        qtbot.addWidget(win)
        win.resize(860, 620)
        win.show()
        qtbot.wait(90)

        # 1. Full-width MorphBar input box
        morph = win.findChild(MorphBar)
        assert morph is not None
        assert morph.width() >= win.width() - 90

        win._add_bubble("Vous", "Ouvre la calculatrice et vérifie l'heure", is_user=True)
        win._add_bubble(
            "AiVoice",
            "[[speak]]Calculatrice ouverte ![[/speak]]\n"
            "[[nospeak]]Action exécutée : `calc.exe` (Windows 11)[[/nospeak]]",
            is_user=False,
        )
        qtbot.wait(90)
        win.grab().save(str(OUT_DIR / "v9_chat_wide.png"))

        # 2. MiniVoicePill HUD: non-focus-stealing, topmost flag, double-clickable, transcript + AI text
        pill = win._mini_pill
        qtbot.addWidget(pill)
        assert bool(pill.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus)
        assert bool(pill.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        assert pill.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

        pill.set_state("listening")
        pill.push_level(0.78)
        pill.set_transcript("Ouvre la calculatrice Windows")
        pill.show()
        qtbot.wait(140)
        pill.grab().save(str(OUT_DIR / "v9_mini_pill.png"))

        pill.set_state("speaking")
        pill.set_ai_text("C'est fait, la calculatrice est ouverte.")
        qtbot.wait(140)
        pill.grab().save(str(OUT_DIR / "v9_mini_pill_ai.png"))
        pill.hide()

        # 3. Onboarding Step 2: 3 providers + non-blocking CLI login
        win.show_onboarding()
        qtbot.wait(160)
        ov = win._ensure_onboarding_view()
        ov._stack.setCurrentIndex(1)
        qtbot.wait(120)
        cards = ov.findChildren(InlineAIProviderCard)
        assert len(cards) == 2

        agy_card = next(c for c in cards if c._bname == "antigravity")
        monkeypatch.setattr(widgets_mod, "launch_cli_login", lambda b: (True, ""))
        agy_card._toggle_connect_panel()
        agy_card._on_open_login_clicked()
        qtbot.wait(60)
        assert "Ouverture de" not in agy_card._connect_status.text()
        assert agy_card._connect_spinner.isHidden()
        win.grab().save(str(OUT_DIR / "v9_onboarding_ai.png"))

        # 4. Responsive SettingsView at very narrow width (440x620) & 3 TTS engines only
        win.show_settings()
        win.resize(440, 620)
        qtbot.wait(160)
        sv = win._ensure_settings_view()
        assert sv._compact_mode is True
        assert sv._sidebar.width() <= 150
        assert len(sv._ai_cards) == 2

        engines = [sv._cmb_tts_engine.itemData(i) for i in range(sv._cmb_tts_engine.count())]
        assert engines == ["edge", "sapi", "google"]

        sv.select_page_by_key("settings.tab.general")
        qtbot.wait(110)
        win.grab().save(str(OUT_DIR / "v9_settings_general_compact.png"))

        sv.select_page_by_key("settings.tab.ai")
        qtbot.wait(110)
        win.grab().save(str(OUT_DIR / "v9_settings_compact.png"))
    finally:
        for keys, val in snapshot.items():
            if val is not None:
                config.set(*keys, value=val)
        apply_theme()
