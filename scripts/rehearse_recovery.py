"""Windows synthetic release drill. No connection to an existing database."""
from contextlib import contextmanager
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

import psycopg
from psycopg import sql


BIN = Path("C:/Program Files/PostgreSQL/19/bin")
BACKEND = Path(__file__).resolve().parents[1] / "backend"
SOURCE = "lifevault_test_drill_release"
RESTORE = "lifevault_test_restore_release"
COPY = "lifevault_test_restore_upgrade"
BASE = "20261213_08"
HEAD = "20261220_12"


def run(*args, env, phase):
    print(phase, flush=True)
    output = subprocess.DEVNULL if args[0] == BIN / "pg_ctl.exe" else subprocess.PIPE
    result = subprocess.run(args, cwd=BACKEND, env=env, stdin=subprocess.DEVNULL,
                            stdout=output, stderr=subprocess.STDOUT)
    # Avoid forwarding tracebacks, connection strings or captured test data.
    if result.returncode:
        for line in (result.stdout or b"").splitlines():
            location = line.split(b":", 2)
            if (len(location) == 3 and location[0].endswith(b".py")
                    and location[1].isdigit() and location[0].startswith((b"app/", b"tests/", b"app\\", b"tests\\"))):
                print(Path(os.fsdecode(location[0])).name, int(location[1]), flush=True)
        raise RuntimeError(f"{phase} failed with status {result.returncode}")
    return result.stdout


@contextmanager
def cluster(root, port, databases, env):
    admin = secrets.token_hex(32)
    data = root / str(port)
    with tempfile.NamedTemporaryFile(dir=root, delete_on_close=False) as password:
        password.write((admin + "\n").encode())
        password.close()
        run(BIN / "initdb.exe", "-D", data, "-U", "postgres", "-A", "scram-sha-256",
            "--pwfile=" + password.name, "-E", "UTF8", "--locale=C",
            env=env, phase=f"Initialize new cluster {port}")
    ctl = [BIN / "pg_ctl.exe", "-D", data, "-w"]
    run(*ctl, "-l", root / f"{port}.log", "-o", f"-p {port} -h 127.0.0.1",
        "start", env=env, phase=f"Start {port}")
    try:
        def connect(name):
            return psycopg.connect(host="127.0.0.1", port=port, dbname=name, user="postgres",
                                   password=admin, autocommit=True, connect_timeout=5)

        roles = {"lifevault_migrator": secrets.token_hex(32), "lifevault_app": secrets.token_hex(32)}
        with connect("postgres") as db:
            actual = db.execute("SELECT inet_server_port(), current_setting('data_directory')").fetchone()
            if actual[0] != port or not Path(actual[1]).samefile(data):
                raise RuntimeError("Unexpected cluster")
            for role, value in roles.items():
                db.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                    sql.Identifier(role), sql.Literal(value)))
            for name in databases:
                db.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        urls = {}
        for name in databases:
            with connect(name) as db:
                db.execute(sql.SQL("REVOKE TEMPORARY ON DATABASE {} FROM PUBLIC").format(sql.Identifier(name)))
                if name == SOURCE:
                    db.execute("CREATE SCHEMA lifevault AUTHORIZATION lifevault_migrator")
                    db.execute("GRANT USAGE ON SCHEMA lifevault TO lifevault_app")
                else:
                    db.execute(sql.SQL("GRANT CREATE ON DATABASE {} TO lifevault_migrator").format(
                        sql.Identifier(name)))
            urls[name] = {
                key: f"postgresql+psycopg://{role}:{roles[role]}@127.0.0.1:{port}/{name}"
                for key, role in (("DATABASE_URL", "lifevault_app"),
                                  ("MIGRATION_DATABASE_URL", "lifevault_migrator"))
            }
        yield urls
    finally:
        run(*ctl, "stop", env=env, phase=f"Stop {port}")


def inventory(urls, revision):
    dsn = urls["MIGRATION_DATABASE_URL"].replace("postgresql+psycopg:", "postgresql:")
    with psycopg.connect(dsn) as db:
        if db.execute("SELECT version_num FROM lifevault.alembic_version").fetchall() != [(revision,)]:
            raise RuntimeError("Unexpected schema revision")
        return db.execute("""
            SELECT id, owner_id, storage_object_id, size_bytes, encryption_nonce
            FROM lifevault.document_versions ORDER BY id
        """).fetchall()


def main():
    if os.name != "nt" or sys.flags.optimize:
        raise RuntimeError("Use Windows with Python assertions enabled")
    root = Path(tempfile.mkdtemp(prefix="LifeVault-Test-"))
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "USERPROFILE", "APPDATA",
        "LOCALAPPDATA", "COMSPEC", "PATHEXT", "PROGRAMFILES", "SYSTEMDRIVE"}}
    env.update(APP_ENV="test", LOCAL_STORAGE_ROOT=str(root / "store"), VAULT_TEST_SCANNER="false",
               VAULT_LIVE_UPLOADS="false", OCR_LIVE_PROCESSING="false", REMINDER_SMTP_ENABLED="false")
    with cluster(root, 55432, [SOURCE], env) as source, cluster(
            root, 55434, [RESTORE, COPY], env) as target:
        def upgrade(urls, revision):
            settings = env | urls
            run(sys.executable, "-m", "alembic", "upgrade", revision,
                env=settings, phase=f"Upgrade to {revision}")
            run(sys.executable, "-m", "app.core.seed_reference", env=settings, phase="Seed references")

        upgrade(source[SOURCE], BASE)
        test = env | source[SOURCE] | dict(
            LIFEVAULT_RESTORE_DRILL="1", LIFEVAULT_DRILL_BIN=str(BIN),
            LIFEVAULT_DRILL_TARGET=target[RESTORE]["MIGRATION_DATABASE_URL"],
            LIFEVAULT_SNAPSHOT_TARGET=target[COPY]["MIGRATION_DATABASE_URL"])
        output = run(sys.executable, "-m", "pytest", "tests/test_coordinated_restore.py",
                     "-q", "--tb=short", "-p", "no:cacheprovider", "--basetemp=" + str(root / "pytest"),
                     env=test, phase="Verify backup, separate-instance restore and both key versions")
        if b"1 passed" not in output or b"skipped" in output:
            raise RuntimeError("Recovery test did not run")
        before = inventory(source[SOURCE], BASE)
        if len(before) != 1 or any(inventory(target[name], BASE) != before for name in target):
            raise RuntimeError("Restored inventory mismatch")
        upgrade(target[COPY], HEAD)
        if inventory(target[COPY], HEAD) != before or inventory(target[RESTORE], BASE) != before:
            raise RuntimeError("Version inventory changed")
        runtime = target[COPY]["DATABASE_URL"].replace("postgresql+psycopg:", "postgresql:")
        with psycopg.connect(runtime) as db:
            if db.execute("""
                SELECT row_security_active('lifevault.user_roles'),
                       has_table_privilege(current_user, 'lifevault.user_roles', 'UPDATE'),
                       has_table_privilege(current_user, 'lifevault.user_roles', 'DELETE'),
                       EXISTS (SELECT 1 FROM lifevault.notification_channels WHERE code = 'in_app')
            """).fetchone() != (True, False, False, True):
                raise RuntimeError("Upgraded role policy or reference data missing")
        print("Separate local instances passed. Baseline retained and upgraded copy verified.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        sys.exit(f"Drill failed ({type(error).__name__}). See the last phase above.")
