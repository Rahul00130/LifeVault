$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Run scripts/setup.ps1 first.' }
Get-Service -Name '*postgres*' -ErrorAction SilentlyContinue | Select-Object Name, Status
Push-Location (Join-Path $root 'backend')
try {
    & $python -m app.core.native_checks database
    if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL verification failed. Check the service, ignored .env, and LifeVault application role.' }
} finally { Pop-Location }
