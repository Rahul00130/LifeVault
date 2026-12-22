"""Interactive current-user tasks. Never send local verification material to external services."""
import getpass
from email import policy
from email.parser import BytesParser
import os
import re
import subprocess
import sys

from local_workspace import BASE, DEMO, CONTROL, ORIGIN, secret, clean_env
from app.services.encryption.keys import private_directory


def verify_backup():
    from app.services.encryption.keys import WindowsKeys, dpapi
    from app.services.encryption.recovery import verify_restore
    from app.services.encryption.snapshot import verify
    stamp = "local-20261220-013346"
    folder = BASE / "recovery-backups" / stamp
    escrow = BASE / "local-recovery-secrets" / stamp
    private_directory(escrow)
    phrase = dpapi((escrow / "database").read_bytes(), (stamp + "/database").encode(), decrypt=True)
    _, metadata = verify(folder, phrase.decode())
    restored = WindowsKeys(escrow / "check")
    restored.check()
    count = verify_restore(WindowsKeys(BASE / "document-keys"), restored, folder / "registry.lvkey")
    print("Verified pre-migration snapshot", metadata["revision"], "and", count, "document key version(s).")


def open_mail(demo):
    mode = "demo" if demo else "personal"
    if not (CONTROL / "status").read_text().startswith("Ready: " + mode + " "):
        raise SystemExit("Start the matching workspace first.")
    directory = DEMO / "auth-mail" if demo else CONTROL / "mail"
    private_directory(directory)
    recipient = input("Your account email: ").strip().lower()
    for path in sorted(directory.iterdir(), key=lambda file: file.stat().st_mtime, reverse=True):
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 100000:
            continue
        msg = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
        if str(msg.get("To", "")).lower() != recipient:
            continue
        body = msg.get_body(preferencelist=("plain",))
        if not body:
            continue
        match = re.search(re.escape(ORIGIN) + r"/(?:verify-email|reset-password)#token=[A-Za-z0-9_-]{43}(?![\w-])",
                          body.get_content())
        if match:
            os.startfile(match.group())
            print("Opened your most recent local verification or recovery link.")
            return
    raise SystemExit("No matching message found. Request a new link from the application.")


def grant():
    from sqlalchemy import select, make_url
    from sqlalchemy.orm import Session
    from app.core.migration_settings import MigrationSettings
    from app.core.database import postgres_engine
    from app.services.encryption.snapshot import guard, identity
    from app.models.identity import User, Role, UserRole
    from app.models.operations import AuditLog, SecurityEvent
    from app.services.auth.store import revoke

    if not sys.stdin.isatty():
        raise SystemExit("Use a private interactive terminal.")
    address = getpass.getpass("Verified personal account email (hidden): ").strip().lower()
    if input("Grant local administrator access to that account? Type GRANT to proceed: ") != "GRANT":
        raise SystemExit("No changes made.")
    url = make_url(MigrationSettings().migration_database_url.get_secret_value())
    guard(url, False)
    if url.database != "lifevault" or url.port != 5432:
        raise SystemExit("Unexpected local database.")
    with Session(postgres_engine(url)) as db, db.begin():
        identity(db, url)
        uid = db.scalar(select(User.id).where(User.email_normalized == address, User.status == "active",
                         User.email_verified_at.is_not(None), User.deleted_at.is_(None)).with_for_update())
        if not uid:
            raise SystemExit("An active verified account is required.")
        role = db.scalars(select(Role.id).where(Role.code == "administrator")).one()
        if db.scalar(select(UserRole.id).where(UserRole.role_id == role,
                     UserRole.user_id == uid, UserRole.revoked_at.is_(None))):
            print("Already an administrator.")
            return
        db.add(UserRole(user_id=uid, role_id=role))
        revoke(db, uid, "role_change")
        db.add(AuditLog(subject_id=uid, resource_kind="account",event_code="local_admin_granted",outcome="allowed"))
        db.add(SecurityEvent(subject_id=uid,event_code="local_admin_granted",severity="warning",outcome="allowed"))
    print("Administrator assigned. Sign in again to open Administration.")


if __name__ == "__main__":
    action = sys.argv[1]
    if action == "demo":
        private_directory(DEMO)
        subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",
                        "$ErrorActionPreference='Stop'; $value=[Console]::In.ReadToEnd(); "
                        "Set-Clipboard -Value $value; "
                        "if ((Get-Clipboard -Raw) -cne $value) { exit 1 }"],
                       input=secret("presenter"), text=True, env=clean_env(), check=True)
        print("Demo password copied. Paste into the password field, then clear the clipboard.")
    elif action in ("mail","demo-mail"):
        open_mail(action == "demo-mail")
    elif action == "verify":
        verify_backup()
    elif action == "admin":
        grant()
    else:
        raise SystemExit("Unknown local action")
