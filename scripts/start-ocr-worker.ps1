$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Run scripts/setup.ps1 first.' }
$migrationUrl = $env:MIGRATION_DATABASE_URL
$env:MIGRATION_DATABASE_URL = $null
Push-Location (Join-Path $root 'backend')
try {
    & $python -m app.workers.ocr
    if ($LASTEXITCODE -ne 0) { throw 'OCR worker stopped. Verify database and key settings.' }
} finally {
    $env:MIGRATION_DATABASE_URL = $migrationUrl
    Pop-Location
}
