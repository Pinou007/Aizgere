#!/usr/bin/env bash
# VoiceAgent — macOS Startup (LaunchAgent)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAUNCH_AGENTS="${HOME}/Library/LaunchAgents"
PLIST_FILE="${LAUNCH_AGENTS}/com.pinou007.voiceagent.plist"

mkdir -p "${LAUNCH_AGENTS}"

cat > "${PLIST_FILE}" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.pinou007.voiceagent</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/python3</string>
    <string>${SCRIPT_DIR}/main.py</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <false/>
  <key>StandardErrorPath</key>
  <string>${HOME}/.voiceagent.stderr.log</string>
  <key>StandardOutPath</key>
  <string>${HOME}/.voiceagent.stdout.log</string>
</dict>
</plist>
EOF

launchctl unload "${PLIST_FILE}" 2>/dev/null || true
launchctl load "${PLIST_FILE}"
echo "VoiceAgent LaunchAgent installed and loaded."
