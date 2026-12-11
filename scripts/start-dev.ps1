$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Run scripts/setup.ps1 first.' }
if (-not (Get-Command node.exe -ErrorAction SilentlyContinue)) { throw 'Node.js is required.' }
& $python (Join-Path $PSScriptRoot 'dev_runner.py')
if ($LASTEXITCODE -ne 0) { throw 'Development services stopped with an error. Check the server output and ports 5173 and 8000.' }
