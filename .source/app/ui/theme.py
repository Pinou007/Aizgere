"""
AiVoice — Ollama-Inspired Flat Theme, Orange Accent & Full-Window Acrylic Engine

- Flat, minimalist design with generous whitespace (transparent over Acrylic)
- 12 lightweight themes: auto, light, dark, oled, nord, midnight, sepia, slate, forest, rose, ocean, ivory
- True Windows 11 Acrylic + Mica Alt + Mica + Clear Glass slider mapping (0% - 100% opacity & blur, NEVER black!)
"""

from __future__ import annotations

import ctypes
import os
import sys
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QByteArray, Qt
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QIcon, QImage, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QApplication, QWidget

from app.core.config import config

_BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).parent.parent.parent))
FONTS_DIR = _BASE_DIR / "assets" / "fonts"
ICONS_DIR = _BASE_DIR / "assets" / "icons"

_loaded_fonts: dict[str, str] = {}

THEME_KEYS = (
    "auto",
    "ultra_light",
    "ultra_dark",
    "light",
    "dark",
    "ivory",
    "midnight",
    "nord_light",
    "nord_dark",
    "aurora_light",
    "aurora_dark",
    "ocean_light",
    "ocean_dark",
    "sepia_light",
    "sepia_dark",
    "slate_light",
    "slate_dark",
    "forest_light",
    "forest_dark",
    "lavender_light",
    "lavender_dark",
)

_THEME_ALIASES = {
    "oled": "ultra_dark",
    "nord": "nord_dark",
    "rose": "aurora_dark",
    "aurora": "aurora_dark",
    "ocean": "ocean_dark",
    "sepia": "sepia_light",
    "slate": "slate_dark",
    "forest": "forest_dark",
}


def load_bundled_fonts() -> None:
    if _loaded_fonts or QApplication.instance() is None:
        return
    font_files = {
        "sans": FONTS_DIR / "PlusJakartaSans.ttf",
        "dyslexic": FONTS_DIR / "OpenDyslexic-Regular.otf",
        "dyslexic_bold": FONTS_DIR / "OpenDyslexic-Bold.otf",
    }
    for key, path in font_files.items():
        if path.exists():
            font_id = QFontDatabase.addApplicationFont(str(path))
            if font_id >= 0:
                families = QFontDatabase.applicationFontFamilies(font_id)
                if families:
                    _loaded_fonts[key] = families[0]


def get_app_font_family() -> str:
    load_bundled_fonts()
    if config.get("general", "open_dyslexic", default=False):
        return _loaded_fonts.get("dyslexic", "OpenDyslexic")
    fallback = "Segoe UI" if sys.platform == "win32" else ("SF Pro Display" if sys.platform == "darwin" else "Ubuntu")
    return _loaded_fonts.get("sans", fallback)


def get_font_fallback_stack() -> str:
    """Return script-appropriate fallback font stack for the active language."""
    lang = str(config.get("general", "language", default="en") or "en").lower()
    if lang in {"zh", "ja", "ko"}:
        return '"Microsoft YaHei UI", "Yu Gothic UI", "Malgun Gothic", "Noto Sans CJK", "Segoe UI", sans-serif'
    if lang in {"ar", "fa", "ur", "he"}:
        return '"Segoe UI", "Tahoma", "Noto Sans Arabic", "Arial", sans-serif'
    if lang in {"hi", "bn", "mr", "te", "ta"}:
        return '"Nirmala UI", "Noto Sans", "Segoe UI", sans-serif'
    if lang == "th":
        return '"Leelawadee UI", "Tahoma", "Segoe UI", sans-serif'
    return '"Segoe UI", "Ubuntu", "Arial", sans-serif'


def get_theme_swatches() -> list[tuple[str, str, str, bool]]:
    """Return (theme_key, label, preview_hex, is_dark) for circular swatch picker."""
    return [
        ("light", "Light", "#F9FAFB", False),
        ("ultra_light", "Pure White", "#FFFFFF", False),
        ("ivory", "Ivory", "#FDF8F0", False),
        ("nord_light", "Nord Light", "#ECEFF4", False),
        ("ocean_light", "Ocean Light", "#EFF6FF", False),
        ("forest_light", "Forest Light", "#F0FDF4", False),
        ("aurora_light", "Aurora Light", "#FDF2F8", False),
        ("lavender_light", "Lavender Light", "#F5F3FF", False),
        ("sepia_light", "Sepia", "#F5EFE6", False),
        ("slate_light", "Slate Light", "#F1F5F9", False),
        ("dark", "Dark", "#121214", True),
        ("ultra_dark", "OLED Black", "#000000", True),
        ("midnight", "Midnight", "#0B1120", True),
        ("nord_dark", "Nord Dark", "#2E3440", True),
        ("ocean_dark", "Ocean Dark", "#0C192C", True),
        ("forest_dark", "Forest Dark", "#0D1B14", True),
        ("aurora_dark", "Aurora Dark", "#1F1224", True),
        ("lavender_dark", "Lavender Dark", "#181326", True),
        ("sepia_dark", "Sepia Dark", "#1E1915", True),
        ("slate_dark", "Slate Dark", "#1E293B", True),
    ]


