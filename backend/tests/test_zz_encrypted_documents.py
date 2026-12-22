from datetime import timedelta
from io import BytesIO
import os
from uuid import uuid4

import pytest
from rotation_fixture import isolated_rotation_database
from sqlalchemy import select

from app.core.database import postgres_engine, runtime_sessions
from app.models.documents import Document, DocumentVersion, DocumentVersionKey
from app.models.identity import User, UserSession
from app.models.operations import SecurityEvent
from app.services.encryption.documents import Actor, EncryptedDocuments, utcnow
from app.services.encryption.engine import AccessDenied, Context, IntegrityError, encrypt
from app.services.encryption.keys import WindowsKeys
from app.services.encryption.storage import EncryptedStore


@pytest.mark.skipif(os.name != "nt" or os.getenv("LIFEVAULT_SCHEMA_TEST") != "1",
                    reason="Requires disposable PostgreSQL and Windows DPAPI")
def test_owned_publication_recovery_and_rotation(tmp_path, monkeypatch, caplog, isolated_rotation_database):
    url = isolated_rotation_database
    assert url.database and url.database.startswith("lifevault_test_") and url.username == "lifevault_app"
    engine = postgres_engine(url, pooled=True)
    sessions = runtime_sessions(engine)
    keys = WindowsKeys(tmp_path / "keys")
    keys.initialize()
    store = EncryptedStore(tmp_path / "store")
    store.prepare()
    vault = EncryptedDocuments(sessions, keys, store)

    def actor(db):
        user = User(id=uuid4(), email_normalized=f"{uuid4().hex}@example.invalid",
                    password_hash="$argon2id$synthetic-only", status="active", email_verified_at=utcnow())
        db.add(user)
        db.flush()
        session = UserSession(id=uuid4(), user_id=user.id, token_digest=os.urandom(32),
                              token_family_id=uuid4(), expires_at=utcnow()+timedelta(hours=1))
        db.add(session)
        return Actor(user.id, session.id)

    try:
        with sessions.begin() as db:
            alice, bob = actor(db), actor(db)
            document = Document(id=uuid4(), owner_id=alice.user_id,
                                title_ciphertext=b"synthetic-title", status="available")
            db.add(document)
            doc_id = document.id

        payload = b"synthetic body only"
        def put(source=payload):
            return vault.create_version(alice, doc_id, BytesIO(source), len(payload),
                                        filename="synthetic-private-name.txt", mime="text/plain")
        first = put()
        with vault.open(alice, doc_id, first) as file:
            assert file.read() == payload
        with pytest.raises(AccessDenied):
            with vault.open(bob, doc_id, first):
                pytest.fail("Cross-owner access was granted")
        with pytest.raises(IntegrityError):
            put(payload[:-1])
        assert not list(store.staging.iterdir())
        original_wrap = keys.wrap

        def fail_wrap(*args):
            raise IntegrityError("synthetic wrapping failure after database flush")

        with monkeypatch.context() as patch:
            patch.setattr(keys, "wrap", fail_wrap)
            with pytest.raises(IntegrityError):
                put()
        with sessions() as db:
            assert len(db.scalars(select(DocumentVersion.id).where(DocumentVersion.document_id == doc_id)).all()) == 1
        assert len(list(store.objects.root.iterdir())) == 1
        assert not list(store.staging.iterdir())

        original_publish = store.publish

        def crash_after_publish(identifier, staged):
            original_publish(identifier, staged)
            raise OSError("synthetic interruption")

        with monkeypatch.context() as patch:
            patch.setattr(store, "publish", crash_after_publish)
            with pytest.raises(OSError):
                put()
        with sessions() as db:
            pending = db.scalar(select(DocumentVersion).where(
                DocumentVersion.document_id == doc_id, DocumentVersion.encryption_status == "pending"))
            second = pending.id
        with pytest.raises(AccessDenied):
            with vault.open(alice, doc_id, second):
                pytest.fail("Pending file was released")
        assert vault.reconcile()["verified"] == 1
        assert vault.reconcile(apply=True)["verified"] == 1
        assert vault.reconcile(apply=True)["pending"] == 0
        with vault.open(alice, doc_id, second) as file:
            assert file.read() == payload
        orphan = uuid4()
        with store.create(orphan) as (target, staged):
            encrypt(BytesIO(payload), target, len(payload), Context(alice.user_id, doc_id, uuid4()))
            target.close()
            store.publish(orphan, staged)
        assert vault.reconcile()["unreferenced"] == 1
        assert vault.reconcile(apply=True)["unreferenced"] == 1
        with store.open(orphan) as encrypted:
            assert encrypted.read(4) == b"LVDF"

        before = keys.active()
        after = keys.create_version()
        assert vault.rewrap() == 2
        assert vault.rewrap(apply=True, limit=1) == 1
        assert vault.rewrap(apply=True, limit=1) == 1
        assert vault.rewrap(apply=True) == 0
        with sessions() as db:
            rows = db.scalars(select(DocumentVersionKey).where(DocumentVersionKey.owner_id == alice.user_id)).all()
            assert {r.key_version for r in rows if r.retired_at is None} == {after.hex}
            assert {r.key_version for r in rows if r.retired_at is not None} == {before.hex}
        with vault.open(alice, doc_id, first) as file:
            assert file.read() == payload
        with sessions.begin() as db:
            db.get(Document, doc_id).deleted_at = utcnow()
        with pytest.raises(AccessDenied):
            with vault.open(alice, doc_id, first):
                pytest.fail("Deleted file was released")
        counts = {entry["version"]: (entry["live"], entry["historical"]) for entry in vault.key_usage()}
        assert counts[before.hex] == (0, 2) and counts[after.hex] == (2, 0)
        with sessions() as db:
            events = set(db.scalars(select(SecurityEvent.event_code).where(SecurityEvent.subject_id == alice.user_id)))
            assert {"document_encrypted", "document_decrypted"} <= events
        assert "synthetic-private-name" not in caplog.text
        assert not list(store.plaintext.iterdir())
    finally:
        engine.dispose()
