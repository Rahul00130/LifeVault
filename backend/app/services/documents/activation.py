"""Shared activation checks for vault catalog and upload entry points."""
from app.services.encryption.recovery import recovery_verified
from .upload import ClamAV


def upload_status(settings, keys) -> str:
    if settings.vault_test_scanner:
        return "synthetic_ready"
    if not recovery_verified(keys):
        return "recovery_pending"
    if not ClamAV(settings.vault_clamav_executable, settings.vault_clamav_database).signatures_current():
        return "scanner_unavailable"
    if not settings.vault_live_uploads:
        return "temporarily_unavailable"
    return "ready"