def detect_os_dark_mode() -> bool:
    if sys.platform == "win32":
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            )
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            winreg.CloseKey(key)
            return int(value) == 0
        except Exception:
            pass
    app = QApplication.instance()
    if app is not None:
        try:
            return app.styleHints().colorScheme() == Qt.ColorScheme.Dark
        except Exception:
            pass
    return False


def resolve_theme_name() -> str:
    pref = str(config.get("general", "theme", default="auto"))
    pref = _THEME_ALIASES.get(pref, pref)
    if pref == "auto":
        return "dark" if detect_os_dark_mode() else "light"
    return pref if pref in THEME_KEYS else "dark"


def is_dark_theme() -> bool:
    name = resolve_theme_name()
    return name in (
        "dark",
        "ultra_dark",
        "midnight",
        "nord_dark",
        "aurora_dark",
        "ocean_dark",
        "sepia_dark",
        "slate_dark",
        "forest_dark",
        "lavender_dark",
    )


def _rgba_from_hex(hex_color: str, opacity_pct: int, floor: float = 0.01) -> str:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    alpha = max(floor, min(1.0, opacity_pct / 100.0))
    return f"rgba({r}, {g}, {b}, {alpha:.2f})"


def get_palette() -> dict[str, str]:
    name = resolve_theme_name()
    opacity_pct = max(0, min(100, int(config.get("general", "acrylic_opacity", default=80))))
    acrylic = bool(config.get("general", "acrylic", default=True)) and name != "ultra_dark" and opacity_pct < 100

    raw = {
        "ultra_light": {
            "bg_solid": "#FFFFFF",
            "sidebar_solid": "#FAFAFA",
            "surface": "#F8FAFC",
            "surface_alt": "#F1F5F9",
            "border": "#E2E8F0",
            "text": "#09090B",
            "text_muted": "#64748B",
            "accent": "#F97316",
            "accent_hover": "#EA580C",
            "accent_soft": "#FFF7ED",
            "user_bubble": "#F8FAFC",
            "ai_bubble": "#F8FAFC",
            "keycap_bg": "#F1F5F9",
            "keycap_border": "#CBD5E1",
            "success": "#10B981",
            "warning": "#F59E0B",
            "danger": "#EF4444",
        },
        "light": {
            "bg_solid": "#F9FAFB",
            "sidebar_solid": "#F3F4F6",
            "surface": "#FFFFFF",
            "surface_alt": "#E5E7EB",
            "border": "#D1D5DB",
            "text": "#18181B",
            "text_muted": "#6B7280",
            "accent": "#F97316",
            "accent_hover": "#EA580C",
            "accent_soft": "#FFF7ED",
            "user_bubble": "#FFFFFF",
            "ai_bubble": "#FFFFFF",
            "keycap_bg": "#F3F4F6",
            "keycap_border": "#D1D5DB",
            "success": "#10B981",
            "warning": "#F59E0B",
            "danger": "#EF4444",
        },
        "dark": {
            "bg_solid": "#121214",
            "sidebar_solid": "#161619",
            "surface": "#1C1C20",
            "surface_alt": "#26262B",
            "border": "#2E2E34",
            "text": "#FAFAFA",
            "text_muted": "#A1A1AA",
            "accent": "#F97316",
            "accent_hover": "#EA580C",
            "accent_soft": "#2A180E",
            "user_bubble": "#1C1C20",
            "ai_bubble": "#1B1B1F",
            "keycap_bg": "#242429",
            "keycap_border": "#36363E",
            "success": "#10B981",
            "warning": "#F59E0B",
            "danger": "#EF4444",
        },
        "ultra_dark": {
            "bg_solid": "#000000",
            "sidebar_solid": "#040405",
            "surface": "#09090B",
            "surface_alt": "#141418",
            "border": "#202026",
            "text": "#FFFFFF",
            "text_muted": "#8E8E98",
            "accent": "#F97316",
            "accent_hover": "#EA580C",
            "accent_soft": "#23140A",
            "user_bubble": "#09090B",
            "ai_bubble": "#09090B",
            "keycap_bg": "#151519",
            "keycap_border": "#2A2A32",
            "success": "#10B981",
            "warning": "#F59E0B",
            "danger": "#EF4444",
        },
        "nord_light": {
            "bg_solid": "#ECEFF4",
            "sidebar_solid": "#E5E9F0",
            "surface": "#F8FAFC",
            "surface_alt": "#D8DEE9",
            "border": "#C8D0DF",
            "text": "#2E3440",
            "text_muted": "#4C566A",
            "accent": "#EA580C",
            "accent_hover": "#C2410C",
            "accent_soft": "#FFEDD5",
            "user_bubble": "#F8FAFC",
            "ai_bubble": "#F8FAFC",
            "keycap_bg": "#E5E9F0",
            "keycap_border": "#C8D0DF",
            "success": "#15803D",
            "warning": "#D97706",
            "danger": "#BF616A",
        },
        "nord_dark": {
            "bg_solid": "#2E3440",
            "sidebar_solid": "#272C36",
            "surface": "#3B4252",
            "surface_alt": "#434C5E",
            "border": "#4C566A",
            "text": "#ECEFF4",
            "text_muted": "#D8DEE9",
            "accent": "#F97316",
            "accent_hover": "#EA580C",
            "accent_soft": "#3D322E",
            "user_bubble": "#3B4252",
            "ai_bubble": "#3B4252",
            "keycap_bg": "#434C5E",
            "keycap_border": "#4C566A",
            "success": "#A3BE8C",
            "warning": "#EBCB8B",
            "danger": "#BF616A",
        },
        "midnight": {
            "bg_solid": "#0B1021",
            "sidebar_solid": "#0E152B",
            "surface": "#131C38",
            "surface_alt": "#1A264A",
            "border": "#243460",
            "text": "#E2E8F0",
            "text_muted": "#94A3B8",
            "accent": "#F97316",
            "accent_hover": "#EA580C",
            "accent_soft": "#261B24",
            "user_bubble": "#131C38",
            "ai_bubble": "#131C38",
            "keycap_bg": "#1B254B",
            "keycap_border": "#31427A",
            "success": "#10B981",
            "warning": "#F59E0B",
            "danger": "#F43F5E",
        },
        "sepia_light": {
            "bg_solid": "#FBF5E9",
            "sidebar_solid": "#F3EAD8",
            "surface": "#FFFFFF",
            "surface_alt": "#EAE0CA",
            "border": "#DFD1B4",
            "text": "#3B2F20",
            "text_muted": "#7C6A54",
            "accent": "#EA580C",
            "accent_hover": "#C2410C",
            "accent_soft": "#FFEDD5",
            "user_bubble": "#F6EFE0",
            "ai_bubble": "#F6EFE0",
            "keycap_bg": "#EAE0CC",
            "keycap_border": "#CFC0A3",
            "success": "#15803D",
            "warning": "#D97706",
            "danger": "#B91C1C",
        },
        "sepia_dark": {
            "bg_solid": "#1D1610",
            "sidebar_solid": "#17110C",
            "surface": "#281F17",
            "surface_alt": "#34281E",
            "border": "#48372A",
            "text": "#F5E9DA",
            "text_muted": "#C2AD97",
            "accent": "#FB923C",
            "accent_hover": "#F97316",
            "accent_soft": "#3B2618",
            "user_bubble": "#281F17",
            "ai_bubble": "#281F17",
            "keycap_bg": "#32261C",
            "keycap_border": "#4D3B2C",
            "success": "#34D399",
            "warning": "#FBBF24",
            "danger": "#F87171",
        },
        "slate_light": {
            "bg_solid": "#F1F5F9",
            "sidebar_solid": "#E2E8F0",
            "surface": "#FFFFFF",
            "surface_alt": "#CBD5E1",
            "border": "#CBD5E1",
            "text": "#0F172A",
            "text_muted": "#475569",
            "accent": "#F97316",
            "accent_hover": "#EA580C",
            "accent_soft": "#FFEDD5",
            "user_bubble": "#FFFFFF",
            "ai_bubble": "#FFFFFF",
            "keycap_bg": "#E2E8F0",
            "keycap_border": "#94A3B8",
            "success": "#059669",
            "warning": "#D97706",
            "danger": "#DC2626",
        },
        "slate_dark": {
            "bg_solid": "#1E293B",
            "sidebar_solid": "#162030",
            "surface": "#293548",
            "surface_alt": "#334155",
            "border": "#475569",
            "text": "#F8FAFC",
            "text_muted": "#94A3B8",
            "accent": "#FB923C",
            "accent_hover": "#F97316",
            "accent_soft": "#342623",
            "user_bubble": "#293548",
            "ai_bubble": "#293548",
            "keycap_bg": "#334155",
            "keycap_border": "#475569",
            "success": "#34D399",
            "warning": "#FBBF24",
            "danger": "#F87171",
        },
        "forest_light": {
            "bg_solid": "#ECFDF5",
            "sidebar_solid": "#D1FAE5",
            "surface": "#FFFFFF",
            "surface_alt": "#A7F3D0",
            "border": "#86EFAC",
            "text": "#064E3B",
            "text_muted": "#047857",
            "accent": "#EA580C",
            "accent_hover": "#C2410C",
            "accent_soft": "#FFEDD5",
            "user_bubble": "#FFFFFF",
            "ai_bubble": "#FFFFFF",
            "keycap_bg": "#D1FAE5",
            "keycap_border": "#6EE7B7",
            "success": "#059669",
            "warning": "#D97706",
            "danger": "#DC2626",
        },
        "forest_dark": {
            "bg_solid": "#0F1B17",
            "sidebar_solid": "#0C1512",
            "surface": "#162620",
            "surface_alt": "#1E342C",
            "border": "#2A473C",
            "text": "#ECFDF5",
            "text_muted": "#86EFAC",
            "accent": "#F97316",
            "accent_hover": "#EA580C",
            "accent_soft": "#28221A",
            "user_bubble": "#162620",
            "ai_bubble": "#162620",
            "keycap_bg": "#1B2E27",
            "keycap_border": "#2F4E42",
            "success": "#10B981",
            "warning": "#F59E0B",
            "danger": "#EF4444",
        },
        "aurora_light": {
            "bg_solid": "#FFF1F2",
            "sidebar_solid": "#FFE4E6",
            "surface": "#FFFFFF",
            "surface_alt": "#FECDD3",
            "border": "#FDA4AF",
            "text": "#4C0519",
            "text_muted": "#9F1239",
            "accent": "#F97316",
            "accent_hover": "#EA580C",
            "accent_soft": "#FFEDD5",
            "user_bubble": "#FFFFFF",
            "ai_bubble": "#FFFFFF",
            "keycap_bg": "#FFE4E6",
            "keycap_border": "#FDA4AF",
            "success": "#059669",
            "warning": "#D97706",
            "danger": "#E11D48",
        },
        "aurora_dark": {
            "bg_solid": "#1F141D",
            "sidebar_solid": "#181017",
            "surface": "#2B1C28",
            "surface_alt": "#382434",
            "border": "#4C3147",
            "text": "#FDF2F8",
            "text_muted": "#D8B4C9",
            "accent": "#F97316",
            "accent_hover": "#EA580C",
            "accent_soft": "#342020",
            "user_bubble": "#2B1C28",
            "ai_bubble": "#2B1C28",
            "keycap_bg": "#32212F",
            "keycap_border": "#52374D",
            "success": "#34D399",
            "warning": "#FBBF24",
            "danger": "#FB7185",
        },
        "ocean_light": {
            "bg_solid": "#ECFEFF",
            "sidebar_solid": "#CFFAFE",
            "surface": "#FFFFFF",
            "surface_alt": "#A5F3FC",
            "border": "#67E8F9",
            "text": "#083344",
            "text_muted": "#0E7490",
            "accent": "#EA580C",
            "accent_hover": "#C2410C",
            "accent_soft": "#FFEDD5",
            "user_bubble": "#FFFFFF",
            "ai_bubble": "#FFFFFF",
            "keycap_bg": "#CFFAFE",
            "keycap_border": "#67E8F9",
            "success": "#0D9488",
            "warning": "#D97706",
            "danger": "#DC2626",
        },
        "ocean_dark": {
            "bg_solid": "#081C24",
            "sidebar_solid": "#06161C",
            "surface": "#0E2833",
            "surface_alt": "#153645",
            "border": "#1E4B5E",
            "text": "#F0FDFA",
            "text_muted": "#99D5DE",
            "accent": "#FB923C",
            "accent_hover": "#F97316",
            "accent_soft": "#262320",
            "user_bubble": "#0E2833",
            "ai_bubble": "#0E2833",
            "keycap_bg": "#12313E",
            "keycap_border": "#215165",
            "success": "#2DD4BF",
            "warning": "#FBBF24",
            "danger": "#F87171",
        },
        "lavender_light": {
            "bg_solid": "#F5F3FF",
            "sidebar_solid": "#EDE9FE",
            "surface": "#FFFFFF",
            "surface_alt": "#DDD6FE",
            "border": "#C4B5FD",
            "text": "#2E1065",
            "text_muted": "#6D28D9",
            "accent": "#F97316",
            "accent_hover": "#EA580C",
            "accent_soft": "#FFEDD5",
            "user_bubble": "#FFFFFF",
            "ai_bubble": "#FFFFFF",
            "keycap_bg": "#EDE9FE",
            "keycap_border": "#C4B5FD",
            "success": "#059669",
            "warning": "#D97706",
            "danger": "#DC2626",
        },
        "lavender_dark": {
            "bg_solid": "#161224",
            "sidebar_solid": "#110E1C",
            "surface": "#1E1930",
            "surface_alt": "#292240",
            "border": "#3A315A",
            "text": "#F5F3FF",
            "text_muted": "#C4B5FD",
            "accent": "#FB923C",
            "accent_hover": "#F97316",
            "accent_soft": "#2D2129",
            "user_bubble": "#1E1930",
            "ai_bubble": "#1E1930",
            "keycap_bg": "#241E3A",
            "keycap_border": "#3A315A",
            "success": "#34D399",
            "warning": "#FBBF24",
            "danger": "#F87171",
        },
        "ivory": {
            "bg_solid": "#FAF9F6",
            "sidebar_solid": "#F3F1EB",
            "surface": "#FFFFFF",
            "surface_alt": "#ECE9E0",
            "border": "#E2DED2",
            "text": "#27272A",
            "text_muted": "#71717A",
            "accent": "#F97316",
            "accent_hover": "#EA580C",
            "accent_soft": "#FFF7ED",
            "user_bubble": "#FFFFFF",
            "ai_bubble": "#FFFFFF",
            "keycap_bg": "#F1EFE9",
            "keycap_border": "#D6D3C9",
            "success": "#10B981",
            "warning": "#F59E0B",
            "danger": "#EF4444",
        },
    }.get(name, {})

    pal = dict(raw)
    if acrylic:
        pal["bg"] = _rgba_from_hex(pal["bg_solid"], int(opacity_pct * 0.72), floor=0.01)
        pal["sidebar"] = _rgba_from_hex(pal["sidebar_solid"], min(72, int(opacity_pct * 0.78) + 8), floor=0.08)
        pal["surface_translucent"] = _rgba_from_hex(pal["surface"], min(68, int(opacity_pct * 0.68) + 12), floor=0.10)
    else:
        pal["bg"] = pal["bg_solid"]
        pal["sidebar"] = pal["sidebar_solid"]
        pal["surface_translucent"] = pal["surface"]
    return pal


