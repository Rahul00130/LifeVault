[CmdletBinding()]
param([switch]$Browser, [switch]$Postgres)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv/Scripts/python.exe'
if (-not (Test-Path $python)) { throw 'Run scripts/setup.ps1 first.' }
$previousPostgres = $env:LIFEVAULT_TEST_POSTGRES
if ($Postgres -or $previousPostgres -eq '1' -or $env:LIFEVAULT_SCHEMA_TEST -eq '1') {
    @'
import os
from sqlalchemy import make_url
from sqlalchemy.exc import ArgumentError

def isolated(name):
    try:
        url = make_url(os.environ.get(name, ""))
    except (ArgumentError, ValueError):
        return False
    return (
        url.host in {"127.0.0.1", "localhost", "::1"}
        and url.database is not None
        and url.database.startswith("lifevault_test_")
    )

if not isolated("DATABASE_URL"):
    raise SystemExit("Set DATABASE_URL to an explicit loopback lifevault_test_ database before running database tests.")
if os.environ.get("LIFEVAULT_SCHEMA_TEST") == "1" and not isolated("MIGRATION_DATABASE_URL"):
    raise SystemExit("Set MIGRATION_DATABASE_URL to a loopback lifevault_test_ database before running schema tests.")

if os.environ.get("LIFEVAULT_SCHEMA_TEST") == "1":
    if not isolated("LIFEVAULT_ROTATION_DATABASE_URL"):
        raise SystemExit(
            "Configure a fresh, migrated disposable rotation database."
        )

    main = make_url(os.environ["DATABASE_URL"])
    migration = make_url(os.environ["MIGRATION_DATABASE_URL"])
    rotation = make_url(os.environ["LIFEVAULT_ROTATION_DATABASE_URL"])

    if not rotation.database.startswith("lifevault_test_rotation_"):
        raise SystemExit("Invalid rotation database name.")

    if rotation.username != "lifevault_app":
        raise SystemExit("Rotation database requires restricted runtime role.")

    if rotation.database in {main.database, migration.database}:
        raise SystemExit("Rotation database must be separate.")

    if (main.host, main.port, main.database) != (
        migration.host, migration.port, migration.database
    ):
        raise SystemExit("Runtime and migration database mismatch.")

    if (rotation.host, rotation.port) != (main.host, main.port):
        raise SystemExit("Rotation database must use the isolated test cluster.")

'@ | & $python -
    if ($LASTEXITCODE -ne 0) { throw 'Disposable database preflight failed.' }
}
if ($Postgres) { $env:LIFEVAULT_TEST_POSTGRES = '1' }
Push-Location (Join-Path $root 'backend')
try {
    & $python -m pytest -p no:cacheprovider
    if ($LASTEXITCODE -ne 0) { throw 'Backend tests failed.' }
    Set-Location (Join-Path $root 'frontend')
    foreach ($task in 'typecheck', 'lint', 'build') {
        npm.cmd run $task
        if ($LASTEXITCODE -ne 0) { throw "Frontend task '$task' failed." }
    }
    if ($Browser) {
        npm.cmd run test:e2e
        if ($LASTEXITCODE -ne 0) { throw 'Browser tests failed. Check browser installation and both local ports.' }
    }
} finally {
    $env:LIFEVAULT_TEST_POSTGRES = $previousPostgres
    Pop-Location
}
