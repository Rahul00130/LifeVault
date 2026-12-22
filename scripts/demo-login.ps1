$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
& (Join-Path $root '.venv/Scripts/python.exe') (Join-Path $PSScriptRoot 'local_tools.py') demo
if ($LASTEXITCODE -ne 0) { throw 'Start the demo once before copying its password.' }