def apply_windows_acrylic(window: QWidget) -> None:
    """
    Apply full-window Windows 11/10 backdrop cleanly (0% - 100% opacity & blur, NEVER black):
    - opacity_pct == 100 or Acrylic OFF or OLED: opaque standard window
    - blur_pct < 15: DWMSBT_NONE + solid Qt client + native DWM windowOpacity (crisp clear glass, zero black!)
    - 15 <= blur_pct < 40: Windows 11 Mica (DWMSBT_MAINWINDOW = 2)
    - 40 <= blur_pct < 60: Windows 11 Mica Alt (DWMSBT_TABBEDWINDOW = 4)
    - blur_pct >= 60: Windows 11 Acrylic (DWMSBT_TRANSIENTWINDOW = 3)
    """
    if sys.platform != "win32" or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return

    acrylic_on = bool(config.get("general", "acrylic", default=True)) and resolve_theme_name() != "ultra_dark"
    topbar_on = bool(config.get("general", "acrylic_topbar", default=True))
    opacity_pct = max(0, min(100, int(config.get("general", "acrylic_opacity", default=80))))
    blur_pct = max(0, min(100, int(config.get("general", "acrylic_blur", default=65))))
    effective_acrylic = acrylic_on and opacity_pct < 100

    try:
        hwnd = int(window.winId())
        dwmapi = ctypes.windll.dwmapi
        user32 = ctypes.windll.user32
        dark_val = ctypes.c_int(1 if is_dark_theme() else 0)
        dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark_val), ctypes.sizeof(dark_val))

        # Windows 11 DWMWA_CAPTION_COLOR (35): make title bar truly Acrylic (NONE) or solid opaque
        DWMWA_CAPTION_COLOR = 35
        if effective_acrylic and blur_pct >= 15 and topbar_on:
            cap_col = ctypes.c_uint32(0xFFFFFFFE)  # DWMWA_COLOR_NONE -> Acrylic caption
        elif effective_acrylic and blur_pct >= 15 and not topbar_on:
            ph = get_palette()["bg_solid"].lstrip("#")
            pr, pg, pb = int(ph[0:2], 16), int(ph[2:4], 16), int(ph[4:6], 16)
            cap_col = ctypes.c_uint32((pb << 16) | (pg << 8) | pr)  # Opaque solid top bar
        else:
            cap_col = ctypes.c_uint32(0xFFFFFFFF)  # DWMWA_COLOR_DEFAULT
        dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_CAPTION_COLOR, ctypes.byref(cap_col), ctypes.sizeof(cap_col))

        class MARGINS(ctypes.Structure):
            _fields_ = [
                ("cxLeftWidth", ctypes.c_int),
                ("cxRightWidth", ctypes.c_int),
                ("cyTopHeight", ctypes.c_int),
                ("cyBottomHeight", ctypes.c_int),
            ]

        class ACCENT_POLICY(ctypes.Structure):
            _fields_ = [
                ("AccentState", ctypes.c_int),
                ("AccentFlags", ctypes.c_int),
                ("GradientColor", ctypes.c_uint),
                ("AnimationId", ctypes.c_int),
            ]

        class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
            _fields_ = [
                ("Attribute", ctypes.c_int),
                ("Data", ctypes.POINTER(ACCENT_POLICY)),
                ("SizeOfData", ctypes.c_size_t),
            ]

        def _clear_wca() -> None:
            if hasattr(user32, "SetWindowCompositionAttribute"):
                pol = ACCENT_POLICY(0, 0, 0, 0)
                data = WINDOWCOMPOSITIONATTRIBDATA(19, ctypes.pointer(pol), ctypes.sizeof(pol))
                user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(data))

        if not effective_acrylic:
            _clear_wca()
            dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(MARGINS(0, 0, 0, 0)))
            bd = ctypes.c_int(1)  # DWMSBT_NONE
            dwmapi.DwmSetWindowAttribute(hwnd, 38, ctypes.byref(bd), ctypes.sizeof(bd))
            window.setWindowOpacity(1.0)
            return

        if blur_pct < 15:
            # Blur turned off -> clean transparent window via windowOpacity, zero broken MARGINS(-1) black frame
            _clear_wca()
            dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(MARGINS(0, 0, 0, 0)))
            bd = ctypes.c_int(1)  # DWMSBT_NONE
            dwmapi.DwmSetWindowAttribute(hwnd, 38, ctypes.byref(bd), ctypes.sizeof(bd))
            window.setWindowOpacity(max(0.28, min(0.99, 0.28 + (opacity_pct * 0.72 / 100.0))))
            return

        # Active Windows 11 DWM backdrop (Mica / Mica Alt / Acrylic) -> keep MARGINS(-1) & 1.0 windowOpacity
        window.setWindowOpacity(1.0)
        _clear_wca()
        dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(MARGINS(-1, -1, -1, -1)))

        if blur_pct >= 60:
            backdrop_val = 3  # DWMSBT_TRANSIENTWINDOW (Rich Acrylic)
        elif blur_pct >= 40:
            backdrop_val = 4  # DWMSBT_TABBEDWINDOW (Medium Mica Alt)
        else:
            backdrop_val = 2  # DWMSBT_MAINWINDOW (Light Mica)

        bd = ctypes.c_int(backdrop_val)
        hr = dwmapi.DwmSetWindowAttribute(hwnd, 38, ctypes.byref(bd), ctypes.sizeof(bd))
        if hr != 0 and hasattr(user32, "SetWindowCompositionAttribute"):
            # Fallback for older Windows 10 builds without DWMWA_SYSTEMBACKDROP_TYPE
            pal = get_palette()
            h = pal["bg_solid"].lstrip("#")
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            tint_a = max(0x02, min(0xCC, int(opacity_pct * 1.8)))
            abgr = (tint_a << 24) | (b << 16) | (g << 8) | r
            pol = ACCENT_POLICY(4, 2, abgr, 0)  # ACCENT_ENABLE_ACRYLICBLURBEHIND
            data = WINDOWCOMPOSITIONATTRIBDATA(19, ctypes.pointer(pol), ctypes.sizeof(pol))
            user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(data))
    except Exception:
        pass


