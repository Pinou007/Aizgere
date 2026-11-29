#!/usr/bin/env bash
# VoiceAgent — Linux/macOS Quick Setup
set -euo pipefail

echo "[VoiceAgent] Creating Python virtual environment..."
python3 -m venv .venv
source .venv/bin/activate

echo "[VoiceAgent] Installing dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

echo
echo "[VoiceAgent] Setup complete!"
echo "To launch: source .venv/bin/activate && python main.py"
echo "Debug mode: VOICEAGENT_DEBUG=1 python main.py"
