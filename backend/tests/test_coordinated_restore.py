"""Small, offline Windows recovery drill. Never operates on the runtime vault."""
from io import BytesIO
import os
from pathlib import Path
import secrets
from shutil import copyfileobj
import subprocess
from uuid import UUID, uuid4

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import pytest
from sqlalchemy import make_url, select, text
from sqlalchemy.orm import Session

from app.core.database import postgres_engine
from app.models.documents import DocumentVersion, DocumentVersionKey
from app.services.encryption.backup import export_keys, restore_keys
from app.services.encryption.engine import Context, encrypt, open_verified
from app.services.encryption.keys import WindowsKeys
from app.services.encryption.recovery import verify_restore
from app.services.encryption.storage import EncryptedStore
from test_database_schema import add, document, user


def pg_tool(url, executable, options, payload=None):
    binary = Path(os.environ["LIFEVAULT_DRILL_BIN"]) / executable
    assert binary.is_absolute() and binary.is_file()
    env = {k: v for k, v in os.environ.items() if not k.startswith("PG") and not k.endswith("DATABASE_URL")}
    env["PGPASSWORD"] = url.password
    result = subprocess.run(
        [binary, "-w", "-h", url.host, "-p", str(url.port), "-U", url.username, *options],
        env=env, capture_output=True, input=payload, timeout=180,
    )
    if result.returncode:
        pytest.fail(f"{executable} failed with exit code {result.returncode}")
    return result.stdout


@pytest.mark.skipif(os.getenv("LIFEVAULT_RESTORE_DRILL") != "1", reason="Dedicated restore pair required")
def test_coordinated_restore(tmp_path):
    if os.name != "nt" or os.getenv("APP_ENV") != "test":
        pytest.fail("Only a Windows test environment is supported")
    source, target = (make_url(os.environ[name]) for name in
                      ("MIGRATION_DATABASE_URL", "LIFEVAULT_DRILL_TARGET"))
    for url, prefix in ((source, "lifevault_test_drill_"), (target, "lifevault_test_restore_")):
        if not (url.drivername == "postgresql+psycopg" and url.host == "127.0.0.1"
                and url.port in (55432, 55434) and not url.query and url.database.startswith(prefix)
                and url.username == "lifevault_migrator"):
            pytest.fail("Unsafe recovery target")
        with postgres_engine(url).connect() as db:
            actual = db.execute(text("select current_database(),current_user,inet_server_port()")).one()
            if tuple(actual) != (url.database, url.username, url.port):
                pytest.fail("Recovery identity mismatch")
            if url == target and db.scalar(text("select to_regnamespace('lifevault')")) is not None:
                pytest.fail("Restore destination is already populated")
            if url == source and db.scalar(text("select count(*) from lifevault.users")):
                pytest.fail("Use an empty fixture source")

    live = WindowsKeys(tmp_path / "keys")
    live.initialize()
    objects = EncryptedStore(tmp_path / "live")
    objects.prepare()
    payload = secrets.token_bytes(8192)
    object_id = uuid4()
    with Session(postgres_engine(source)) as session, session.begin():
        account = user(session)
        doc = document(session, account)
        context = Context(account.id, doc.id, uuid4())
        with objects.create(object_id) as (out, staged):
            dek, nonce = encrypt(BytesIO(payload), out, len(payload), context)
            out.close()
            objects.publish(object_id, staged)
        add(session, DocumentVersion, id=context.version, owner_id=context.owner,
            document_id=doc.id, version_number=1, size_bytes=len(payload),
            encryption_status="available", ciphertext_size=len(payload) + 41,
            mime_type="application/octet-stream", original_filename_ciphertext=b"synthetic",
            storage_object_id=object_id, encryption_nonce=nonce)
        add(session, DocumentVersionKey, owner_id=context.owner, version_id=context.version,
            wrapped_data_key=live.wrap(dek, context, live.active()), key_version=str(live.active()),
            key_provider_ref=live.reference)

    live.create_version()
    if os.getenv("LIFEVAULT_SNAPSHOT_TARGET"):
        exercise_snapshot(tmp_path, source, live, objects, payload, context, object_id, nonce)
    phrase = secrets.token_urlsafe(40)
    registry = tmp_path / "backup.lvkey"
    export_keys(live, registry, phrase)
    snapshot = tmp_path / "object.enc"
    with objects.open(object_id) as src, snapshot.open("xb") as dst:
        copyfileobj(src, dst)
    archive = pg_tool(source, "pg_dump.exe", ["-Fc", "-n", "lifevault", source.database])
    key = AESGCM.generate_key(bit_length=256)
    iv = os.urandom(12)
    dump = tmp_path / "database.enc"
    dump.write_bytes(iv + AESGCM(key).encrypt(iv, archive, object_id.bytes))
    del archive, dek

    encrypted = dump.read_bytes()
    pg_tool(target, "pg_restore.exe", ["--exit-on-error", "--single-transaction", "--no-owner",
            "-d", target.database], AESGCM(key).decrypt(encrypted[:12], encrypted[12:], object_id.bytes))
    restored = WindowsKeys(tmp_path / "restored-keys")
    restore_keys(registry, restored, phrase)
    assert verify_restore(live, restored, registry) == 2
    store = EncryptedStore(tmp_path / "restored-store")
    store.prepare()
    with Session(postgres_engine(target)) as session:
        version = session.scalars(select(DocumentVersion)).one()
        record = session.scalars(select(DocumentVersionKey)).one()
        assert record.version_id == version.id and record.owner_id == version.owner_id
        identity = Context(version.owner_id, version.document_id, version.id)
        recovered = restored.unwrap(record.wrapped_data_key, identity, UUID(record.key_version))
        with store.create(version.storage_object_id) as (out, staged), snapshot.open("rb") as src:
            copyfileobj(src, out)
            out.close()
            store.publish(version.storage_object_id, staged)
        with store.open(version.storage_object_id) as src, open_verified(
            src, store.stage_plaintext, recovered, identity,
            expected_nonce=version.encryption_nonce, expected_size=version.size_bytes,
        ) as verified:
            assert verified.read() == payload


