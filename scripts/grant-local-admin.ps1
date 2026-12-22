$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
& (Join-Path $root '.venv/Scripts/python.exe') (Join-Path $PSScriptRoot 'local_tools.py') admin
if ($LASTEXITCODE -ne 0) { throw 'Administrator provisioning did not complete.' }
