import asyncio
import json
import logging
import secrets

import pytest

from app.core.auth_settings import AuthSettings
from app.core.logging import JsonFormatter
from app.core.production import validate
from app.core.settings import Settings


def test_offline_acceptance_checks(tmp_path):
    origin = "https://vault.example.invalid"
    config = Settings(
        _env_file=None, app_env="production", allowed_origins=[origin],
        database_url=f"postgresql+psycopg://lifevault_app:{secrets.token_hex()}@127.0.0.1:5432/lifevault",
        document_key_root=tmp_path / "keys", local_storage_root=tmp_path / "storage",
        vault_test_scanner=False, vault_live_uploads=False, reminder_smtp_enabled=False,
        ocr_live_processing=False,
    )
    auth = AuthSettings(
        _env_file=None, signing_key=secrets.token_urlsafe(32) + "=",
        encryption_key=secrets.token_urlsafe(32) + "=", digest_key=secrets.token_urlsafe(32) + "=",
        secure_cookies=True, web_origin=origin, mail_directory=None,
        smtp_host="smtp.example.invalid", smtp_username="synthetic",
        smtp_password=secrets.token_hex(), mail_from="sender@example.invalid",
    )
    validate(config, auth)
    for flag in ("vault_test_scanner", "vault_live_uploads", "ocr_live_processing", "reminder_smtp_enabled"):
        with pytest.raises(ValueError):
            validate(config.model_copy(update={flag: True}), auth)
    for update in ({"digest_key": auth.signing_key}, {"secure_cookies": False}, {"smtp_host": None}):
        with pytest.raises(ValueError):
            validate(config, auth.model_copy(update=update))


def test_offline_control_root(tmp_path, monkeypatch):
    from app.core import production

    for name in ("MIGRATION_DATABASE_URL", "LIFEVAULT_BACKUP_URL", "LIFEVAULT_RESTORE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(production.sys, "argv", ["production", "check"])
    monkeypatch.setattr(production, "validate", lambda settings, auth: None)
    monkeypatch.setattr(production, "AuthSettings", lambda **kwargs: None)
    keys, storage = tmp_path / "keys", tmp_path / "storage"
    from types import SimpleNamespace
    config = SimpleNamespace(document_key_root=keys, local_storage_root=storage)
    monkeypatch.setattr(production, "Settings", lambda **kwargs: config)
    for path in ("relative", production.PROJECT_ROOT, tmp_path, keys, storage / "nested"):
        monkeypatch.setenv("LIFEVAULT_CONTROL_ROOT", str(path))
        with pytest.raises(ValueError, match="control"):
            production.main()
    control = tmp_path / "control"
    monkeypatch.setenv("LIFEVAULT_CONTROL_ROOT", str(control))
    production.main()
    assert not control.exists()


def test_log_formatter_excludes_raw_inputs():
    record = logging.LogRecord("lifevault", logging.ERROR, "", 1, "private %s", ("synthetic",), None)
    record.method = "synthetic"
    entry = json.loads(JsonFormatter().format(record))
    assert entry["event"] == "event_redacted"
    assert "synthetic" not in str(entry)


def test_supervised_shutdown(tmp_path, monkeypatch):
    from app.core import production

    class TestServer:
        should_exit = False
        started = False

        def __init__(self, config):
            assert config.host == "127.0.0.1" and not config.access_log

        async def serve(self):
            assert (tmp_path / "running").is_file()
            self.started = True
            (tmp_path / "stop").touch()
            while not self.should_exit:
                await asyncio.sleep(0.01)

    monkeypatch.setattr(production.uvicorn, "Server", TestServer)
    asyncio.run(asyncio.wait_for(production.serve(tmp_path), timeout=5))
    assert not list(tmp_path.iterdir())
    (tmp_path / "stop").touch()
    with pytest.raises(RuntimeError):
        asyncio.run(production.serve(tmp_path))
