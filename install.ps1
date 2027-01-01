<#
.SYNOPSIS
    One-click installer for agy-hud (statusline HUD, terminal title sync & auto session naming) on Windows.
.DESCRIPTION
    Supports both local execution (.\install.ps1) and remote one-liner:
      irm https://raw.githubusercontent.com/isCmy/agy-hud/main/install.ps1 | iex
    Installs into ~/.gemini/antigravity-cli/hud/ and safely merges settings.json and hooks.json.
#>
param(
    [string]$Repo = $(if ($env:AGY_HUD_REPO) { $env:AGY_HUD_REPO } else { "isCmy/agy-hud" }),
    [string]$Branch = $(if ($env:AGY_HUD_BRANCH) { $env:AGY_HUD_BRANCH } else { "main" }),
    [switch]$ForceConfig,
    [switch]$NoAutoTitle
)

$ErrorActionPreference = "Stop"

$enableAutoTitle = -not ($NoAutoTitle -or ($env:AGY_HUD_NO_AUTO_TITLE -eq "1"))

# 1. Detect Python 3
$pyCmd = $null
$pyExe = $null
foreach ($candidate in @("python", "python3")) {
    $found = Get-Command $candidate -ErrorAction SilentlyContinue
    if ($found) {
        try {
            $ver = & $found.Source -c "import sys; print(sys.version_info.major)" 2>$null
            if ($ver -eq "3") {
                $pyCmd = "$candidate -X utf8"
                $pyExe = $found.Source
                break
            }
        } catch {}
    }
}
if (-not $pyCmd) {
    $pyLauncher = Get-Command "py" -ErrorAction SilentlyContinue
    if ($pyLauncher) {
        $pyCmd = "py -3 -X utf8"
        $pyExe = $pyLauncher.Source
    }
}
if (-not $pyCmd) {
    Write-Error "Python 3 not found in PATH. Please install Python 3 first (e.g. winget install Python.Python.3.12)."
    exit 1
}

function Invoke-DetectedPython {
    param(
        [string[]]$PyArgs,
        [string]$StdinCode = ""
    )
    if (-not [string]::IsNullOrEmpty($StdinCode)) {
        if ($pyCmd.StartsWith("py ")) {
            $StdinCode | & py -3 -X utf8 - @PyArgs
        } else {
            $StdinCode | & $pyExe -X utf8 - @PyArgs
        }
    } else {
        if ($pyCmd.StartsWith("py ")) {
            & py -3 -X utf8 @PyArgs
        } else {
            & $pyExe -X utf8 @PyArgs
        }
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Python helper exited with code $LASTEXITCODE"
    }
}

# 2. Prepare target directories
$agyDir = Join-Path $HOME ".gemini\antigravity-cli"
$hudDir = Join-Path $agyDir "hud"
$settingsPath = Join-Path $agyDir "settings.json"
$configDir = Join-Path $HOME ".gemini\config"
$hooksPath = Join-Path $configDir "hooks.json"

New-Item -ItemType Directory -Path $hudDir -Force | Out-Null
if ($enableAutoTitle) {
    New-Item -ItemType Directory -Path $configDir -Force | Out-Null
}

# 3. Copy locally or download from GitHub
$localScript = if ($PSScriptRoot) { Join-Path $PSScriptRoot "statusline.py" } else { "" }
$localAutoTitle = if ($PSScriptRoot) { Join-Path $PSScriptRoot "auto_title.py" } else { "" }
$localConfig = if ($PSScriptRoot) { Join-Path $PSScriptRoot "config.json" } else { "" }
$dstScript = Join-Path $hudDir "statusline.py"
$dstAutoTitle = Join-Path $hudDir "auto_title.py"
$dstConfig = Join-Path $hudDir "config.json"

