#!/usr/bin/env bash
set -euo pipefail

echo "Installing Aizgere for macOS..."
APP_DIR="$HOME/Applications/Aizgere"
mkdir -p "$APP_DIR"

if [ -d ".source" ]; then
  cp -R .source/* "$APP_DIR/"
else
  git clone --depth 1 https://github.com/Pinou007/Aizgere.git "$APP_DIR/_repo"
  cp -R "$APP_DIR/_repo/.source/"* "$APP_DIR/"
  rm -rf "$APP_DIR/_repo"
fi

cd "$APP_DIR"
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

echo "Aizgere installed in $APP_DIR"
echo "Run with: $APP_DIR/.venv/bin/python $APP_DIR/main.py --show"
