<#
.SYNOPSIS
    Uninstall agy-hud from Antigravity CLI on Windows.
#>
$ErrorActionPreference = "Stop"

$agyDir = Join-Path $HOME ".gemini\antigravity-cli"
$hudDir = Join-Path $agyDir "hud"
$settingsPath = Join-Path $agyDir "settings.json"

if (Test-Path $settingsPath) {
    $json = Get-Content -Path $settingsPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $changed = $false
    foreach ($key in @("statusLine", "title")) {
        if ($json.PSObject.Properties.Name -contains $key) {
            $json.PSObject.Properties.Remove($key)
            Write-Host "[agy-hud] Removed $key from $settingsPath" -ForegroundColor Cyan
            $changed = $true
        }
    }
    if ($changed) {
        $json | ConvertTo-Json -Depth 10 | Set-Content -Path $settingsPath -Encoding UTF8
    } else {
        Write-Host "[agy-hud] No statusLine/title entries found in $settingsPath" -ForegroundColor Yellow
    }
}

if (Test-Path $hudDir) {
    Remove-Item -Path $hudDir -Recurse -Force
    Write-Host "[agy-hud] Removed $hudDir" -ForegroundColor Cyan
}

Write-Host "[agy-hud] Uninstalled. Restart agy CLI to revert to built-in status line." -ForegroundColor Green
