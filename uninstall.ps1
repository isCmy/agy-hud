<#
.SYNOPSIS
    Uninstall agy-hud (statusLine, title, auto-title hook & permission rule) from Antigravity CLI on Windows.
#>
$ErrorActionPreference = "Stop"

$agyDir = Join-Path $HOME ".gemini\antigravity-cli"
$hudDir = Join-Path $agyDir "hud"
$settingsPath = Join-Path $agyDir "settings.json"
$hooksPath = Join-Path $HOME ".gemini\config\hooks.json"

$pyExe = $null
foreach ($candidate in @("python", "python3")) {
    $found = Get-Command $candidate -ErrorAction SilentlyContinue
    if ($found) {
        try {
            $ver = & $found.Source -c "import sys; print(sys.version_info.major)" 2>$null
            if ($ver -eq "3") { $pyExe = $found.Source; break }
        } catch {}
    }
}

$cleanupCode = @'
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
                if not (isinstance(item, str) and ("hud/auto_title.py" in item.replace("\\", "/") and "--set" in item))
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
        else:
            print(f"[agy-hud] No agy-hud entries found in {settings_path}")

if os.path.isfile(hooks_path):
    with open(hooks_path, "r", encoding="utf-8-sig") as f:
        hooks = json.load(f)
    if isinstance(hooks, dict) and "agy-auto-title" in hooks:
        del hooks["agy-auto-title"]
        with open(hooks_path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(hooks, f, indent=2, ensure_ascii=False)
            f.write("\n")
        print(f"[agy-hud] Removed agy-auto-title hook from {hooks_path}")
'@

if ($pyExe) {
    $cleanupCode | & $pyExe -X utf8 - $settingsPath $hooksPath
} elseif (Get-Command "py" -ErrorAction SilentlyContinue) {
    $cleanupCode | & py -3 -X utf8 - $settingsPath $hooksPath
} else {
    Write-Warning "Python 3 not found; skipping JSON cleanup of settings.json and hooks.json."
}

if (Test-Path $hudDir) {
    Remove-Item -Path $hudDir -Recurse -Force
    Write-Host "[agy-hud] Removed $hudDir" -ForegroundColor Cyan
}

Write-Host "[agy-hud] Uninstalled. Restart agy CLI to revert to built-in status line." -ForegroundColor Green
