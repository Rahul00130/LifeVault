param([Parameter(Mandatory)][ValidateSet('check','start','stop')][string]$Action)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location (Join-Path $root 'backend')
try {
    & (Join-Path $root '.venv\Scripts\python.exe') -m app.core.production $Action
    if ($LASTEXITCODE) { throw 'Production command did not complete.' }
} finally { Pop-Location }