def exercise_snapshot(tmp_path, source, live, objects, payload, context, object_id, nonce):
    from app.services.encryption import snapshot
    from app.services.encryption.engine import IntegrityError
    from cryptography.exceptions import InvalidTag

    binaries = Path(os.environ["LIFEVAULT_DRILL_BIN"])
    target = make_url(os.environ["LIFEVAULT_SNAPSHOT_TARGET"])
    folder = tmp_path / "snapshot"
    data_phrase, key_phrase = secrets.token_urlsafe(40), secrets.token_urlsafe(40)
    assert snapshot.backup(source, binaries, folder, objects.objects.root.parent, live.root,
                           data_phrase, key_phrase) == 1
    with pytest.raises(InvalidTag):
        snapshot.verify(folder, secrets.token_urlsafe(40))
    output = tmp_path / "snapshot-storage"
    registry = tmp_path / "snapshot-keys"
    assert snapshot.restore(target, binaries, folder, output, registry, data_phrase, key_phrase) == 1
    keys = WindowsKeys(registry)
    assert verify_restore(live, keys, folder / "registry.lvkey") == 2
    with Session(postgres_engine(target)) as db:
        record = db.scalars(select(DocumentVersionKey)).one()
        recovered = keys.unwrap(record.wrapped_data_key, context, UUID(record.key_version))
    store = EncryptedStore(output)
    with store.open(object_id) as src, open_verified(
        src, store.stage_plaintext, recovered, context, expected_nonce=nonce,
    ) as verified:
        assert verified.read() == payload
    with pytest.raises(ValueError):
        snapshot.restore(target, binaries, folder, output, registry, data_phrase, key_phrase)
    with (folder / object_id.hex).open("ab") as file:
        file.write(b"synthetic corruption")
    with pytest.raises(IntegrityError):
        snapshot.verify(folder, data_phrase)
    with (folder / "manifest.enc").open("ab") as file:
        file.write(b"synthetic corruption")
    with pytest.raises(InvalidTag):
        snapshot.verify(folder, data_phrase)
