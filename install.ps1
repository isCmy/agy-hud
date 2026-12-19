<#
.SYNOPSIS
    One-click installer for agy-hud (Gemini & Antigravity style statusline) on Windows.
.DESCRIPTION
    Supports both local execution (.\install.ps1) and remote one-liner:
      irm https://raw.githubusercontent.com/isCmy/agy-hud/main/install.ps1 | iex
    Installs into ~/.gemini/antigravity-cli/hud/ and safely merges statusLine into settings.json.
#>
param(
    [string]$Repo = $(if ($env:AGY_HUD_REPO) { $env:AGY_HUD_REPO } else { "isCmy/agy-hud" }),
    [string]$Branch = $(if ($env:AGY_HUD_BRANCH) { $env:AGY_HUD_BRANCH } else { "main" }),
    [switch]$ForceConfig
)

$ErrorActionPreference = "Stop"

# 1. Detect Python 3
$pyCmd = $null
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

# 2. Prepare target directory
$agyDir = Join-Path $HOME ".gemini\antigravity-cli"
$hudDir = Join-Path $agyDir "hud"
$settingsPath = Join-Path $agyDir "settings.json"
New-Item -ItemType Directory -Path $hudDir -Force | Out-Null

# 3. Copy locally or download from GitHub
$localScript = if ($PSScriptRoot) { Join-Path $PSScriptRoot "statusline.py" } else { "" }
$localConfig = if ($PSScriptRoot) { Join-Path $PSScriptRoot "config.json" } else { "" }
$dstScript = Join-Path $hudDir "statusline.py"
$dstConfig = Join-Path $hudDir "config.json"

if ($localScript -and (Test-Path $localScript)) {
    Copy-Item -Path $localScript -Destination $dstScript -Force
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
    if ($ForceConfig -or -not (Test-Path $dstConfig)) {
        Invoke-WebRequest -Uri "$rawBase/config.json" -OutFile $dstConfig -UseBasicParsing
    }
    Write-Host "[agy-hud] Downloaded from GitHub ($Repo@$Branch) -> $hudDir" -ForegroundColor Cyan
}

# 4. Backup and safely merge settings.json
if (Test-Path $settingsPath) {
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    Copy-Item -Path $settingsPath -Destination "$settingsPath.bak.$stamp" -Force
    $settings = Get-Content -Path $settingsPath -Raw -Encoding UTF8 | ConvertFrom-Json
} else {
    $settings = [PSCustomObject]@{}
}

# Note: agy splits statusLine.command on whitespace without shell quote stripping,
# so do not wrap $dstScript in literal quotes.
$statusLineObj = [PSCustomObject]@{
    type               = "command"
    command            = "$pyCmd $dstScript"
    padding            = 0
    enabled            = $true
    stack_with_default = $false
}

if ($settings.PSObject.Properties.Name -contains "statusLine") {
    $settings.statusLine = $statusLineObj
} else {
    $settings | Add-Member -NotePropertyName "statusLine" -NotePropertyValue $statusLineObj
}

$titleObj = [PSCustomObject]@{
    type    = "command"
    command = "$pyCmd $dstScript --title"
    enabled = $true
}

if ($settings.PSObject.Properties.Name -contains "title") {
    $settings.title = $titleObj
} else {
    $settings | Add-Member -NotePropertyName "title" -NotePropertyValue $titleObj
}

if ($settings.PSObject.Properties.Name -contains "usageIndicators") {
    $settings.usageIndicators = @()
} else {
    $settings | Add-Member -NotePropertyName "usageIndicators" -NotePropertyValue @()
}

$settings | ConvertTo-Json -Depth 10 | Set-Content -Path $settingsPath -Encoding UTF8
Write-Host "[agy-hud] Updated $settingsPath (statusLine + title)" -ForegroundColor Green

# 5. Smoke test
Write-Host "[agy-hud] Running self-test..." -ForegroundColor Yellow
if ($pyCmd.StartsWith("py ")) {
    & py -3 -X utf8 $dstScript --test
} else {
    & $pyExe -X utf8 $dstScript --test
}
Write-Host "`n[agy-hud] Done! Run '/statusline on' and '/title on' in agy CLI (or restart agy)." -ForegroundColor Green
