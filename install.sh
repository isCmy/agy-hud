#!/usr/bin/env bash
# One-click installer for agy-hud on macOS / Linux
# Remote one-liner:
#   curl -fsSL https://raw.githubusercontent.com/isCmy/agy-hud/main/install.sh | bash
set -euo pipefail

REPO="${AGY_HUD_REPO:-isCmy/agy-hud}"
BRANCH="${AGY_HUD_BRANCH:-main}"
FORCE_CONFIG="${AGY_HUD_FORCE_CONFIG:-0}"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[agy-hud] Error: python3 not found in PATH." >&2
  exit 1
fi

AGY_DIR="$HOME/.gemini/antigravity-cli"
HUD_DIR="$AGY_DIR/hud"
SETTINGS_PATH="$AGY_DIR/settings.json"
mkdir -p "$HUD_DIR"

SCRIPT_DIR=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi

if [ -n "$SCRIPT_DIR" ] && [ -f "$SCRIPT_DIR/statusline.py" ]; then
  cp "$SCRIPT_DIR/statusline.py" "$HUD_DIR/statusline.py"
  if [ "$FORCE_CONFIG" = "1" ] || [ ! -f "$HUD_DIR/config.json" ]; then
    [ -f "$SCRIPT_DIR/config.json" ] && cp "$SCRIPT_DIR/config.json" "$HUD_DIR/config.json"
  fi
  echo "[agy-hud] Installed from local folder -> $HUD_DIR"
else
  if [[ -z "$REPO" || ! "$REPO" =~ ^[^/[:space:]]+/[^/[:space:]]+$ ]]; then
    echo "[agy-hud] Error: Set AGY_HUD_REPO in 'owner/repo' format." >&2
    exit 1
  fi
  RAW_BASE="https://raw.githubusercontent.com/$REPO/$BRANCH"
  curl -fsSL "$RAW_BASE/statusline.py" -o "$HUD_DIR/statusline.py"
  if [ "$FORCE_CONFIG" = "1" ] || [ ! -f "$HUD_DIR/config.json" ]; then
    curl -fsSL "$RAW_BASE/config.json" -o "$HUD_DIR/config.json"
  fi
  echo "[agy-hud] Downloaded from GitHub ($REPO@$BRANCH) -> $HUD_DIR"
fi

chmod +x "$HUD_DIR/statusline.py"

if [ -f "$SETTINGS_PATH" ]; then
  cp "$SETTINGS_PATH" "$SETTINGS_PATH.bak.$(date +%Y%m%d-%H%M%S)"
fi

python3 - "$SETTINGS_PATH" "$HUD_DIR/statusline.py" <<'PY'
import json, os, sys
settings_path, script_path = sys.argv[1], sys.argv[2]
data = {}
if os.path.isfile(settings_path):
    with open(settings_path, "r", encoding="utf-8") as f:
        data = json.load(f)
# Note: agy splits statusLine.command on whitespace without shell quote stripping,
# so do not wrap script_path in literal quotes.
data["statusLine"] = {
    "type": "command",
    "command": f"python3 -X utf8 {script_path}",
    "padding": 0,
    "enabled": True,
    "stack_with_default": False,
}
data["title"] = {
    "type": "command",
    "command": f"python3 -X utf8 {script_path} --title",
    "enabled": True,
}
data["usageIndicators"] = []
with open(settings_path, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2, ensure_ascii=False)
    f.write("\n")
PY

echo "[agy-hud] Updated $SETTINGS_PATH (statusLine + title)"
echo "[agy-hud] Running self-test..."
python3 -X utf8 "$HUD_DIR/statusline.py" --test
echo ""
echo "[agy-hud] Done! Run '/statusline on' and '/title on' in agy CLI (or restart agy)."
