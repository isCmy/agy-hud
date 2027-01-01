#!/usr/bin/env bash
# One-click installer for agy-hud on macOS / Linux
# Remote one-liner:
#   curl -fsSL https://raw.githubusercontent.com/isCmy/agy-hud/main/install.sh | bash
set -euo pipefail

REPO="${AGY_HUD_REPO:-isCmy/agy-hud}"
BRANCH="${AGY_HUD_BRANCH:-main}"
FORCE_CONFIG="${AGY_HUD_FORCE_CONFIG:-0}"
NO_AUTO_TITLE="${AGY_HUD_NO_AUTO_TITLE:-0}"

for arg in "$@"; do
  case "$arg" in
    --force-config) FORCE_CONFIG="1" ;;
    --no-auto-title) NO_AUTO_TITLE="1" ;;
  esac
done

if ! command -v python3 >/dev/null 2>&1; then
  echo "[agy-hud] Error: python3 not found in PATH." >&2
  exit 1
fi

AGY_DIR="$HOME/.gemini/antigravity-cli"
HUD_DIR="$AGY_DIR/hud"
SETTINGS_PATH="$AGY_DIR/settings.json"
CONFIG_DIR="$HOME/.gemini/config"
HOOKS_PATH="$CONFIG_DIR/hooks.json"

mkdir -p "$HUD_DIR"
if [ "$NO_AUTO_TITLE" != "1" ]; then
  mkdir -p "$CONFIG_DIR"
fi

SCRIPT_DIR=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi

if [ -n "$SCRIPT_DIR" ] && [ -f "$SCRIPT_DIR/statusline.py" ]; then
  cp "$SCRIPT_DIR/statusline.py" "$HUD_DIR/statusline.py"
  [ -f "$SCRIPT_DIR/auto_title.py" ] && cp "$SCRIPT_DIR/auto_title.py" "$HUD_DIR/auto_title.py"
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
  curl -fsSL "$RAW_BASE/auto_title.py" -o "$HUD_DIR/auto_title.py"
  if [ "$FORCE_CONFIG" = "1" ] || [ ! -f "$HUD_DIR/config.json" ]; then
    curl -fsSL "$RAW_BASE/config.json" -o "$HUD_DIR/config.json"
  fi
  echo "[agy-hud] Downloaded from GitHub ($REPO@$BRANCH) -> $HUD_DIR"
fi

chmod +x "$HUD_DIR/statusline.py"
[ -f "$HUD_DIR/auto_title.py" ] && chmod +x "$HUD_DIR/auto_title.py"

STAMP="$(date +%Y%m%d-%H%M%S)"
if [ -f "$SETTINGS_PATH" ]; then
  cp "$SETTINGS_PATH" "$SETTINGS_PATH.bak.$STAMP"
fi
if [ "$NO_AUTO_TITLE" != "1" ] && [ -f "$HOOKS_PATH" ]; then
  cp "$HOOKS_PATH" "$HOOKS_PATH.bak.$STAMP"
fi

ENABLE_AUTO_TITLE="1"
[ "$NO_AUTO_TITLE" = "1" ] && ENABLE_AUTO_TITLE="0"

python3 - "$SETTINGS_PATH" "$HOOKS_PATH" "$HUD_DIR/statusline.py" "$HUD_DIR/auto_title.py" "$ENABLE_AUTO_TITLE" <<'PY'
import json, os, sys

settings_path, hooks_path, script_path, auto_title_path, enable_flag = sys.argv[1:6]
enable_auto_title = (enable_flag == "1")
py_cmd = "python3 -X utf8"

data = {}
if os.path.isfile(settings_path):
    with open(settings_path, "r", encoding="utf-8-sig") as f:
        loaded = json.load(f)
    if isinstance(loaded, dict):
        data = loaded

# Note: agy splits statusLine.command on whitespace without shell quote stripping,
# so do not wrap script_path in literal quotes.
data["statusLine"] = {
    "type": "command",
    "command": f"{py_cmd} {script_path}",
    "padding": 0,
    "enabled": True,
    "stack_with_default": False,
}
data["title"] = {
    "type": "command",
    "command": f"{py_cmd} {script_path} --title",
    "enabled": True,
}
data["usageIndicators"] = []

auto_arg = f'"{auto_title_path}"' if " " in auto_title_path else auto_title_path
allow_rule = f"command({py_cmd} {auto_arg} --set)"

if enable_auto_title:
    perms = data.get("permissions")
    if not isinstance(perms, dict):
        perms = {}
    allow = perms.get("allow")
    if not isinstance(allow, list):
        allow = []
    allow = [
        item for item in allow
        if not (isinstance(item, str) and ("hud/auto_title.py" in item and "--set" in item))
    ]
    allow.append(allow_rule)
    perms["allow"] = allow
    data["permissions"] = perms

with open(settings_path, "w", encoding="utf-8", newline="\n") as f:
    json.dump(data, f, indent=2, ensure_ascii=False)
    f.write("\n")

if enable_auto_title:
    hooks = {}
    if os.path.isfile(hooks_path):
        with open(hooks_path, "r", encoding="utf-8-sig") as f:
            loaded = json.load(f)
        if isinstance(loaded, dict):
            hooks = loaded

    hooks["agy-auto-title"] = {
        "SessionStart": [
            {
                "type": "command",
                "command": f"{py_cmd} {auto_arg} --hook --py python3",
                "timeout": 5,
            }
        ]
    }
    with open(hooks_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(hooks, f, indent=2, ensure_ascii=False)
        f.write("\n")
PY

if [ "$ENABLE_AUTO_TITLE" = "1" ]; then
  echo "[agy-hud] Updated $SETTINGS_PATH (statusLine + title + permissions)"
  echo "[agy-hud] Updated $HOOKS_PATH (SessionStart auto-title hook)"
else
  echo "[agy-hud] Updated $SETTINGS_PATH (statusLine + title; auto-title skipped)"
fi

echo "[agy-hud] Running self-test..."
python3 -X utf8 "$HUD_DIR/statusline.py" --test
[ -f "$HUD_DIR/auto_title.py" ] && python3 -X utf8 "$HUD_DIR/auto_title.py" --test
echo ""
echo "[agy-hud] Done! Run '/statusline on' and '/title on' in agy CLI (or restart agy)."
