param([Parameter(Mandatory)][ValidateSet('schedule','delivery')][string]$Mode)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if ($env:APP_ENV -ne 'production') { throw 'A production service environment is required.' }
foreach ($file in '.env','.env.auth','.env.migration') {
    if (Test-Path -LiteralPath (Join-Path $root $file)) { throw 'Keep development environment files outside the release.' }
}
& (Join-Path $PSScriptRoot 'production.ps1') check
Push-Location (Join-Path $root 'backend')
try {
    & (Join-Path $root '.venv\Scripts\python.exe') -m app.workers.reminders $Mode
    if ($LASTEXITCODE) { throw "Reminder worker $Mode failed." }
} finally { Pop-Location }
