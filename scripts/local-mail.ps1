param([switch]$Demo)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$mode = if ($Demo) { 'demo-mail' } else { 'mail' }
& (Join-Path $root '.venv/Scripts/python.exe') (Join-Path $PSScriptRoot 'local_tools.py') $mode
if ($LASTEXITCODE -ne 0) { throw 'Unable to open local verification mail.' }
