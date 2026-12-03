"""
AiVoice — Application Entry Point (Ultra-Fast Startup + Crash-Proof Watchdog & Recovery)

- faulthandler + global sys.excepthook + threading.excepthook + Qt message hook
- Automatic 3-second delayed crash recovery restart ("Désolé, le programme a crashé...")
- Optional Windows UAC Administrator elevation when `general.run_as_admin` is enabled
- Windows AppUserModelID + multi-size orange icon_taskbar.ico
"""

from __future__ import annotations

import asyncio
import faulthandler
import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

if sys.platform == "win32":
    import ctypes
    if os.getenv("VOICEAGENT_DEBUG") != "1" and os.getenv("AIVOICE_DEBUG") != "1":
        try:
            ctypes.windll.kernel32.FreeConsole()
        except Exception:
            pass

os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
os.environ.setdefault("QT_AUTO_SCREEN_SCALE_FACTOR", "1")

_SRC_DIR = Path(__file__).parent
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from PyQt6.QtCore import QTimer, qInstallMessageHandler
from PyQt6.QtGui import QIcon
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

_CLEAN_EXIT = False
_RESTART_SCHEDULED = False


def _can_schedule_restart(marker_path: Path) -> bool:
    """Allow automatic crash restart unless >= 3 crashes happened inside 30s."""
    now = time.time()
    recent: list[float] = []
    try:
        if marker_path.exists():
            data = json.loads(marker_path.read_text(encoding="utf-8", errors="ignore"))
            recent = [float(x) for x in data.get("timestamps", []) if now - float(x) < 30.0]
    except Exception:
        recent = []
    if len(recent) >= 3:
        return False
    recent.append(now)
    try:
        marker_path.parent.mkdir(parents=True, exist_ok=True)
        marker_path.write_text(json.dumps({"timestamps": recent}), encoding="utf-8")
    except Exception:
        pass
    return True


def schedule_crash_restart(reason: str = "") -> None:
    """Wait ~3 seconds and automatically relaunch AiVoice after an unexpected crash."""
    global _RESTART_SCHEDULED
    if _RESTART_SCHEDULED or _CLEAN_EXIT or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return
    _RESTART_SCHEDULED = True

    from app.core.config import LOGS_DIR
    from app.core.logger import conversation_logger

    marker = LOGS_DIR / "crash_recovery.json"
    if not _can_schedule_restart(marker):
        conversation_logger.log_event("WATCHDOG", "Crash restart throttled (too many rapid restarts)", reason, level="ERROR")
        return

    conversation_logger.log_event("WATCHDOG", "Scheduling auto-restart in 3s after crash", reason, level="ERROR")
    try:
        args = [a for a in sys.argv[1:] if a != "--recovered-from-crash"] + ["--recovered-from-crash"]
        if sys.platform == "win32":
            if getattr(sys, "frozen", False):
                target_cmd = f'"{sys.executable}" ' + " ".join(f'"{a}"' for a in args)
            else:
                target_cmd = f'"{sys.executable}" "{Path(__file__).resolve()}" ' + " ".join(f'"{a}"' for a in args)
            subprocess.Popen(
                ["cmd", "/c", f"timeout /t 3 /nobreak >nul & start \"\" {target_cmd}"],
                creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0,
            )
        else:
            cmd = [sys.executable] + ([] if getattr(sys, "frozen", False) else [str(Path(__file__).resolve())]) + args
            subprocess.Popen(
                ["bash", "-c", f"sleep 3 && {' '.join(cmd)}"],
                start_new_session=True,
            )
    except Exception as e:
        conversation_logger.log_exception("schedule_crash_restart", e)


