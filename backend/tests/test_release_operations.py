from concurrent.futures import ThreadPoolExecutor
import os
import secrets
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select, make_url
from sqlalchemy.orm import Session

from app.core.database import postgres_engine
from app.core.settings import Settings
from app.main import create_app
from app.models.identity import Role, UserRole
from app.models.operations import AuditLog
from app.services.encryption.engine import KeyUnavailable
from app.services.encryption.storage import EncryptedStore
from test_z_authentication import Browser, config, login, onboard


def test_admin_scope_status_and_revocation(tmp_path):
    url = os.getenv("DATABASE_URL")
    if os.getenv("LIFEVAULT_SCHEMA_TEST") != "1" or not url:
        pytest.skip("Requires an isolated schema")
    assert make_url(url).database.startswith("lifevault_test_")
    auth = config(tmp_path / "mail")
    app = create_app(Settings(_env_file=None, app_env="test", database_url=url,
                              local_storage_root=tmp_path / "store"), auth)
    admin, member = Browser(app), Browser(app)
    path = "/api/v1/admin/overview"
    assert admin.client.get(path).status_code == 401
    for client in (admin, member):
        assert login(client, onboard(client, auth.mail_directory)).status_code == 200
        assert client.client.get(path).status_code == 403
    uid, target = [c.client.get("/api/v1/auth/me").json()["id"] for c in (admin, member)]
    engine = postgres_engine(url)
    from uuid import UUID
    from sqlalchemy.exc import ProgrammingError
    with Session(engine) as db, pytest.raises(ProgrammingError) as refused:
        db.add(UserRole(user_id=UUID(uid), role_id=db.scalar(select(Role.id).where(Role.code == "administrator"))))
        db.flush()
    assert refused.value.orig.sqlstate == "42501"
    migration = make_url(os.environ["MIGRATION_DATABASE_URL"])
    runtime = make_url(url)
    assert migration.username == "lifevault_migrator"
    assert (migration.host, migration.port, migration.database) == (runtime.host, runtime.port, runtime.database)
    assert migration.host == "127.0.0.1" and not migration.query
    owner = postgres_engine(migration)
    with Session(owner) as db, db.begin():
        grant = UserRole(user_id=UUID(uid), role_id=db.scalar(select(Role.id).where(Role.code == "administrator")))
        db.add(grant)
        db.flush()
        grant_id = grant.id
    try:
        from app.services.admin import authorize
        from app.services.auth.store import AuthError
        with Session(engine) as db, pytest.raises(AuthError) as unavailable:
            authorize(db, UUID(uid), production=True)
        assert unavailable.value.code == "administrator_mfa_required"
        result = admin.client.get(path, params={"target": target})
        assert result.status_code == 200
        assert result.json()["accounts"][0]["manageable"]
        assert "no-store" in result.headers["cache-control"]
        assert not any(secret in result.text for secret in ("@example.invalid", "password_hash",
                       "key_version", "token_digest", "ciphertext", "amount"))
        def change(client, who, old, new, csrf=True):
            return client.client.post(f"/api/v1/admin/accounts/{who}/status",
                                      json={"status": new, "expected_status": old},
                                      headers={"Origin": "https://testserver",
                                               "X-CSRF-Token": client.csrf if csrf else "invalid"})
        assert change(member, uid, "active", "suspended").status_code == 403
        assert change(admin, uid, "active", "suspended").status_code == 403
        assert change(admin, target, "active", "suspended", False).status_code == 403
        assert change(admin, target, "active", "suspended").status_code == 204
        assert member.client.get("/api/v1/auth/me").status_code == 401
        assert change(admin, target, "active", "suspended").status_code == 409
        assert change(admin, target, "suspended", "active").status_code == 204
        assert member.client.get("/api/v1/auth/me").status_code == 401
        with Session(engine) as db:
            assert set(db.scalars(select(AuditLog.event_code).where(
                AuditLog.actor_id == UUID(uid), AuditLog.subject_id == UUID(target)))) >= {
                    "admin_suspend", "admin_restore"}
    finally:
        from app.services.auth.security import now
        with Session(owner) as db, db.begin():
            db.get(UserRole, grant_id).revoked_at = now()
        engine.dispose()
        owner.dispose()
    assert admin.client.get(path).status_code == 403


