"""Windows-only loopback setup. Only the dedicated synthetic cluster is provisioned here."""
from pathlib import Path
import os
import secrets
import subprocess
import sys
import tempfile

import psycopg
from psycopg import sql

PROJECT = Path(__file__).resolve().parents[1]
BACKEND = PROJECT / "backend"
sys.path.insert(0, str(BACKEND))
from app.services.encryption.keys import dpapi, private_directory, WindowsKeys
from app.services.encryption.storage import EncryptedStore

BASE = Path(os.environ["LOCALAPPDATA"]) / "LifeVault"
DEMO = BASE / "Hackathon"
CONTROL = BASE / "local-control"
BIN = Path("C:/Program Files/PostgreSQL/19/bin")
DATA = DEMO / "postgres"
DATABASE = "lifevault_test_hackathon"
PORT = 55434
ORIGIN = "http://127.0.0.1:5173"
PYTHON = PROJECT / ".venv/Scripts/python.exe"


def private(path):
    private_directory(path, initialize=not path.exists())


def secret(name, create=False):
    path = DEMO / (name + ".protected")
    label = ("LifeVault/hackathon/" + name).encode()
    if create and not path.exists():
        with path.open("xb") as f:
            f.write(dpapi(secrets.token_urlsafe(32).encode(), label, decrypt=False))
    return dpapi(path.read_bytes(), label, decrypt=True).decode()


def clean_env():
    return {name: value for name, value in os.environ.items() if name.upper() in {
        "SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "USERPROFILE", "APPDATA",
        "LOCALAPPDATA", "COMSPEC", "PATHEXT", "PROGRAMFILES", "SYSTEMDRIVE",
        "HOMEDRIVE", "HOMEPATH", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS",
    }}


def environment(demo):
    root = DEMO if demo else BASE
    env = clean_env()
    env.update(APP_ENV="test" if demo else "development", SERVICE_PROFILE="native",
               LOCAL_MODE="demo" if demo else "personal", ALLOWED_ORIGINS='["' + ORIGIN + '"]',
               AUTH_WEB_ORIGIN=ORIGIN, AUTH_SECURE_COOKIES="false",
               AUTH_MAIL_DIRECTORY=str(DEMO / "auth-mail" if demo else CONTROL / "mail"),
               LOCAL_STORAGE_ROOT=str(root / "storage"), DOCUMENT_KEY_ROOT=str(root / "document-keys"),
               VAULT_LIVE_UPLOADS="false", VAULT_TEST_SCANNER="true" if demo else "false",
               OCR_LIVE_PROCESSING="false", REMINDER_SMTP_ENABLED="false",
               SHARING_ENABLED="false", PUBLIC_LINKS_ENABLED="false")
    if demo:
        env["DATABASE_URL"] = demo_url("lifevault_app")
        for name in ("SIGNING", "ENCRYPTION", "DIGEST"):
            env[f"AUTH_{name}_KEY"] = secret(name, True) + "="
    return env


def demo_url(role):
    return f"postgresql+psycopg://{role}:{secret(role)}@127.0.0.1:{PORT}/{DATABASE}"


def pg(*args, check=True):
    return subprocess.run([BIN / "pg_ctl.exe", "-D", DATA, *args], env=clean_env(),
                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, check=check, timeout=100).returncode


def stop_demo():
    if DATA.is_dir() and pg("status", check=False) == 0:
        pg("-w", "-m", "fast", "stop")


def setup_demo():
    private(DEMO)
    password = secret("postgres", True)
    if not DATA.exists():
        with tempfile.NamedTemporaryFile(dir=DEMO, delete_on_close=False) as cred:
            cred.write((password + "\n").encode())
            cred.close()
            subprocess.run([BIN / "initdb.exe", "-D", DATA, "-U", "postgres", "-A", "scram-sha-256",
                            "--pwfile=" + cred.name, "-E", "UTF8", "--locale=C"],
                           check=True, env=clean_env(), capture_output=True, timeout=180)
    if pg("status", check=False) != 0:
        pg("-w", "-l", DEMO / "database.log", "-o", f"-p {PORT} -h 127.0.0.1", "start")

    def connect(name):
        return psycopg.connect(host="127.0.0.1", port=PORT, user="postgres", password=password,
                               dbname=name, autocommit=True, connect_timeout=5)

    with connect("postgres") as db:
        port, data = db.execute("SELECT inet_server_port(), current_setting('data_directory')").fetchone()
        if port != PORT or not Path(data).samefile(DATA):
            raise RuntimeError("Unexpected demo instance")
        for role in ("lifevault_app", "lifevault_migrator"):
            pw = secret(role, True)
            if not db.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone():
                db.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(role), sql.Literal(pw)))
        if not db.execute("SELECT 1 FROM pg_database WHERE datname=%s", (DATABASE,)).fetchone():
            db.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DATABASE)))
    with connect(DATABASE) as db:
        # A previously seeded workspace can restart without any DDL or seed writes.
        if (DEMO / "fixtures.json").is_file() and db.execute(
                "SELECT to_regclass('lifevault.alembic_version')").fetchone()[0]:
            import json
            if (json.loads((DEMO / "fixtures.json").read_text()).get("complete")
                    and db.execute("SELECT version_num FROM lifevault.alembic_version").fetchall() == [("20261220_12",)]):
                WindowsKeys(DEMO / "document-keys").check()
                EncryptedStore(DEMO / "storage").prepare()
                private(DEMO / "auth-mail")
                return
        db.execute(sql.SQL("REVOKE TEMP ON DATABASE {} FROM PUBLIC").format(sql.Identifier(DATABASE)))
        db.execute("CREATE SCHEMA IF NOT EXISTS lifevault AUTHORIZATION lifevault_migrator")
        db.execute("GRANT USAGE ON SCHEMA lifevault TO lifevault_app")
    env = environment(True)
    env["MIGRATION_DATABASE_URL"] = demo_url("lifevault_migrator")
    for args in (["-m", "alembic", "upgrade", "20261220_12"], ["-m", "app.core.seed_reference"]):
        subprocess.run([PYTHON, *args], cwd=BACKEND, env=env, check=True, capture_output=True, timeout=150)
    keys = WindowsKeys(DEMO / "document-keys")
    keys.initialize()
    EncryptedStore(DEMO / "storage").prepare()
    private(DEMO / "auth-mail")
    env["DEMO_LOGIN_SECRET"] = secret("presenter", True)
    result = subprocess.run([PYTHON, "seed_local_demo.py"], cwd=BACKEND, env=env,
                            capture_output=True, timeout=360)
    if result.returncode:
        for line in result.stdout.decode(errors="replace").splitlines():
            if line.startswith("Demo stage "):
                print(line[:150], flush=True)
        raise RuntimeError("Synthetic setup failed")
    print("Synthetic workspace ready", flush=True)