@lru_cache(maxsize=16)
def _ensure_arrow_assets(color_hex: str) -> tuple[str, str]:
    cache_dir = Path(tempfile.gettempdir()) / "aivoice_arrows"
    cache_dir.mkdir(parents=True, exist_ok=True)
    tag = color_hex.replace("#", "")
    down_png = cache_dir / f"down_{tag}.png"
    up_png = cache_dir / f"up_{tag}.png"

    for svg_name, out_path in (("chevron-down", down_png), ("chevron-up", up_png)):
        if not out_path.exists():
            src = ICONS_DIR / f"{svg_name}.svg"
            if src.exists():
                svg_txt = src.read_text(encoding="utf-8").replace("currentColor", color_hex)
                renderer = QSvgRenderer(QByteArray(svg_txt.encode("utf-8")))
                img = QImage(14, 14, QImage.Format.Format_RGBA8888)
                img.fill(Qt.GlobalColor.transparent)
                painter = QPainter(img)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                renderer.render(painter)
                painter.end()
                img.save(str(out_path), "PNG")

    return str(down_png).replace("\\", "/"), str(up_png).replace("\\", "/")


@lru_cache(maxsize=8)
def _ensure_check_asset(accent_hex: str) -> str:
    cache_dir = Path(tempfile.gettempdir()) / "aizgere_ui"
    cache_dir.mkdir(parents=True, exist_ok=True)
    tag = accent_hex.replace("#", "")
    check_png = cache_dir / f"check_{tag}.png"
    if not check_png.exists():
        svg_txt = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
            f'<rect width="16" height="16" rx="4" fill="{accent_hex}"/>'
            '<path d="M3.8 8.3l2.7 2.8 5.7-6" fill="none" stroke="#FFFFFF" '
            'stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/>'
            '</svg>'
        )
        renderer = QSvgRenderer(QByteArray(svg_txt.encode("utf-8")))
        img = QImage(16, 16, QImage.Format.Format_RGBA8888)
        img.fill(Qt.GlobalColor.transparent)
        painter = QPainter(img)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(painter)
        painter.end()
        img.save(str(check_png), "PNG")
    return str(check_png).replace("\\", "/")


