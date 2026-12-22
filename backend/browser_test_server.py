import os
import base64
import secrets
from pathlib import Path

import uvicorn
from sqlalchemy import make_url

from app.core.settings import Settings
from app.core.auth_settings import AuthSettings
from app.services.encryption.keys import WindowsKeys, private_directory
from app.services.encryption.storage import EncryptedStore

url = make_url(os.environ["DATABASE_URL"])

if (
    url.host != "127.0.0.1"
    or (url.port not in (55432, 55433) and not (
        url.port == 55434 and os.environ.get("LIFEVAULT_SHARING_E2E") == "1"
    ))
    or url.username != "lifevault_app" 
    or not url.database.startswith("lifevault_test_browser_")
    or os.environ.get("APP_ENV") != "test"
):
    raise SystemExit("Unsafe browser database configuration.")

sharing_test = os.environ.get("LIFEVAULT_SHARING_E2E") == "1"

if sharing_test:
    from app.core.browser_reference import preflight

    preflight()

root = Path(os.environ["LIFEVAULT_BROWSER_ROOT"]).resolve()

if not any(
    part.startswith("LifeVault-Test-")
    for part in root.parts
):
    raise SystemExit("Unsafe browser storage directory.")

keys = WindowsKeys(root / "keys")
keys.initialize()
keys.check()

store = EncryptedStore(root / "storage")
store.prepare()

mail = root / "mail"
private_directory(mail, initialize=not mail.exists())

def key():
    return base64.urlsafe_b64encode(
        secrets.token_bytes(32)
    ).decode()

settings = Settings(
    _env_file=None,
    app_env="test",
    database_url=os.environ["DATABASE_URL"],
    document_key_root=root / "keys",
    local_storage_root=root / "storage",
    allowed_origins=["http://127.0.0.1:5174"],
    vault_live_uploads=False,
    vault_test_scanner=sharing_test,
)

auth = AuthSettings(
    _env_file=None,
    signing_key=key(),
    encryption_key=key(),
    digest_key=key(),
    web_origin="http://127.0.0.1:5174",
    secure_cookies=False,
    mail_directory=mail,
    smtp_host=None,
    smtp_username=None,
    smtp_password=None,
)

assert settings.app_env == "test"
assert not settings.vault_live_uploads
assert settings.vault_test_scanner == sharing_test
assert auth.smtp_host is None

from app.main import create_app

app = create_app(settings, auth)

print("Independent browser application initialized.")
print("External SMTP disabled.")
print("Real uploads disabled.")

uvicorn.run(
    app,
    host="127.0.0.1",
    port=8001,
    access_log=False,
    server_header=False,
)
