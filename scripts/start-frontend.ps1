$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location (Join-Path $root 'frontend')
try {
    if (-not (Test-Path node_modules)) { throw 'Run scripts/setup.ps1 to install frontend dependencies.' }
    npm.cmd run dev
    if ($LASTEXITCODE -ne 0) { throw 'Frontend startup failed. Check port 5173 and the Vite output.' }
} finally { Pop-Location }
