$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
& (Join-Path $root '.venv/Scripts/python.exe') (Join-Path $PSScriptRoot 'launch_local.py') stop
if ($LASTEXITCODE -ne 0) { throw 'LifeVault shutdown did not complete.' }
