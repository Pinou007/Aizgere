# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

SRC = Path('.').resolve()
ASSETS = SRC / 'assets'

extra_datas = [
    (str(ASSETS), 'assets'),
    (str(SRC / 'app' / 'ui' / 'styles.qss'), 'app/ui'),
]
extra_binaries = []
extra_hidden = [
    'PyQt6.QtCore', 'PyQt6.QtGui', 'PyQt6.QtWidgets', 'PyQt6.QtSvg',
    'gtts', 'pynput.keyboard._win32', 'pynput.mouse._win32',
    'faster_whisper', 'sounddevice', 'soundfile', 'edge_tts', 'vosk',
    'speech_recognition', 'pyttsx3', 'keyring', 'keyring.backends.Windows',
    'aiohttp', 'tomllib', 'tomli', 'tomli_w', 'platformdirs', 'webrtcvad', 'numpy',
]

for pkg in ('vosk',):
    try:
        d, b, h = collect_all(pkg)
        extra_datas += d
        extra_binaries += b
        extra_hidden += h
    except Exception:
        pass

a = Analysis(
    ['main.py'],
    pathex=[str(SRC)],
    binaries=extra_binaries,
    datas=extra_datas,
    hiddenimports=extra_hidden,
    excludes=['tkinter', 'matplotlib', 'scipy'],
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
    name='Aizgere-Portable-2.2.0',
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(ASSETS / 'icon.ico'),
    version=str(SRC / 'version_info.txt'),
)
