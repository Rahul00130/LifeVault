param([switch]$Ocr,[switch]$Reminders)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Run scripts/setup.ps1 first.' }
if (-not (Get-Command node.exe -ErrorAction SilentlyContinue)) { throw 'Node.js is required.' }
[string[]]$runnerArgs = @()
if ($Ocr) { $runnerArgs += '--ocr' }
if ($Reminders) { $runnerArgs += '--reminders' }
& $python (Join-Path $PSScriptRoot 'dev_runner.py') @runnerArgs
if ($LASTEXITCODE -ne 0) { throw 'Development services stopped with an error. Check the server output and ports 5173 and 8000.' }
