#!/usr/bin/env bash
# Uninstall agy-hud (statusLine, title, auto-title hook & permission rule) from Antigravity CLI on macOS / Linux
set -euo pipefail

AGY_DIR="$HOME/.gemini/antigravity-cli"
HUD_DIR="$AGY_DIR/hud"
SETTINGS_PATH="$AGY_DIR/settings.json"
HOOKS_PATH="$HOME/.gemini/config/hooks.json"

if command -v python3 >/dev/null 2>&1; then
  python3 - "$SETTINGS_PATH" "$HOOKS_PATH" <<'PY'
import json, os, sys

settings_path, hooks_path = sys.argv[1:3]

if os.path.isfile(settings_path):
    with open(settings_path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if isinstance(data, dict):
        removed = []
        for key in ("statusLine", "title"):
            if key in data:
                del data[key]
                removed.append(key)
        perms = data.get("permissions")
        if isinstance(perms, dict) and isinstance(perms.get("allow"), list):
            orig = perms["allow"]
            filtered = [
                item for item in orig
                if not (isinstance(item, str) and ("hud/auto_title.py" in item and "--set" in item))
            ]
            if len(filtered) != len(orig):
                removed.append("permissions.allow(auto_title)")
                if filtered:
                    perms["allow"] = filtered
                else:
                    del perms["allow"]
                if not perms:
                    del data["permissions"]
        if removed:
            with open(settings_path, "w", encoding="utf-8", newline="\n") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
                f.write("\n")
            print(f"[agy-hud] Removed {', '.join(removed)} from {settings_path}")

if os.path.isfile(hooks_path):
    with open(hooks_path, "r", encoding="utf-8-sig") as f:
        hooks = json.load(f)
    if isinstance(hooks, dict) and "agy-auto-title" in hooks:
        del hooks["agy-auto-title"]
        with open(hooks_path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(hooks, f, indent=2, ensure_ascii=False)
            f.write("\n")
        print(f"[agy-hud] Removed agy-auto-title hook from {hooks_path}")
PY
fi

if [ -d "$HUD_DIR" ]; then
  rm -rf "$HUD_DIR"
  echo "[agy-hud] Removed $HUD_DIR"
fi

echo "[agy-hud] Uninstalled. Restart agy CLI to revert to built-in status line."
