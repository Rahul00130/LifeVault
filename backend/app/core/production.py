"""Native production process and offline deployment validation."""
import asyncio
import os
import re
from pathlib import Path
import sys

import uvicorn
from sqlalchemy import make_url, text

from app.core.auth_settings import AuthSettings
from app.core.database import postgres_engine
from app.core.readiness import check_services
from app.core.settings import PROJECT_ROOT, Settings
from app.services.encryption.keys import private_directory


def validate(settings, auth):
    if settings.public_links_enabled and not settings.sharing_enabled:
        raise ValueError("Public links require sharing")
    if (not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?", auth.smtp_host or "")
            or ".." in auth.smtp_host or auth.smtp_port not in (465, 587)
            or not re.fullmatch(r"[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+", auth.mail_from)
            or not (auth.smtp_username or "").strip()
            or not auth.smtp_password or not auth.smtp_password.get_secret_value().strip()):
        raise ValueError("Invalid production mail configuration")
    if (settings.app_env != "production" or settings.service_profile != "native"
            or settings.log_level == "DEBUG" or not settings.database_url
            or settings.vault_live_uploads or settings.ocr_live_processing
            or settings.reminder_smtp_enabled or settings.vault_test_scanner
            or not settings.document_key_root
            or settings.local_storage_root.resolve().is_relative_to(PROJECT_ROOT)):
        raise ValueError("Invalid native production settings")
    url = make_url(settings.database_url.get_secret_value())
    if (url.drivername != "postgresql+psycopg" or url.host != "127.0.0.1"
            or (url.port or 5432) != 5432 or url.database != "lifevault"
            or url.username != "lifevault_app" or not url.password or url.query):
        raise ValueError("Invalid runtime database")
    secrets = (auth.signing_key, auth.encryption_key, auth.digest_key)
    if (not auth.secure_cookies or not auth.web_origin.startswith("https://")
            or settings.allowed_origins != [auth.web_origin] or auth.mail_directory
            or not auth.smtp_host or not auth.smtp_username or not auth.smtp_password
            or auth.mail_from.endswith("@localhost") or not all(secrets)
            or len({secret.get_secret_value() for secret in secrets}) != 3):
        raise ValueError("Production authentication configuration is incomplete")
    from app.services.auth.security import Crypto
    Crypto(auth)


def preflight(settings):
    if settings.sharing_enabled:
        from app.services.encryption.keys import WindowsKeys
        from app.services.encryption.recovery import recovery_verified
        if not recovery_verified(WindowsKeys(settings.document_key_root)):
            raise RuntimeError("Sharing requires a verified recovery receipt")
    if any(value != "up" for value in check_services(settings).values()):
        raise RuntimeError("A required dependency is unavailable")
    with postgres_engine(settings.database_url.get_secret_value()).connect() as db:
        if not db.scalar(text("""
            SELECT row_security_active('lifevault.user_roles')
              AND NOT has_table_privilege(current_user, 'lifevault.user_roles', 'UPDATE')
              AND NOT has_table_privilege(current_user, 'lifevault.user_roles', 'DELETE')
              AND EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='lifevault'
                          AND tablename='user_roles' AND policyname='register_members')
        """)):
            raise RuntimeError("Runtime role assignment policy is missing")
        if not db.scalar(text("SELECT EXISTS (SELECT 1 FROM lifevault.notification_channels WHERE code='in_app')")):
            raise RuntimeError("Reference data is missing")
        for table in ("shared_links", "document_access_grants", "emergency_access_grants"):
            if not db.scalar(text("SELECT EXISTS (SELECT 1 FROM information_schema.columns "
                                  "WHERE table_schema='lifevault' AND table_name=:table AND column_name='version_id')"),
                             {"table": table}):
                raise RuntimeError("Review the deployed schema")


async def serve(control):
    from app.main import app
    server = uvicorn.Server(uvicorn.Config(
        app, host="127.0.0.1", port=8000, server_header=False,
        proxy_headers=False, access_log=False, timeout_graceful_shutdown=90,
    ))
    marker = control / "running"
    stop = control / "stop"
    if stop.exists():
        raise RuntimeError("Stale control marker")
    with marker.open("x") as file:
        file.write(str(os.getpid()))
    try:
        task = asyncio.create_task(server.serve())
        while not task.done():
            if stop.exists():
                server.should_exit = True
                break
            await asyncio.sleep(0.5)
        await task
        if not server.started:
            raise RuntimeError("Server failed to start")
    finally:
        stop.unlink(missing_ok=True)
        marker.unlink(missing_ok=True)


def main():
    action, = sys.argv[1:]
    if action not in ("check", "start", "stop"):
        raise ValueError("Unknown operation")
    if action != "stop":
        if any(os.environ.get(name) for name in ("MIGRATION_DATABASE_URL", "LIFEVAULT_BACKUP_URL", "LIFEVAULT_RESTORE_URL")):
            raise ValueError("Remove maintenance credentials from the runtime process")
        settings = Settings(_env_file=None)
        auth = AuthSettings(_env_file=None)
        validate(settings, auth)
    control = Path(os.environ["LIFEVAULT_CONTROL_ROOT"])
    if (not control.is_absolute() or control.drive.startswith("\\\\")
            or control.resolve().is_relative_to(PROJECT_ROOT) or PROJECT_ROOT.is_relative_to(control.resolve())):
        raise ValueError("Use a private external control directory")
    if action != "stop":
        for path in (settings.document_key_root, settings.local_storage_root):
            if control.resolve().is_relative_to(path.resolve()) or path.resolve().is_relative_to(control.resolve()):
                raise ValueError("Keep control files separate from vault data")
        if action == "check":
            print("Offline production configuration checks passed.")
            return
    private_directory(control, initialize=action == "start" and not control.exists())
    if action == "stop":
        if not (control / "running").is_file():
            raise RuntimeError("No running process marker")
        (control / "stop").touch(exist_ok=False)
        print("Graceful shutdown requested. Confirm process exit before maintenance.")
        return
    asyncio.run(serve(control))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(f"Native service operation blocked ({type(exc).__name__}). Check production prerequisites.")
