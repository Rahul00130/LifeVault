"""Configure the two locally protected PostgreSQL connection files."""

from argparse import ArgumentParser
from getpass import GetPassWarning, getpass
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote
import os
import stat
import subprocess
import sys
import warnings

from dotenv import dotenv_values
from dotenv.parser import parse_stream
from sqlalchemy import make_url, text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.database import check_database, postgres_engine


def local_url(role: str, password: str) -> str:
    return f"postgresql+psycopg://{role}:{quote(password, safe='')}@127.0.0.1:5432/lifevault"


def verify_urls(app_url: str, migration_url: str) -> None:
    for value, role in ((app_url, "lifevault_app"), (migration_url, "lifevault_migrator")):
        url = make_url(value)
        if (
            url.drivername != "postgresql+psycopg"
            or (url.host, url.port, url.database, url.username) != ("127.0.0.1", 5432, "lifevault", role)
            or url.query or not url.password
        ):
            raise ValueError("Expected the existing local LifeVault database and separate roles.")

    check_database(app_url, verify_native_role=True)
    engine = postgres_engine(migration_url)
    try:
        with engine.connect() as conn:
            allowed = conn.scalar(text("""
                SELECT r.rolname = 'lifevault_migrator'
                   AND current_database() = 'lifevault'
                   AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
                FROM pg_roles r
                JOIN pg_namespace n ON n.nspowner = r.oid AND n.nspname = 'lifevault'
                WHERE r.rolname = current_user
            """))
            if allowed is not True:
                raise PermissionError("Migration account must own the LifeVault schema.")
    finally:
        engine.dispose()


def require_ordinary_file(path: Path) -> None:
    if os.path.lexists(path):
        info = path.lstat()
        if (
            not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise PermissionError("Expected a standalone environment file.")


def protect_windows_files() -> None:
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
         str(ROOT / "scripts" / "protect-db-env.ps1"), "-PrepareMigrationFile"],
        check=True,
    )


def write_private_file(path: Path, data: str) -> None:
    # mkdtemp creates an owner-only directory (including on supported Windows Python).
    with TemporaryDirectory(prefix=".env.stage-", dir=path.parent) as directory:
        staged = Path(directory) / path.name
        with staged.open("x", encoding="utf8", newline="") as stream:
            if os.name != "nt":
                staged.chmod(0o600)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(staged, path)


def main() -> None:
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--split-existing", action="store_true")
    args = cli.parse_args()
    runtime = ROOT / ".env"
    migration = ROOT / ".env.migration"
    for path in (runtime, migration):
        require_ordinary_file(path)
    if not runtime.is_file():
        raise SystemExit("Run scripts/setup.ps1 first to create the ignored .env.")
    if os.name == "nt":
        protect_windows_files()

    runtime_text = runtime.read_text(encoding="utf-8")
    current = dotenv_values(stream=StringIO(runtime_text), interpolate=False)
    existing = dotenv_values(migration, interpolate=False) if migration.is_file() else {}
    legacy = current.get("MIGRATION_DATABASE_URL")
    separate = existing.get("MIGRATION_DATABASE_URL")

    if args.split_existing:
        if legacy and separate and legacy != separate:
            raise SystemExit("Conflicting migration URLs. Use the interactive prompts to resolve them.")
        app_url, migration_url = current.get("DATABASE_URL"), separate or legacy
        if not app_url or not migration_url:
            raise SystemExit("Both configured URLs are required. Run without --split-existing.")
    else:
        if (current.get("DATABASE_URL") or legacy or separate) and (
            input("Replace existing LifeVault database URLs? [y/N] ").strip().lower() != "y"
        ):
            raise SystemExit("Existing database configuration kept.")
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            app_password = getpass("PostgreSQL lifevault_app password: ")
            migration_password = getpass("PostgreSQL lifevault_migrator password: ")
        if not app_password or not migration_password:
            raise SystemExit("Both role passwords are required.")
        app_url = local_url("lifevault_app", app_password)
        migration_url = local_url("lifevault_migrator", migration_password)

    verify_urls(app_url, migration_url)
    # Write and verify the separate copy before removing the legacy runtime entry.
    write_private_file(migration, f"MIGRATION_DATABASE_URL='{migration_url}'\n")
    assert dotenv_values(migration, interpolate=False)["MIGRATION_DATABASE_URL"] == migration_url
    retained = "".join(
        item.original.string
        for item in parse_stream(StringIO(runtime_text))
        if item.key not in {"DATABASE_URL", "MIGRATION_DATABASE_URL"}
    )
    write_private_file(runtime, f"{retained.rstrip()}\nDATABASE_URL='{app_url}'\n")
    if os.name == "nt":
        protect_windows_files()
    print("Verified PostgreSQL connections and saved separate ignored runtime and migration files.")


if __name__ == "__main__":
    try:
        main()
    except GetPassWarning:
        raise SystemExit("Run this command directly in an interactive PowerShell terminal.")
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("Credential entry cancelled.")
    except Exception as error:
        raise SystemExit(f"Database configuration failed ({type(error).__name__}). Check local file and role setup.")
