#!/usr/bin/env bash
set -euo pipefail

APP_NAME="Aizgere"
FINISH_URL="http://l.pinou007.fr/Aizgere"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=================================================="
echo "  Installation de $APP_NAME v2.0.0 (Linux)"
echo "=================================================="
if [ -f "$SCRIPT_DIR/CONDITIONS_UTILISATION_RGPD.md" ]; then
    head -n 35 "$SCRIPT_DIR/CONDITIONS_UTILISATION_RGPD.md"
    echo "..."
fi

read -r -p "Acceptez-vous les Conditions d'utilisation et la Politique RGPD ? [o/N] " ans
case "${ans,,}" in
    o|oui|y|yes) ;;
    *) echo "Installation annulée."; exit 1 ;;
esac

DEFAULT_DIR="$HOME/.local/opt/Aizgere"
read -r -p "Dossier d'installation [$DEFAULT_DIR] : " custom_dir
INSTALL_DIR="${custom_dir:-$DEFAULT_DIR}"

mkdir -p "$INSTALL_DIR"
cp -a "$SCRIPT_DIR/Aizgere/." "$INSTALL_DIR/"
chmod +x "$INSTALL_DIR/Aizgere"

mkdir -p "$HOME/.local/share/applications"
cat > "$HOME/.local/share/applications/aizgere.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Aizgere
Comment=Assistant vocal IA bureau
Exec="$INSTALL_DIR/Aizgere" --show
Icon=$INSTALL_DIR/_internal/assets/icon.png
Terminal=false
Categories=Utility;AudioVideo;
EOF

read -r -p "Lancer Aizgere au démarrage de la session ? [O/n] " autostart
if [[ ! "${autostart,,}" =~ ^(n|non|no)$ ]]; then
    mkdir -p "$HOME/.config/autostart"
    cat > "$HOME/.config/autostart/aizgere.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Aizgere
Exec="$INSTALL_DIR/Aizgere"
X-GNOME-Autostart-enabled=true
EOF
fi

echo "[OK] Aizgere installé dans $INSTALL_DIR"
command -v xdg-open >/dev/null 2>&1 && xdg-open "$FINISH_URL" >/dev/null 2>&1 || true
