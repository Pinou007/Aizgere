#!/usr/bin/env bash
# Aizgere v2.1.0 — Linux Direct & Local Installer
set -euo pipefail

APP_NAME="Aizgere"
APP_VERSION="2.1.0"
FINISH_URL="http://l.pinou007.fr/Aizgere"
REPO="Pinou007/Aizgere"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=================================================="
echo "  $APP_NAME v$APP_VERSION — Linux Installer"
echo "=================================================="

DEFAULT_DIR="$HOME/.local/opt/Aizgere"
read -r -p "Install directory [$DEFAULT_DIR]: " custom_dir </dev/tty || custom_dir=""
INSTALL_DIR="${custom_dir:-$DEFAULT_DIR}"
mkdir -p "$INSTALL_DIR"

if [ -d "$SCRIPT_DIR/Aizgere" ]; then
    cp -a "$SCRIPT_DIR/Aizgere/." "$INSTALL_DIR/"
else
    TMP_TAR="$(mktemp -t aizgere-linux-XXXXXX.tar.gz)"
    URL="https://github.com/$REPO/releases/latest/download/Aizgere-${APP_VERSION}-linux-x86_64.tar.gz"
    echo "Fetching $URL ..."
    if curl -fsSL "$URL" -o "$TMP_TAR"; then
        tar -xzf "$TMP_TAR" -C "$INSTALL_DIR" --strip-components=1 || tar -xzf "$TMP_TAR" -C "$INSTALL_DIR"
        rm -f "$TMP_TAR"
    else
        echo "No prebuilt Linux tarball on Release yet — cloning & building from source..."
        TMP_SRC="$(mktemp -d)"
        git clone --depth 1 "https://github.com/$REPO.git" "$TMP_SRC"
        "$TMP_SRC/build_linux.sh"
        cp -a "$TMP_SRC/dist/linux/Aizgere/." "$INSTALL_DIR/"
        rm -rf "$TMP_SRC"
    fi
fi

chmod +x "$INSTALL_DIR/Aizgere"
mkdir -p "$HOME/.local/share/applications"
cat > "$HOME/.local/share/applications/aizgere.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Aizgere
Comment=Open Source AI Voice Desktop Assistant
Exec="$INSTALL_DIR/Aizgere" --show
Icon=$INSTALL_DIR/_internal/assets/icon.png
Terminal=false
Categories=Utility;AudioVideo;
EOF

read -r -p "Launch Aizgere at session startup? [Y/n] " autostart </dev/tty || autostart="Y"
if [[ ! "${autostart,,}" =~ ^(n|no)$ ]]; then
    mkdir -p "$HOME/.config/autostart"
    cat > "$HOME/.config/autostart/aizgere.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Aizgere
Exec="$INSTALL_DIR/Aizgere"
X-GNOME-Autostart-enabled=true
EOF
fi

echo "[OK] Aizgere installed to $INSTALL_DIR"
command -v xdg-open >/dev/null 2>&1 && xdg-open "$FINISH_URL" >/dev/null 2>&1 || true
