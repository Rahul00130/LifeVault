"""Offline native PostgreSQL snapshots. Restore only to an empty staging database."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
from shutil import copyfileobj
import subprocess
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.database import postgres_engine
from app.models.documents import DocumentVersion
from app.services.storage.local import LocalObjectStore
from .backup import _cipher, export_keys, passphrase_bytes, restore_keys
from .documents import EncryptedDocuments
from .engine import Context, IntegrityError, open_verified
from .keys import WindowsKeys, private_directory
from .recovery import registry_digest
from .storage import EncryptedStore

CHUNK = 4 * 1024**2
FORMAT = b"LifeVault/native-snapshot/v1"


def guard(url, restoring):
    valid_name = re.fullmatch(r"lifevault_test_restore_[a-z0-9_]+", url.database or "") if restoring else (
        re.fullmatch(r"lifevault_test_drill_[a-z0-9_]+", url.database or "")
    )
    permanent_source = not restoring and url.database == "lifevault" and url.port == 5432
    if not (url.drivername == "postgresql+psycopg" and url.username == "lifevault_migrator"
            and url.host == "127.0.0.1" and url.password and not url.query
            and (permanent_source or (valid_name and url.port in (55432, 55434)))):
        raise ValueError("Invalid snapshot database target")


def identity(db, url):
    actual = db.execute(text("SELECT current_database(), current_user, inet_server_port(), host(inet_server_addr())")).one()
    if tuple(actual) != (url.database, url.username, url.port, url.host):
        raise ValueError("Unexpected PostgreSQL identity")
    if db.scalar(text("SELECT rolsuper OR rolcreatedb OR rolcreaterole OR rolbypassrls OR rolreplication "
                      "FROM pg_roles WHERE rolname=current_user")) is not False:
        raise ValueError("A restricted login is required")


def tool(url, binaries, *, restore=False):
    binary = binaries / ("pg_restore.exe" if restore else "pg_dump.exe")
    if not binary.is_absolute() or not binary.is_file():
        raise ValueError("PostgreSQL tools required")
    env = {k: os.environ[k] for k in ("SystemRoot", "TEMP", "TMP", "WINDIR") if k in os.environ}
    env.update(PGPASSWORD=url.password, PGCONNECT_TIMEOUT="10")
    options = (["--exit-on-error", "--single-transaction", "--no-owner", "-d", url.database]
               if restore else ["-Fc", "--lock-wait-timeout=10s", "-n", "lifevault", url.database])
    return subprocess.Popen([str(binary), "-w", "-h", url.host, "-p", str(url.port), "-U", url.username, *options],
                            stdin=subprocess.PIPE if restore else subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL if restore else subprocess.PIPE,
                            stderr=subprocess.DEVNULL, env=env, creationflags=0x08000000)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_file(path, data):
    with path.open("xb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())


def separate(*paths):
    for p in paths:
        if not p.is_absolute() or ".." in p.parts or p.drive.startswith("\\\\"):
            raise ValueError("Local absolute paths required")
        if any(p.resolve().is_relative_to(q.resolve()) for q in paths if q is not p):
            raise ValueError("Overlapping snapshot locations")
    if len(set(paths)) != len(paths):
        raise ValueError("Distinct paths required")


def backup(url, binaries, root, storage, keys, password, key_password):
    guard(url, False)
    separate(root, storage, keys)
    if password == key_password:
        raise ValueError("Separate recovery passphrases required")
    salt = secrets.token_bytes(16)
    cipher = _cipher(passphrase_bytes(password), salt)
    passphrase_bytes(key_password)
    registry = WindowsKeys(keys)
    registry.check()
    store = EncryptedStore(storage)
    private_directory(store.objects.root)
    root.mkdir(exist_ok=False)
    private_directory(root, initialize=True)
    manifest = {"objects": {}, "chunks": 0}
    with postgres_engine(url, statement_timeout_ms=30000).begin() as db:
        identity(db, url)
        db.execute(text("SELECT pg_advisory_xact_lock(202602, 1)"))
        revision = db.execute(text("SELECT version_num FROM lifevault.alembic_version")).scalar_one()
        manifest["revision"] = revision
        # Maintenance window only. Keep ciphertext references stable through the dump.
        db.execute(text("LOCK TABLE lifevault.document_versions, lifevault.document_version_keys IN SHARE MODE NOWAIT"))
        before = registry_digest(registry)
        export_keys(registry, root / "registry.lvkey", key_password)
        manifest["registry"] = digest(root / "registry.lvkey")
        for identifier, status in db.execute(select(DocumentVersion.storage_object_id, DocumentVersion.encryption_status)):
            if status != "available":
                raise ValueError("Resolve unpublished or legacy versions before backup")
            path = root / identifier.hex
            with store.open(identifier) as source, path.open("xb") as target:
                copyfileobj(source, target)
                target.flush()
                os.fsync(target.fileno())
            manifest["objects"][identifier.hex] = digest(path)
        with tool(url, binaries) as process:
            while block := process.stdout.read(CHUNK):
                manifest["chunks"] += 1
                number = manifest["chunks"]
                write_file(root / f"db-{number}", cipher.encrypt(number.to_bytes(12, "big"), block, FORMAT))
            if process.wait() or not manifest["chunks"]:
                raise RuntimeError("Database export failed")
        if before != registry_digest(registry):
            raise IntegrityError("Registry changed during snapshot")
    # Nonce zero is reserved for the manifest under this snapshot's fresh derived key.
    write_file(root / "manifest.enc", salt + cipher.encrypt(bytes(12), json.dumps(manifest).encode(), FORMAT))
    verify(root, password)
    return len(manifest["objects"])


def chunks(root, cipher, count):
    for index in range(1, count + 1):
        with (root / f"db-{index}").open("rb") as file:
            block = file.read(CHUNK + 17)
        if len(block) > CHUNK + 16:
            raise IntegrityError("Oversize database block")
        yield cipher.decrypt(index.to_bytes(12, "big"), block, FORMAT)


def verify(root, password):
    private_directory(root)
    raw = (root / "manifest.enc").read_bytes()
    cipher = _cipher(passphrase_bytes(password), raw[:16])
    manifest = json.loads(cipher.decrypt(bytes(12), raw[16:], FORMAT))
    if digest(root / "registry.lvkey") != manifest["registry"]:
        raise IntegrityError("Registry backup mismatch")
    for identifier, expected in manifest["objects"].items():
        path = LocalObjectStore(root)._existing_object(UUID(identifier))
        if digest(path) != expected:
            raise IntegrityError("Object mismatch")
    for _ in chunks(root, cipher, manifest["chunks"]):
        pass
    return cipher, manifest


def restore(url, binaries, root, storage, keys, password, key_password):
    guard(url, True)
    separate(root, storage, keys)
    if storage.exists() or keys.exists():
        raise ValueError("Fresh restore directories required")
    cipher, manifest = verify(root, password)
    engine = postgres_engine(url, statement_timeout_ms=30000)
    with engine.connect() as db:
        identity(db, url)
        if db.scalar(text("SELECT to_regnamespace('lifevault')")) is not None:
            raise ValueError("Fresh staging schema required")
    registry = WindowsKeys(keys)
    restore_keys(root / "registry.lvkey", registry, key_password)
    store = EncryptedStore(storage)
    store.prepare()
    for name, expected in manifest["objects"].items():
        identifier = UUID(name)
        with store.create(identifier) as (out, staged), (root / name).open("rb") as src:
            copyfileobj(src, out)
            out.close()
            if digest(staged) != expected:
                raise IntegrityError("Restore copy mismatch")
            store.publish(identifier, staged)
    with tool(url, binaries, restore=True) as process:
        for block in chunks(root, cipher, manifest["chunks"]):
            process.stdin.write(block)
        process.stdin.close()
        if process.wait():
            raise RuntimeError("Staging restore failed")
    with Session(engine) as db:
        identity(db, url)
        if db.execute(text("SELECT version_num FROM lifevault.alembic_version")).scalar_one() != manifest["revision"]:
            raise IntegrityError("Schema revision mismatch")
        documents = EncryptedDocuments(None, registry, store)
        seen = set()
        for row in db.scalars(select(DocumentVersion).execution_options(yield_per=50)):
            context = Context(row.owner_id, row.document_id, row.id)
            dek = documents._unwrap(db, row, context)
            with store.open(row.storage_object_id) as src, open_verified(
                src, store.stage_plaintext, dek, context, expected_nonce=row.encryption_nonce,
                expected_size=row.size_bytes,
            ):
                seen.add(row.storage_object_id.hex)
        if seen != set(manifest["objects"]):
            raise IntegrityError("Incomplete restore")
    return len(seen)