def test_production_route_policy(tmp_path):
    origin = "https://vault.example.invalid"
    settings = Settings(_env_file=None, app_env="production", allowed_origins=[origin],
                        local_storage_root=tmp_path / "storage", document_key_root=tmp_path / "keys",
                        database_url=f"postgresql+psycopg://lifevault_app:{secrets.token_hex()}@127.0.0.1:5432/lifevault")
    from pydantic import SecretStr
    auth = config().model_copy(update=dict(web_origin=origin, smtp_host="smtp.example.invalid",
                    smtp_username="synthetic", smtp_password=SecretStr(secrets.token_hex()), mail_from="test@example.invalid"))
    for sharing, links in ((False, False), (True, False), (True, True)):
        cfg = settings.model_copy(update=dict(sharing_enabled=sharing, public_links_enabled=links))
        # Inspect routing without starting the production lifespan or contacting live services.
        client = TestClient(create_app(cfg, auth), base_url=origin)
        try:
            assert client.get("/api/v1/sharing/outgoing").status_code == (401 if sharing else 404)
            assert client.post("/api/v1/public/sharing/preview", json={}).status_code == (422 if links else 404)
        finally:
            client.close()
    with pytest.raises(ValueError):
        create_app(settings.model_copy(update={"public_links_enabled": True}), auth)
    with pytest.raises(ValueError):
        Settings(_env_file=None, app_env="development", sharing_enabled=True)


@pytest.mark.skipif(os.name != "nt", reason="Requires Windows ACLs")
def test_parallel_private_stores_reject_inherited_acl(tmp_path):
    stores = [EncryptedStore(tmp_path / str(uuid4())) for _ in range(2)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda store: store.prepare(), stores))
    for store in stores:
        assert store.incoming.is_dir() and store.plaintext.is_dir()
    unsafe = EncryptedStore(tmp_path / "unsafe")
    unsafe.plaintext.mkdir(parents=True)
    with pytest.raises(KeyUnavailable):
        unsafe.prepare()


def test_bounded_workload_and_connection_return(tmp_path):
    from threading import Barrier
    from sqlalchemy import text
    from app.services.encryption.engine import Context, encrypt_bytes, decrypt_bytes
    from app.services.documents.upload import CLAMAV_SCAN_SLOTS, ClamAV, Verdict

    url = os.getenv("DATABASE_URL")
    if os.getenv("LIFEVAULT_SCHEMA_TEST") != "1" or not url:
        pytest.skip("Requires isolated PostgreSQL")
    assert make_url(url).database.startswith("lifevault_test_")
    pool = postgres_engine(url, pooled=True, statement_timeout_ms=10000)
    gate = Barrier(3, timeout=20)

    def work(_):
        context = Context(uuid4(), uuid4(), uuid4())
        payload = secrets.token_bytes(65536)
        gate.wait()
        for _ in range(4):
            ciphertext, key = encrypt_bytes(payload, context)
            assert decrypt_bytes(ciphertext, key, context) == payload
            with pool.begin() as connection:
                assert connection.scalar(text("SELECT current_database()")) == make_url(url).database
        return context.version

    try:
        with ThreadPoolExecutor(max_workers=3) as executor:
            assert len(set(executor.map(work, range(3)))) == 3
        assert pool.pool.checkedout() == 0
        with pool.begin() as first, pool.begin() as second:
            # The OCR worker must never claim two documents under one advisory lock.
            assert first.scalar(text("SELECT pg_try_advisory_xact_lock(607126)"))
            assert not second.scalar(text("SELECT pg_try_advisory_xact_lock(607126)"))
        assert pool.pool.checkedout() == 0
    finally:
        pool.dispose()
    for name in ("scanner.exe", "main.cvd", "daily.cvd"):
        (tmp_path / name).touch()
    with CLAMAV_SCAN_SLOTS:
        assert ClamAV(tmp_path / "scanner.exe", tmp_path).scan(tmp_path / "unused") is Verdict.BUSY


def test_sharing_preflight_and_mail_policy(tmp_path):
    from app.core.production import preflight, validate
    from pydantic import SecretStr
    origin = "https://vault.example.invalid"
    settings = Settings(_env_file=None, app_env="production", allowed_origins=[origin],
                        local_storage_root=tmp_path / "store", document_key_root=tmp_path / "absent",
                        sharing_enabled=True, public_links_enabled=True,
                        database_url=f"postgresql+psycopg://lifevault_app:{secrets.token_hex()}@127.0.0.1:5432/lifevault")
    auth = config().model_copy(update=dict(web_origin=origin, smtp_host="smtp.example.invalid",
                    smtp_username="synthetic", smtp_password=SecretStr(secrets.token_hex()), mail_from="test@example.invalid"))
    validate(settings, auth)
    # Missing receipt must stop before any service probe can open a database connection.
    with pytest.raises(RuntimeError, match="recovery receipt"):
        preflight(settings)
    for update in ({"smtp_host": "https://invalid"}, {"smtp_port": 25}, {"mail_from": "no-domain"},
                   {"smtp_username": " "}, {"smtp_password": SecretStr(" ")}):
        with pytest.raises(ValueError):
            validate(settings, auth.model_copy(update=update))
