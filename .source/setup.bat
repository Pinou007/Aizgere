@echo off
REM VoiceAgent — Windows Quick Setup
REM Creates a venv and installs all dependencies

echo [VoiceAgent] Setting up Python virtual environment...
python -m venv .venv
call .venv\Scripts\activate.bat

echo [VoiceAgent] Installing dependencies...
pip install --upgrade pip
pip install -r requirements.txt

echo.
echo [VoiceAgent] Setup complete!
echo To launch: .venv\Scripts\python.exe main.py
echo To run debug: set VOICEAGENT_DEBUG=1 && .venv\Scripts\python.exe main.py
pause
