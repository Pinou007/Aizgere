# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

SRC = Path('.').resolve()
ROOT = SRC.parent

a = Analysis(
    ['installer_win.py'],
    pathex=[str(SRC)],
    binaries=[],
    datas=[
        (str(SRC / 'assets' / 'icon.ico'), 'assets'),
        (str(SRC / 'assets' / 'icon.png'), 'assets'),
        (str(SRC / 'assets' / 'terms_i18n.json'), 'assets'),
        (str(SRC / 'assets' / 'lang'), 'assets/lang'),
        (str(ROOT / '.documentation' / 'CONDITIONS_UTILISATION_RGPD.md'), '.'),
        (str(ROOT / 'build' / 'Aizgere_payload.zip'), '.'),
    ],
    hiddenimports=['PyQt6.QtCore', 'PyQt6.QtGui', 'PyQt6.QtWidgets', 'tomli_w', 'tomli'],
    hookspath=[],
    runtime_hooks=[],
    excludes=['tkinter', 'matplotlib', 'scipy', 'numpy', 'faster_whisper', 'vosk'],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Aizgere-Setup-2.2.0',
    debug=False,
    strip=False,
    upx=False,
    console=False,
    uac_admin=True,
    icon=str(SRC / 'assets' / 'icon.ico'),
    version=str(SRC / 'version_info.txt'),
)
