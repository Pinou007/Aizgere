#!/usr/bin/env bash
# VoiceAgent — Linux Build Script
# Builds a standalone Linux executable bundle using PyInstaller.
# Usage: ./build_linux.sh

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_DIR="$ROOT_DIR/.source"
VENV_DIR="$SRC_DIR/.venv-linux"
DIST_DIR="$ROOT_DIR/dist/linux"
WORK_DIR="$ROOT_DIR/build/linux"

echo "=========================================="
echo "  VoiceAgent — Linux Build (PyInstaller)"
echo "=========================================="

if ! command -v python3 >/dev/null 2>&1; then
    echo "[ERROR] python3 not found. Please install Python 3.10+."
    exit 1
fi

if [ ! -d "$VENV_DIR" ]; then
    echo "[1/4] Creating Linux virtual environment (.venv-linux)..."
    python3 -m venv "$VENV_DIR"
else
    echo "[1/4] Using existing .venv-linux..."
fi

# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"

echo "[2/4] Installing / verifying dependencies..."
python -m pip install --upgrade pip --quiet
pip install -r "$SRC_DIR/requirements.txt" --quiet
pip install pyinstaller --quiet

echo "[3/4] Cleaning previous Linux build..."
rm -rf "$DIST_DIR" "$WORK_DIR"

echo "[4/4] Compiling VoiceAgent for Linux..."
cd "$SRC_DIR"
pyinstaller --clean --noconfirm \
    --distpath "$DIST_DIR" \
    --workpath "$WORK_DIR" \
    build.spec

echo ""
echo "[OK] Linux build complete!"
echo "     Executable: $DIST_DIR/Aizgere/Aizgere"
cp -f "$ROOT_DIR/install_aizgere_linux.sh" "$DIST_DIR/"
cp -f "$ROOT_DIR/.documentation/CONDITIONS_UTILISATION_RGPD.md" "$DIST_DIR/"
