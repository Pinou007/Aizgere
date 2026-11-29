# -*- mode: python ; coding: utf-8 -*-
# VoiceAgent — PyInstaller Build Specification
# Run: pyinstaller build.spec

from pathlib import Path
import sys
from PyInstaller.utils.hooks import collect_all

SRC = Path('.').resolve()
ASSETS = SRC / 'assets'

extra_datas = [
    (str(ASSETS), 'assets'),
    (str(SRC / 'app' / 'ui' / 'styles.qss'), 'app/ui'),
]
extra_binaries = []
extra_hidden = [
    'PyQt6.QtCore',
    'PyQt6.QtGui',
    'PyQt6.QtWidgets',
    'PyQt6.QtSvg',
    'gtts',
    'pynput.keyboard._win32',
    'pynput.keyboard._darwin',
    'pynput.keyboard._xorg',
    'pynput.mouse._win32',
    'pynput.mouse._darwin',
    'pynput.mouse._xorg',
    'faster_whisper',
    'sounddevice',
    'soundfile',
    'edge_tts',
    'kokoro_onnx',
    'onnxruntime',
    'piper',
    'vosk',
    'speech_recognition',
    'pyttsx3',
    'keyring',
    'keyring.backends',
    'keyring.backends.Windows',
    'keyring.backends.macOS',
    'keyring.backends.SecretService',
    'aiohttp',
    'tomllib',
    'tomli',
    'tomli_w',
    'platformdirs',
    'webrtcvad',
    'numpy',
]

for pkg in ('kokoro_onnx', 'espeakng_loader', 'phonemizer', 'vosk', 'piper'):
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
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'matplotlib', 'scipy'],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='AiVoice',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,  # No console window
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ASSETS / 'icon_taskbar.ico') if (ASSETS / 'icon_taskbar.ico').exists() else (str(ASSETS / 'icon.ico') if (ASSETS / 'icon.ico').exists() else None),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='AiVoice',
)
