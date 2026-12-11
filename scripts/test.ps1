[CmdletBinding()]
param([switch]$Browser, [switch]$Postgres)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv/Scripts/python.exe'
if (-not (Test-Path $python)) { throw 'Run scripts/setup.ps1 first.' }
$previousPostgres = $env:LIFEVAULT_TEST_POSTGRES
if ($Postgres) { $env:LIFEVAULT_TEST_POSTGRES = '1' }
Push-Location (Join-Path $root 'backend')
try {
    & $python -m pytest
    if ($LASTEXITCODE -ne 0) { throw 'Backend tests failed.' }
    Set-Location (Join-Path $root 'frontend')
    foreach ($task in 'typecheck', 'lint', 'build') {
        npm.cmd run $task
        if ($LASTEXITCODE -ne 0) { throw "Frontend task '$task' failed." }
    }
    if ($Browser) {
        npm.cmd run test:e2e
        if ($LASTEXITCODE -ne 0) { throw 'Browser tests failed. Check browser installation and both local ports.' }
    }
} finally {
    $env:LIFEVAULT_TEST_POSTGRES = $previousPostgres
    Pop-Location
}
