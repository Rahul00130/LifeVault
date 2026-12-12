"""Initialize local authentication keys under the Windows workspace owner."""
import base64
import os
from pathlib import Path
import runpy
import secrets
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))
from app.services.storage.local import LocalObjectStore

target = root / ".env.auth"
if target.exists():
    raise SystemExit("Authentication configuration already exists. Keep the existing keys.")
if os.name != "nt" or not os.environ.get("LOCALAPPDATA"):
    raise SystemExit("Use this initializer from the Windows workspace owner terminal.")

mail = Path(os.environ["LOCALAPPDATA"]) / "LifeVault" / "auth-mail"
LocalObjectStore(mail).prepare()
helper = runpy.run_path(str(root / "scripts" / "configure-db-env.py"))
keys = [base64.urlsafe_b64encode(secrets.token_bytes(32)).decode() for _ in range(3)]
# The empty file is created exclusively before the protected replacement.
with target.open("x", encoding="utf8"):
    pass
helper["protect_windows_files"]()
helper["write_private_file"](target, "\n".join((
    f"AUTH_SIGNING_KEY='{keys[0]}'", f"AUTH_ENCRYPTION_KEY='{keys[1]}'",
    f"AUTH_DIGEST_KEY='{keys[2]}'", f"AUTH_MAIL_DIRECTORY='{mail.as_posix()}'",
    "AUTH_WEB_ORIGIN=http://127.0.0.1:5173", "AUTH_SECURE_COOKIES=false", "",
)))
helper["protect_windows_files"]()
print("Authentication keys initialized in the protected .env.auth.")
print("Local email capture:", mail)