def _install_crash_shield() -> None:
    from app.core.config import LOGS_DIR
    from app.core.logger import conversation_logger

    try:
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        fh = open(LOGS_DIR / "fatal_crash.log", "a", encoding="utf-8")
        faulthandler.enable(file=fh, all_threads=True)
    except Exception:
        pass

    def _qt_msg_handler(mode, ctx, msg) -> None:
        if "QFontDatabase" in msg or "ERROR" in str(mode).upper():
            conversation_logger.log_event("QT", str(mode), msg, level="WARN")

    try:
        qInstallMessageHandler(_qt_msg_handler)
    except Exception:
        pass

    def _excepthook(exc_type, exc_value, exc_tb) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        conversation_logger.log_exception("Uncaught main exception", exc_value)
        schedule_crash_restart(str(exc_value))
        os._exit(1)

    def _thread_excepthook(args) -> None:
        conversation_logger.log_exception(f"Thread crash ({args.thread.name})", args.exc_value)

    sys.excepthook = _excepthook
    threading.excepthook = _thread_excepthook


def main() -> int:
    global _CLEAN_EXIT
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    from app.core.config import APP_NAME, APP_VERSION, apply_startup_registration, config

    if config.get("general", "launch_at_startup", default=True):
        apply_startup_registration(True)

    # Optional UAC elevation on Windows if enabled in settings
    if (
        sys.platform == "win32"
        and config.get("general", "run_as_admin", default=False)
        and "--no-elevate" not in sys.argv
        and os.environ.get("QT_QPA_PLATFORM") != "offscreen"
    ):
        try:
            if not ctypes.windll.shell32.IsUserAnAdmin():
                params = "" if getattr(sys, "frozen", False) else " ".join(f'"{a}"' for a in sys.argv)
                ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, None, 1)
                if ret > 32:
                    return 0
        except Exception:
            pass

    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Pinou007.Aizgere.Desktop.2.0")
        except Exception:
            pass

    app = QApplication(sys.argv)
    _install_crash_shield()

    # Single-Instance IPC: if Aizgere is already running (e.g. minimized in tray), wake & un-minimize it!
    _ipc_name = "Aizgere_SingleInstance_v2"
    if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
        probe = QLocalSocket()
        probe.connectToServer(_ipc_name)
        if probe.waitForConnected(250):
            probe.write(b"SHOW\n")
            probe.flush()
            probe.waitForBytesWritten(250)
            probe.disconnectFromServer()
            return 0

    from app.core.i18n import i18n, t
    from app.core.logger import conversation_logger
    from app.core.updater import check_for_updates, download_and_launch_installer
    from app.ui.theme import apply_theme

    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName("Pinou007")
    app.setQuitOnLastWindowClosed(False)

    _base_dir = Path(getattr(sys, "_MEIPASS", _SRC_DIR))
    _taskbar_icon = _base_dir / "assets" / "icon_taskbar.ico"
    if not _taskbar_icon.exists():
        _taskbar_icon = _base_dir / "assets" / "icon_taskbar.png"
    if _taskbar_icon.exists():
        app.setWindowIcon(QIcon(str(_taskbar_icon)))

    i18n.set_language(config.get("general", "language", default="en"))
    apply_theme(app)

    if not QSystemTrayIcon.isSystemTrayAvailable():
        QMessageBox.critical(
            None,
            APP_NAME,
            "La barre des taches systeme n'est pas disponible sur cet appareil.",
        )
        _CLEAN_EXIT = True
        return 1

    from app.ui.tray import TrayManager
    from app.ui.popup import VoicePopup
    from app.ui.widgets import dispatch_to_main
    from app.core.hotkey import HotkeyManager

    tray = TrayManager()
    tray.setup()

    popup = VoicePopup()

    # Start Single-Instance IPC Server so Start Menu / double-click wakes & restores this window
    _ipc_server = None
    if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
        QLocalServer.removeServer(_ipc_name)
        _ipc_server = QLocalServer(app)
        if _ipc_server.listen(_ipc_name):
            def _on_ipc_conn() -> None:
                sock = _ipc_server.nextPendingConnection()
                if sock:
                    sock.waitForReadyRead(150)
                    sock.close()
                    popup.show_with_animation()
            _ipc_server.newConnection.connect(_on_ipc_conn)

    def show_settings_in_window() -> None:
        popup.show_with_animation()
        popup.show_settings()

    def run_update_check(notify_always: bool = False) -> None:
        loop = asyncio.new_event_loop()

        def _done(info) -> None:
            if info.available:
                popup.show_toast(t("app.name"), t("general.update_available", version=info.latest_version))
                if notify_always:
                    popup.show_with_animation()
                    if (
                        QMessageBox.question(
                            popup, t("general.updates"), t("general.update_available", version=info.latest_version)
                        )
                        == QMessageBox.StandardButton.Yes
                    ):
                        _dl(info.download_url)
            elif notify_always:
                msg = t("general.update_error") if info.error else t("general.update_up_to_date", version=info.current_version)
                popup.show_toast(t("general.updates"), msg)

        def _dl(url: str) -> None:
            dl_loop = asyncio.new_event_loop()

            def _bg_dl() -> None:
                asyncio.set_event_loop(dl_loop)
                try:
                    dl_loop.run_until_complete(download_and_launch_installer(url))
                except Exception as e:
                    conversation_logger.log_exception("download_update", e)
                finally:
                    dl_loop.close()

            threading.Thread(target=_bg_dl, daemon=True).start()

        def _bg() -> None:
            asyncio.set_event_loop(loop)
            res = loop.run_until_complete(check_for_updates())
            loop.close()
            dispatch_to_main(lambda: _done(res))

        threading.Thread(target=_bg, daemon=True).start()

    def quit_app() -> None:
        global _CLEAN_EXIT
        _CLEAN_EXIT = True
        conversation_logger.end_session()
        hotkey_mgr.stop()
        tray.hide()
        app.quit()

    tray.open_popup_requested.connect(popup.show_with_animation)
    tray.talk_requested.connect(popup.trigger_voice)
    tray.text_requested.connect(popup.focus_text_input)
    tray.new_chat_requested.connect(popup.new_chat)
    tray.mute_toggled.connect(popup.toggle_mute)
    tray.open_settings_requested.connect(show_settings_in_window)
    tray.check_updates_requested.connect(lambda: run_update_check(notify_always=True))
    tray.quit_requested.connect(quit_app)

    popup.status_changed.connect(tray.set_status)

    hotkey_mgr = HotkeyManager()
    hotkey_mgr.register_action("voice_input", lambda: dispatch_to_main(popup.trigger_voice))
    hotkey_mgr.register_action("mini_voice", lambda: dispatch_to_main(popup.trigger_mini_voice))
    hotkey_mgr.register_action("new_chat", lambda: dispatch_to_main(popup.new_chat))
    hotkey_mgr.register_action("text_input", lambda: dispatch_to_main(popup.focus_text_input))
    hotkey_mgr.register_action("stop_speaking", lambda: dispatch_to_main(popup.stop_speaking))
    hotkey_mgr.register_action("mute_ai", lambda: dispatch_to_main(popup.toggle_mute))
    hotkey_mgr.register_action("toggle_window", lambda: dispatch_to_main(popup.toggle_visibility))
    hotkey_mgr.register_action("open_settings", lambda: dispatch_to_main(show_settings_in_window))
    hotkey_mgr.register_action("clear_history", lambda: dispatch_to_main(popup.new_chat))
    QTimer.singleShot(150, hotkey_mgr.start)

    popup.shortcuts_updated.connect(lambda: (hotkey_mgr.reload_shortcuts(), tray.refresh_labels()))

    backend_name = config.get("backend", "active", default="antigravity")
    conversation_logger.start_session(backend_name)

    if config.get("general", "auto_update", default=True):
        QTimer.singleShot(2000, lambda: run_update_check(notify_always=False))

    # Start minimized by default (or open immediately if first run onboarding or --show requested)
    first_run = not bool(config.get("general", "first_run_completed", default=False))
    start_min = bool(config.get("general", "start_minimized", default=True))
    if first_run or not start_min or "--show" in sys.argv:
        popup.show_with_animation()

    if "--recovered-from-crash" in sys.argv:
        QTimer.singleShot(
            400,
            lambda: popup.show_toast(
                t("app.name"),
                t("app.crash_recovered"),
            ),
        )
    else:
        combo = config.get("hotkey", "combo", default="²+f1")
        QTimer.singleShot(350, lambda: popup.show_toast(t("app.name"), f"{t('status.idle')} ({combo.upper()})"))

    ret = app.exec()
    _CLEAN_EXIT = True
    return ret


if __name__ == "__main__":
    sys.exit(main())
