"""
Aizgere — Windows Taskbar Icon (WM_SETICON) & Native Taskbar Jump List (Right-Click)

- Explicitly binds HICON handles via Win32 LoadImageW + WM_SETICON so the taskbar icon
  always shows Aizgere's vector icon (never falls back to default Python/Qt icon).
- Builds Windows 10/11 Taskbar Jump List (`ICustomDestinationList`) showing:
  - Recent conversations (5-10)
  - Tasks (Open Aizgere, Talk now, New chat, Settings, Check updates, Restart)
  - Recent/Active workspace folder
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from app.core.i18n import t

APP_USER_MODEL_ID = "Pinou007.Aizgere.Desktop.2.1"


def apply_win32_window_icons(hwnd: int, ico_path: Path) -> None:
    """Force Win32 HICON small + big directly on window HWND for crisp taskbar rendering."""
    if sys.platform != "win32" or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return
    if not ico_path.exists():
        return
    try:
        import ctypes

        user32 = ctypes.windll.user32
        WM_SETICON = 0x0080
        IMAGE_ICON = 1
        LR_LOADFROMFILE = 0x0010
        h_small = user32.LoadImageW(0, str(ico_path), IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
        h_big = user32.LoadImageW(0, str(ico_path), IMAGE_ICON, 48, 48, LR_LOADFROMFILE)
        if h_small:
            user32.SendMessageW(hwnd, WM_SETICON, 0, h_small)
        if h_big:
            user32.SendMessageW(hwnd, WM_SETICON, 1, h_big)
    except Exception:
        pass


def _make_shell_link(exe_path: str, args: str, title: str, icon_path: str, work_dir: str = ""):
    import pythoncom
    from win32com.propsys import propsys, pscon
    from win32com.shell import shell

    link = pythoncom.CoCreateInstance(
        shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IShellLink
    )
    link.SetPath(exe_path)
    link.SetArguments(args)
    if work_dir:
        link.SetWorkingDirectory(work_dir)
    if icon_path:
        link.SetIconLocation(icon_path, 0)

    store = link.QueryInterface(propsys.IID_IPropertyStore)
    store.SetValue(pscon.PKEY_Title, propsys.PROPVARIANTType(title, pythoncom.VT_LPWSTR))
    store.Commit()
    return link


def update_windows_jump_list(conversations: list[dict], active_dir: str = "", ico_path: str = "") -> None:
    """Populate native Windows taskbar right-click Jump List safely (offscreen/non-Win32 no-op)."""
    if sys.platform != "win32" or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return
    try:
        import pythoncom
        from win32com.shell import shell

        pythoncom.CoInitialize()
        try:
            if getattr(sys, "frozen", False):
                exe_path = str(Path(sys.executable).resolve())
                base_arg = ""
            else:
                exe_path = str(Path(sys.executable).resolve())
                base_arg = f'"{(Path(__file__).resolve().parents[2] / "main.py").resolve()}" '

            if not ico_path:
                assets = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2])) / "assets" / "icon.ico"
                ico_path = str(assets) if assets.exists() else exe_path
            work_dir = str(Path(exe_path).parent)

            dest_list = pythoncom.CoCreateInstance(
                shell.CLSID_DestinationList,
                None,
                pythoncom.CLSCTX_INPROC_SERVER,
                shell.IID_ICustomDestinationList,
            )
            dest_list.SetAppID(APP_USER_MODEL_ID)
            _max_slots, removed = dest_list.BeginList()

            # 1. Recent Conversations Category (up to 8)
            if conversations:
                conv_col = pythoncom.CoCreateInstance(
                    shell.CLSID_EnumerableObjectCollection,
                    None,
                    pythoncom.CLSCTX_INPROC_SERVER,
                    shell.IID_IObjectCollection,
                )
                for item in conversations[:8]:
                    title = str(item.get("title") or item.get("id") or "Discussion")[:56]
                    cid = str(item.get("id") or "")
                    if cid:
                        conv_col.AddObject(
                            _make_shell_link(exe_path, f"{base_arg}--open-conv {cid}", title, ico_path, work_dir)
                        )
                dest_list.AppendCategory(t("tray.recent_convs"), conv_col.QueryInterface(shell.IID_IObjectArray))

            # 2. Recent/Active Workspace Folder
            if active_dir and Path(active_dir).exists():
                dir_col = pythoncom.CoCreateInstance(
                    shell.CLSID_EnumerableObjectCollection,
                    None,
                    pythoncom.CLSCTX_INPROC_SERVER,
                    shell.IID_IObjectCollection,
                )
                dir_name = Path(active_dir).name or active_dir
                dir_col.AddObject(
                    _make_shell_link("explorer.exe", f'"{active_dir}"', f"{t('tray.recent_folders')} — {dir_name}", ico_path)
                )
                dest_list.AppendCategory(t("tray.recent_folders"), dir_col.QueryInterface(shell.IID_IObjectArray))

            # 3. Tasks (Open, Talk, New Chat, Settings, Updates, Restart)
            tasks = pythoncom.CoCreateInstance(
                shell.CLSID_EnumerableObjectCollection,
                None,
                pythoncom.CLSCTX_INPROC_SERVER,
                shell.IID_IObjectCollection,
            )
            task_defs = [
                (t("tray.open"), "--show"),
                (t("tray.talk"), "--talk"),
                (t("main.new_chat"), "--new-chat"),
                (t("tray.settings"), "--settings"),
                (t("tray.check_updates"), "--check-updates"),
                (t("tray.restart"), "--restart"),
            ]
            for label, flag in task_defs:
                tasks.AddObject(_make_shell_link(exe_path, f"{base_arg}{flag}", label, ico_path, work_dir))
            dest_list.AddUserTasks(tasks.QueryInterface(shell.IID_IObjectArray))
            dest_list.CommitList()
        finally:
            pythoncom.CoUninitialize()
    except Exception:
        pass