def build_stylesheet() -> str:
    p = get_palette()
    font_family = get_app_font_family()
    fallback_stack = get_font_fallback_stack()
    is_dyslexic = bool(config.get("general", "open_dyslexic", default=False))
    base_pt = "11px" if is_dyslexic else "13px"
    down_arrow, up_arrow = _ensure_arrow_assets(p["text_muted"])
    check_img = _ensure_check_asset(p["accent"])

    return f"""
    QWidget {{
        color: {p['text']};
        font-family: "{font_family}", {fallback_stack};
        font-size: {base_pt};
    }}
    QMainWindow, QDialog {{
        background-color: transparent;
    }}
    QWidget#central_root, QWidget#settings_root {{
        background-color: transparent;
    }}
    QScrollArea, QScrollArea > QWidget, QScrollArea > QWidget > QWidget {{
        border: none;
        background: transparent;
    }}
    QLabel, QCheckBox {{
        background-color: transparent;
        border: none;
    }}
    QFrame#sidebar {{
        background-color: {p['sidebar']};
        border-right: 1px solid {p['border']};
    }}
    QFrame#card {{
        background-color: {p['surface_translucent']};
        border: 1px solid transparent;
        border-radius: 6px;
    }}
    QFrame#card:hover {{
        border: 1px solid {p['border']};
    }}
    QFrame#subpanel {{
        background-color: {p['surface_translucent']};
        border: none;
        border-radius: 6px;
    }}
    QFrame#subpanel QLabel, QFrame#subpanel QCheckBox {{
        background-color: transparent;
        border: none;
    }}
    QGroupBox {{
        background-color: transparent;
        border: none;
        margin-top: 16px;
        padding: 10px 0px 4px 0px;
        font-weight: 700;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 0px;
        padding: 0 8px 0 0;
        color: {p['text']};
        background-color: transparent;
    }}
    QFrame#morph_bar {{
        background-color: {p['surface_translucent']};
        border: 1px solid {p['border']};
        border-radius: 6px;
    }}
    QFrame#morph_bar:hover {{
        border: 1px solid {p['accent']};
    }}
    QFrame#morph_bar[listening="true"] {{
        border: 1.5px solid {p['accent']};
        background-color: {p['accent_soft']};
    }}
    QLabel#muted {{
        color: {p['text_muted']};
        font-size: 12px;
    }}
    QLabel#hero_title {{
        font-size: 21px;
        font-weight: 700;
    }}
    QLabel#section_title {{
        font-size: 16px;
        font-weight: 700;
    }}
    QLabel#keycap {{
        background-color: {p['keycap_bg']};
        border: 1px solid {p['keycap_border']};
        border-bottom: 2px solid {p['keycap_border']};
        border-radius: 3px;
        padding: 2px 7px;
        font-size: 11px;
        font-weight: 600;
    }}
    QPushButton {{
        background-color: {p['surface_translucent']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 4px;
        padding: 6px 12px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: {p['surface_alt']};
        border-color: {p['accent']};
    }}
    QComboBox#quick_model_cmb {{
        background-color: transparent;
        color: {p['text_muted']};
        border: 1px solid transparent;
        border-radius: 5px;
        padding: 2px 24px 2px 8px;
        font-size: 12px;
    }}
    QComboBox#quick_model_cmb:hover {{
        background-color: {p['surface_translucent']};
        color: {p['text']};
        border: 1px solid {p['border']};
    }}
    QPushButton#ghost_icon {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 4px;
        min-width: 30px;
        min-height: 30px;
        padding: 3px 6px;
    }}
    QPushButton#ghost_icon:hover {{
        background-color: {p['surface_alt']};
        border: 1px solid {p['accent']};
    }}
    QPushButton#ghost_icon:checked {{
        background-color: {p['accent_soft']};
    }}
    QPushButton#folder_path_btn {{
        background-color: transparent;
        color: {p['text_muted']};
        font-style: italic;
        font-size: 11px;
        border: none;
        border-radius: 3px;
        padding: 1px 4px;
        min-height: 18px;
        max-height: 18px;
        text-align: left;
    }}
    QPushButton#folder_path_btn:hover {{
        color: {p['text']};
    }}
    QPushButton#folder_open_btn {{
        background-color: transparent;
        border: none;
        border-radius: 3px;
        min-width: 18px;
        max-width: 18px;
        min-height: 18px;
        max-height: 18px;
        padding: 0px;
    }}
    QPushButton#folder_open_btn:hover {{
        background-color: {p['surface_alt']};
    }}
    QPushButton#nav_btn {{
        background-color: transparent;
        border: none;
        border-radius: 4px;
        padding: 8px 10px;
        text-align: left;
    }}
    QPushButton#nav_btn:hover {{
        background-color: {p['surface_alt']};
    }}
    QPushButton#nav_btn:checked {{
        background-color: {p['accent_soft']};
        color: {p['accent']};
        font-weight: 700;
    }}
    QPushButton#primary {{
        background-color: {p['accent']};
        color: #FFFFFF;
        border: 1px solid {p['accent']};
        border-radius: 4px;
        font-weight: 600;
    }}
    QPushButton#primary:hover {{
        background-color: {p['accent_hover']};
    }}
    QPushButton#round_orange {{
        background-color: {p['accent']};
        color: #FFFFFF;
        border: none;
        border-radius: 16px;
        min-width: 32px;
        max-width: 32px;
        min-height: 32px;
        max-height: 32px;
        padding: 0px;
    }}
    QPushButton#round_orange:hover {{
        background-color: {p['accent_hover']};
    }}
    QPushButton#round_hover_orange {{
        background-color: {p['surface_alt']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 16px;
        min-width: 32px;
        max-width: 32px;
        min-height: 32px;
        max-height: 32px;
        padding: 0px;
    }}
    QPushButton#round_hover_orange:hover, QPushButton#round_hover_orange[active="true"] {{
        background-color: {p['accent']};
        border-color: {p['accent']};
        color: #FFFFFF;
    }}
    QPushButton#danger {{
        background-color: {p['danger']};
        color: #FFFFFF;
        border: 1px solid {p['danger']};
        border-radius: 4px;
        font-weight: 600;
    }}
    QPushButton#support_btn {{
        background-color: {p['accent_soft']};
        color: {p['accent']};
        border: 1px solid transparent;
        border-radius: 4px;
        padding: 7px 12px;
        font-weight: 600;
    }}
    QPushButton#support_btn:hover {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(249, 115, 22, 0.16), stop:1 rgba(251, 146, 60, 0.36));
        color: {p['text']};
        border: 1px solid {p['accent']};
    }}
    QPushButton#circle_social {{
        background-color: transparent;
        border: none;
        border-radius: 14px;
        min-width: 28px;
        max-width: 28px;
        min-height: 28px;
        max-height: 28px;
        padding: 0px;
    }}
    QPushButton#circle_social:hover {{
        border: 1px solid {p['accent']};
        background-color: {p['accent_soft']};
    }}
    QLineEdit#morph_input {{
        background: transparent;
        border: none;
        padding: 6px 4px;
        font-size: 14px;
    }}
    QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox {{
        background-color: {p['surface_translucent']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 4px;
        padding: 6px 10px;
        selection-background-color: {p['accent']};
    }}
    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {{
        border-color: {p['accent']};
    }}
    QComboBox {{
        padding-right: 28px;
    }}
    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: top right;
        width: 26px;
        border: none;
        background: transparent;
    }}
    QComboBox::down-arrow {{
        image: url("{down_arrow}");
        width: 14px;
        height: 14px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {p['surface']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 4px;
        selection-background-color: {p['accent_soft']};
        selection-color: {p['accent']};
        outline: 0px;
        padding: 4px;
    }}
    QSpinBox {{
        padding-right: 26px;
    }}
    QSpinBox::up-button, QSpinBox::down-button {{
        subcontrol-origin: border;
        width: 22px;
        border: none;
        background: transparent;
    }}
    QSpinBox::up-button {{
        subcontrol-position: top right;
        height: 14px;
    }}
    QSpinBox::down-button {{
        subcontrol-position: bottom right;
        height: 14px;
    }}
    QSpinBox::up-arrow {{
        image: url("{up_arrow}");
        width: 12px;
        height: 12px;
    }}
    QSpinBox::down-arrow {{
        image: url("{down_arrow}");
        width: 12px;
        height: 12px;
    }}
    QMenu {{
        background-color: {p['surface']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 4px;
        padding: 6px;
        min-width: 220px;
    }}
    QMenu::item {{
        padding: 6px 14px;
        border-radius: 3px;
    }}
    QMenu::item:selected {{
        background-color: {p['accent_soft']};
        color: {p['accent']};
    }}
    QMenu::separator {{
        height: 1px;
        background: {p['border']};
        margin: 5px 6px;
    }}
    QProgressBar {{
        background-color: {p['surface_alt']};
        border: none;
        border-radius: 1px;
        height: 2px;
    }}
    QProgressBar::chunk {{
        background-color: {p['accent']};
        border-radius: 1px;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 7px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {p['border']};
        border-radius: 3px;
        min-height: 24px;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    QCheckBox, QRadioButton {{
        spacing: 8px;
        background: transparent;
        color: {p['text']};
    }}
    QCheckBox::indicator {{
        width: 16px;
        height: 16px;
        border-radius: 4px;
        border: 1.5px solid {p['text_muted']};
        background-color: {p['surface']};
    }}
    QCheckBox::indicator:hover {{
        border-color: {p['accent']};
    }}
    QCheckBox::indicator:checked {{
        border: 1.5px solid {p['accent']};
        background-color: {p['accent']};
        image: url("{check_img}");
    }}
    QRadioButton::indicator {{
        width: 16px;
        height: 16px;
        border-radius: 8px;
        border: 1.5px solid {p['text_muted']};
        background-color: {p['surface']};
    }}
    QRadioButton::indicator:hover {{
        border-color: {p['accent']};
    }}
    QRadioButton::indicator:checked {{
        border: 4px solid {p['accent']};
        background-color: #FFFFFF;
    }}
    QTabWidget::pane {{
        background-color: {p['surface']};
        border: 1px solid {p['border']};
        border-radius: 8px;
        top: -1px;
    }}
    QTabBar::tab {{
        background-color: {p['surface_alt']};
        color: {p['text_muted']};
        border: 1px solid {p['border']};
        border-bottom: none;
        padding: 7px 14px;
        margin-right: 3px;
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
        font-weight: 600;
    }}
    QTabBar::tab:selected {{
        background-color: {p['surface']};
        color: {p['text']};
        border-color: {p['border']};
    }}
    QTabBar::tab:hover:!selected {{
        color: {p['accent']};
    }}
    QTextBrowser, QPlainTextEdit {{
        background-color: {p['surface']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 6px;
        padding: 8px;
        selection-background-color: {p['accent']};
        selection-color: #FFFFFF;
    }}
    QSlider::groove:horizontal {{
        height: 5px;
        background: {p['border']};
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        background: {p['accent']};
        width: 14px;
        height: 14px;
        margin: -5px 0;
        border-radius: 7px;
    }}
    """


