#!/usr/bin/env bash
# Uninstall agy-hud from Antigravity CLI on macOS / Linux
set -euo pipefail

AGY_DIR="$HOME/.gemini/antigravity-cli"
HUD_DIR="$AGY_DIR/hud"
SETTINGS_PATH="$AGY_DIR/settings.json"

if [ -f "$SETTINGS_PATH" ] && command -v python3 >/dev/null 2>&1; then
  python3 - "$SETTINGS_PATH" <<'PY'
import json, sys
p = sys.argv[1]
with open(p, "r", encoding="utf-8") as f:
    data = json.load(f)
removed = []
for key in ("statusLine", "title"):
    if key in data:
        del data[key]
        removed.append(key)
if removed:
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"[agy-hud] Removed {', '.join(removed)} from {p}")
PY
fi

if [ -d "$HUD_DIR" ]; then
  rm -rf "$HUD_DIR"
  echo "[agy-hud] Removed $HUD_DIR"
fi

echo "[agy-hud] Uninstalled. Restart agy CLI to revert to built-in status line."
