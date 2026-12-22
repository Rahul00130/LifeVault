from sqlalchemy import select

from app.models.identity import UserSecuritySettings
from app.models.operations import AuditLog, SecurityEvent
from app.repositories import admin
from app.services.auth.store import AuthError, revoke


def authorize(db, actor, production):
    role = admin.administrator(actor)
    if db.scalar(role) is None:
        raise AuthError(403, "permission_denied")
    if production and not db.scalar(select(UserSecuritySettings.totp_enabled).where(
            UserSecuritySettings.user_id == actor)):
        raise AuthError(403, "administrator_mfa_required")


def dashboard(db, settings, offset, limit, target):
    values = admin.overview(db, offset, limit, target)
    alerts = []
    if not values["backup_verified_at"]:
        alerts.append("No verified, unexpired backup metadata. Check the offline recovery register.")
    if any(values[k].get("failed") for k in ("jobs", "ocr")):
        alerts.append("Failed jobs need review.")
    if any(e["severity"] in ("warning", "critical") for e in values["security"]):
        alerts.append("Recent security events need review.")
    flags = {"Sharing": settings.sharing_available, "Public links": settings.public_links_available,
             "Real uploads": settings.vault_live_uploads, "Live OCR": settings.ocr_live_processing,
             "Reminder email": settings.reminder_smtp_enabled,
             "Production": settings.app_env == "production"}
    return dict(**values, alerts=alerts, flags=flags)


def change_status(db, actor, target, change):
    if actor == target:
        raise AuthError(403, "permission_denied")
    if change.status == change.expected_status or not admin.transition(
            db, actor, target, change.expected_status, change.status):
        raise AuthError(409, "account_change_conflict")
    code = "admin_suspend" if change.status == "suspended" else "admin_restore"
    revoke(db, target, code)
    db.add(AuditLog(actor_id=actor, subject_id=target, resource_kind="account",
                    event_code=code, outcome="allowed"))
    db.add(SecurityEvent(subject_id=target, event_code=code, outcome="allowed", severity="warning"))