_last_font_key: tuple[str, int] | None = None


def apply_theme(app: Optional[QApplication] = None) -> None:
    global _last_font_key
    target = app or QApplication.instance()
    if target is None:
        return
    load_bundled_fonts()
    is_dyslexic = bool(config.get("general", "open_dyslexic", default=False))
    pt = 9 if is_dyslexic else 10
    fam = get_app_font_family()
    font_key = (fam, pt)
    if font_key != _last_font_key:
        _last_font_key = font_key
        font = QFont(fam, pt)
        font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        target.setFont(font)
        for w in target.topLevelWidgets():
            if w.isVisible():
                try:
                    w.setFont(font)
                except Exception:
                    pass
    target.setStyleSheet(build_stylesheet())


def _to_grayscale(img: QImage) -> QImage:
    out = QImage(img.size(), QImage.Format.Format_RGBA8888)
    out.fill(Qt.GlobalColor.transparent)
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            if c.alpha() > 0:
                lum = int(0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue())
                out.setPixelColor(x, y, QColor(lum, lum, lum, c.alpha()))
    return out


@lru_cache(maxsize=128)
def svg_icon(
    name: str,
    color: Optional[str] = None,
    size: int = 18,
    preserve_brand_colors: bool = False,
    grayscale: bool = False,
) -> QIcon:
    path = ICONS_DIR / f"{name}.svg"
    if not path.exists():
        return QIcon()
    svg_text = path.read_text(encoding="utf-8")
    tint = color or get_palette()["text"]
    svg_text = svg_text.replace("currentColor", tint)
    renderer = QSvgRenderer(QByteArray(svg_text.encode("utf-8")))
    img = QImage(size, size, QImage.Format.Format_RGBA8888)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    painter.end()
    if grayscale:
        img = _to_grayscale(img)
    return QIcon(QPixmap.fromImage(img))
