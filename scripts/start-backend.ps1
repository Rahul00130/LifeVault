$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv/Scripts/python.exe'
if (-not (Test-Path $python)) { throw 'Run scripts/setup.ps1 to create the virtual environment.' }
$oldMigrationUrl = $env:MIGRATION_DATABASE_URL
$env:MIGRATION_DATABASE_URL = $null
Push-Location (Join-Path $root 'backend')
try {
    & $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --no-proxy-headers --no-access-log --no-server-header
    if ($LASTEXITCODE -ne 0) { throw 'Backend failed to start. Check configuration and port 8000.' }
} finally {
    $env:MIGRATION_DATABASE_URL = $oldMigrationUrl
    Pop-Location
}
