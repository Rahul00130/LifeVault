param([switch]$Demo,[switch]$Ocr,[switch]$Reminders)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Run scripts/setup.ps1 first.' }
if (-not (Get-Command node.exe -ErrorAction SilentlyContinue)) { throw 'Node.js is required.' }
[string[]]$runnerArgs = @()
if ($Demo) { $runnerArgs += '--demo' }
if ($Ocr -and -not $Demo) { Write-Warning 'Live OCR remains disabled. Use -Demo for PDF text extraction.' }
& $python (Join-Path $PSScriptRoot 'launch_local.py') start @runnerArgs
if ($LASTEXITCODE -ne 0) { throw 'LifeVault could not confirm readiness. See the stage and message above.' }
Write-Host 'Open http://127.0.0.1:5173/login'
