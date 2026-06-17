#!/usr/bin/env bash
# setup.sh — Install the screenshot auto-renamer (Gemini version)
# Usage:  bash setup.sh YOUR_GEMINI_API_KEY
set -euo pipefail

# ── Helpers ───────────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
info()  { echo -e "${GREEN}✓${NC} $*"; }
warn()  { echo -e "${YELLOW}⚠${NC} $*"; }
error() { echo -e "${RED}✗${NC} $*" >&2; exit 1; }

# ── Args ──────────────────────────────────────────────────────────────────────
if [[ $# -lt 1 ]]; then
    echo "Usage: bash setup.sh YOUR_GEMINI_API_KEY"
    echo ""
    echo "Get a free key at: https://aistudio.google.com/app/apikey"
    exit 1
fi
API_KEY="$1"

# ── Paths ─────────────────────────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="$HOME/.screenshot-renamer"
SCRIPT_DST="$INSTALL_DIR/screenshot_renamer.py"
PLIST_NAME="com.user.screenshot-renamer.plist"
PLIST_DST="$HOME/Library/LaunchAgents/$PLIST_NAME"
LOGS_DIR="$HOME/Library/Logs/screenshot-renamer"

# ── Create directories ────────────────────────────────────────────────────────
mkdir -p "$INSTALL_DIR" "$LOGS_DIR" "$HOME/Library/LaunchAgents"
info "Created install directories"

# ── Install Python dependencies ───────────────────────────────────────────────
echo ""
# Run the service through Homebrew's bundled Python.app binary: macOS Full Disk
# Access accepts an .app bundle in its picker, but not the bare python3.12 symlink
# (and /usr/bin/python3 is actually Xcode's Python). Grant FDA to:
#   /opt/homebrew/opt/python@3.12/Frameworks/Python.framework/Versions/3.12/Resources/Python.app
PYTHON3_PATH="/opt/homebrew/opt/python@3.12/Frameworks/Python.framework/Versions/3.12/Resources/Python.app/Contents/MacOS/Python"
PIP_PYTHON="/opt/homebrew/opt/python@3.12/bin/python3.12"  # use the normal symlink for pip
echo "Installing Python dependencies (watchdog, google-generativeai, python-dotenv)…"
"$PIP_PYTHON" -m pip install --break-system-packages --quiet watchdog google-generativeai python-dotenv 2>&1 | grep -v "already satisfied" || true
info "Python packages installed"

# ── Copy script ───────────────────────────────────────────────────────────────
cp "$SCRIPT_DIR/screenshot_renamer.py" "$SCRIPT_DST"
chmod +x "$SCRIPT_DST"
info "Copied script → $SCRIPT_DST"

# ── Build plist ───────────────────────────────────────────────────────────────
# PYTHON3_PATH is set above to /usr/bin/python3

"$PYTHON3_PATH" - <<EOF
import re, pathlib

plist = pathlib.Path("$SCRIPT_DIR/$PLIST_NAME").read_text()

plist = re.sub(
    r'<string>/usr/bin/env</string>\s*<string>python3</string>\s*<string>SCRIPT_PATH_PLACEHOLDER</string>',
    f'<string>$PYTHON3_PATH</string>\n        <string>$SCRIPT_DST</string>',
    plist
)
plist = plist.replace("SCRIPT_PATH_PLACEHOLDER", "$SCRIPT_DST")
plist = plist.replace("LOGS_PATH_PLACEHOLDER", "$LOGS_DIR")
plist = plist.replace("YOUR_API_KEY_HERE", "$API_KEY")

pathlib.Path("$PLIST_DST").write_text(plist)
print("Plist written.")
EOF

info "Created LaunchAgent → $PLIST_DST"

# ── Load the agent ────────────────────────────────────────────────────────────
launchctl unload "$PLIST_DST" 2>/dev/null || true
launchctl load "$PLIST_DST"
info "LaunchAgent loaded — screenshot renamer is now running!"

echo ""
echo "────────────────────────────────────────────────"
echo "  ✅  All done! Take a screenshot to test it."
echo ""
echo "  Logs:     $LOGS_DIR/"
echo "  Script:   $SCRIPT_DST"
echo "  To stop:  launchctl unload $PLIST_DST"
echo "────────────────────────────────────────────────"
