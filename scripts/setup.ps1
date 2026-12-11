[CmdletBinding()]
param([switch]$IncludeBrowser, [switch]$SkipFrontendInstall)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
foreach ($name in 'python.exe', 'node.exe', 'npm.cmd') {
    if (-not (Get-Command $name -ErrorAction SilentlyContinue)) { throw "Required command '$name' is missing." }
}
Push-Location $root
try {
    $python = Join-Path $root '.venv/Scripts/python.exe'
    if (-not (Test-Path $python)) {
        $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
        $python312 = $false
        if ($launcher) {
            $python312 = [bool]((& $launcher.Source -0p) -match '\b3\.12(?:\s|[-*])')
        }
        if ($python312) { py.exe -3.12 -m venv .venv }
        else { python.exe -m venv .venv }
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the virtual environment.' }
    }
    & $python -m pip install -r backend/requirements-dev.txt
    if ($LASTEXITCODE -ne 0) { throw 'Python dependency installation failed.' }
    if (-not (Test-Path -LiteralPath '.env')) {
        [System.IO.File]::Copy((Join-Path $root '.env.example'), (Join-Path $root '.env'), $false)
    }
    Set-Location backend
    & $python -m app.core.native_checks storage
    if ($LASTEXITCODE -ne 0) { throw 'Could not prepare private native storage.' }
    Set-Location (Join-Path $root 'frontend')
    if (-not $SkipFrontendInstall) {
        npm.cmd ci
        if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
    }
    if ($IncludeBrowser) {
        npm.cmd exec -- playwright install chromium
        if ($LASTEXITCODE -ne 0) { throw 'Playwright Chromium installation failed.' }
    }
} finally { Pop-Location }