if ($localScript -and (Test-Path $localScript)) {
    Copy-Item -Path $localScript -Destination $dstScript -Force
    if (Test-Path $localAutoTitle) {
        Copy-Item -Path $localAutoTitle -Destination $dstAutoTitle -Force
    }
    if ($ForceConfig -or -not (Test-Path $dstConfig)) {
        if (Test-Path $localConfig) {
            Copy-Item -Path $localConfig -Destination $dstConfig -Force
        }
    }
    Write-Host "[agy-hud] Installed from local folder -> $hudDir" -ForegroundColor Cyan
} else {
    if ([string]::IsNullOrWhiteSpace($Repo) -or $Repo -notmatch '^[^/\s]+/[^/\s]+$') {
        Write-Error "Remote install requires a valid GitHub repo in 'owner/repo' format. Set `$env:AGY_HUD_REPO='user/repo'."
        exit 1
    }
    $rawBase = "https://raw.githubusercontent.com/$Repo/$Branch"
    Invoke-WebRequest -Uri "$rawBase/statusline.py" -OutFile $dstScript -UseBasicParsing
    Invoke-WebRequest -Uri "$rawBase/auto_title.py" -OutFile $dstAutoTitle -UseBasicParsing
    if ($ForceConfig -or -not (Test-Path $dstConfig)) {
        Invoke-WebRequest -Uri "$rawBase/config.json" -OutFile $dstConfig -UseBasicParsing
    }
    Write-Host "[agy-hud] Downloaded from GitHub ($Repo@$Branch) -> $hudDir" -ForegroundColor Cyan
}

# 4. Backup and safely merge settings.json & hooks.json via Python (UTF-8 without BOM)
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
if (Test-Path $settingsPath) {
    Copy-Item -Path $settingsPath -Destination "$settingsPath.bak.$stamp" -Force
}
if ($enableAutoTitle -and (Test-Path $hooksPath)) {
    Copy-Item -Path $hooksPath -Destination "$hooksPath.bak.$stamp" -Force
}

$mergeCode = @'
import json, os, sys

settings_path, hooks_path, py_cmd, script_path, auto_title_path, enable_flag = sys.argv[1:7]
enable_auto_title = (enable_flag == "1")

# 1) Merge settings.json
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

auto_posix = auto_title_path.replace("\\", "/")
auto_arg = f'"{auto_posix}"' if " " in auto_posix else auto_posix
allow_rule = f"command({py_cmd} {auto_arg} --set)"

if enable_auto_title:
    perms = data.get("permissions")
    if not isinstance(perms, dict):
        perms = {}
    allow = perms.get("allow")
    if not isinstance(allow, list):
        allow = []
    # Deduplicate prior agy-hud auto_title rules while keeping all other user rules
    allow = [
        item for item in allow
        if not (isinstance(item, str) and ("hud/auto_title.py" in item.replace("\\", "/") and "--set" in item))
    ]
    allow.append(allow_rule)
    perms["allow"] = allow
    data["permissions"] = perms

with open(settings_path, "w", encoding="utf-8", newline="\n") as f:
    json.dump(data, f, indent=2, ensure_ascii=False)
    f.write("\n")

# 2) Merge ~/.gemini/config/hooks.json
if enable_auto_title:
    hooks = {}
    if os.path.isfile(hooks_path):
        with open(hooks_path, "r", encoding="utf-8-sig") as f:
            loaded = json.load(f)
        if isinstance(loaded, dict):
            hooks = loaded

    py_token = "py3" if py_cmd.startswith("py ") else ("python3" if py_cmd.startswith("python3") else "python")
    hooks["agy-auto-title"] = {
        "SessionStart": [
            {
                "type": "command",
                "command": f"{py_cmd} {auto_arg} --hook --py {py_token}",
                "timeout": 5,
            }
        ]
    }
    with open(hooks_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(hooks, f, indent=2, ensure_ascii=False)
        f.write("\n")
'@

$enableStr = if ($enableAutoTitle) { "1" } else { "0" }
Invoke-DetectedPython -StdinCode $mergeCode -PyArgs @($settingsPath, $hooksPath, $pyCmd, $dstScript, $dstAutoTitle, $enableStr)

if ($enableAutoTitle) {
    Write-Host "[agy-hud] Updated $settingsPath (statusLine + title + permissions)" -ForegroundColor Green
    Write-Host "[agy-hud] Updated $hooksPath (SessionStart auto-title hook)" -ForegroundColor Green
} else {
    Write-Host "[agy-hud] Updated $settingsPath (statusLine + title; auto-title skipped)" -ForegroundColor Green
}

# 5. Smoke test
Write-Host "[agy-hud] Running self-test..." -ForegroundColor Yellow
Invoke-DetectedPython -PyArgs @($dstScript, "--test")
if (Test-Path $dstAutoTitle) {
    Invoke-DetectedPython -PyArgs @($dstAutoTitle, "--test")
}
Write-Host "`n[agy-hud] Done! Run '/statusline on' and '/title on' in agy CLI (or restart agy)." -ForegroundColor Green
