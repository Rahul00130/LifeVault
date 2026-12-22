param(
    [Parameter(Mandatory)][ValidateSet('backup','verify','restore-staging')][string]$Operation,
    [Parameter(Mandatory)][string]$Snapshot,
    [string]$Storage, [string]$Keys,
    [string]$Bin = 'C:\Program Files\PostgreSQL\19\bin'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$parameters = @($Operation,$Snapshot)
if ($Operation -ne 'verify') {
    if (!$Storage -or !$Keys) { throw 'Specify independent storage and key registry paths.' }
    $parameters += @('--storage',$Storage,'--keys',$Keys,'--bin',$Bin)
}
Push-Location (Join-Path $root 'backend')
try {
    & (Join-Path $root '.venv\Scripts\python.exe') -m app.core.snapshot_cli @parameters
    if ($LASTEXITCODE) { throw 'Snapshot operation did not complete.' }
} finally { Pop-Location }
