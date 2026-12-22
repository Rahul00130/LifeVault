$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
& (Join-Path $root '.venv/Scripts/python.exe') (Join-Path $PSScriptRoot 'local_tools.py') verify
if ($LASTEXITCODE -ne 0) { throw 'Could not verify the original pre-migration backup and key registry.' }
