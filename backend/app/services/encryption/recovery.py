"""Verify a restored document-key registry and bind activation to the current registry."""
import hashlib
import hmac
import secrets
from pathlib import Path
from uuid import uuid4

from .backup import MAGIC, MAX_BACKUP
from .engine import Context, IntegrityError, KeyUnavailable, decrypt_bytes, encrypt_bytes
from .keys import WindowsKeys, dpapi

RECEIPT = "recovery-verified"
PURPOSE = b"LifeVault/recovery-receipt/v1"


def backup_digest(path: Path) -> bytes:
    with path.open("rb") as file:
        body = file.read(MAX_BACKUP + 1)
    if not body.startswith(MAGIC) or not len(MAGIC) + 44 <= len(body) <= MAX_BACKUP:
        raise IntegrityError("Invalid encrypted recovery backup")
    return hashlib.sha256(body).digest()


def registry_digest(provider: WindowsKeys) -> bytes:
    versions = provider.versions()
    active = provider.active()
    if active not in versions:
        raise KeyUnavailable("Inconsistent registry")
    digest = hashlib.sha256(PURPOSE + active.bytes)
    for name in ("metadata", "fingerprints", *(version.hex for version in versions)):
        digest.update(name.encode("ascii"))
        digest.update(provider._key(name))
    return digest.digest()


def recovery_verified(provider: WindowsKeys) -> bool:
    try:
        receipt = dpapi(provider._read(RECEIPT, 16384), PURPOSE, decrypt=True)
        return hmac.compare_digest(receipt, registry_digest(provider))
    except (OSError, KeyUnavailable, ValueError):
        return False


def verify_restore(live: WindowsKeys, restored: WindowsKeys, backup: Path, *, activate: bool = False) -> int:
    live_root, restore_root = live.root.resolve(), restored.root.resolve()
    if live_root.is_relative_to(restore_root) or restore_root.is_relative_to(live_root):
        raise IntegrityError("Recovery verification requires a separate registry")
    backup = backup.resolve()
    live.check()
    restored.check()
    expected = backup_digest(backup)
    if not hmac.compare_digest(restored._read("restored-backup-digest", 32), expected):
        raise IntegrityError("Restored registry does not correspond to this authenticated backup")
    versions = live.versions()
    if (versions != restored.versions() or live.active() != restored.active()
            or not hmac.compare_digest(registry_digest(live), registry_digest(restored))):
        raise IntegrityError("Restored key registry does not match live keys")
    context = Context(uuid4(), uuid4(), uuid4())
    payload = b"LifeVault synthetic recovery verification"
    ciphertext, key = encrypt_bytes(payload, context)
    for version in versions:
        wrapped = live.wrap(key, context, version)
        recovered = restored.unwrap(wrapped, context, version)
        if decrypt_bytes(ciphertext, recovered, context) != payload:
            raise IntegrityError("Restored document key could not decrypt the synthetic payload")
    encrypted = live.metadata(context.owner, context.version, "recovery_check", payload)
    if restored.metadata(context.owner, context.version, "recovery_check", encrypted, decrypt=True) != payload:
        raise IntegrityError("Restored metadata key failed verification")
    probe = secrets.token_bytes(32)
    left, right = live.fingerprint(context.owner), restored.fingerprint(context.owner)
    left.update(probe)
    right.update(probe)
    if not hmac.compare_digest(left.digest(), right.digest()):
        raise IntegrityError("Restored fingerprint key failed verification")
    if activate:
        live._store(RECEIPT, dpapi(registry_digest(live), PURPOSE, decrypt=False), replace=True)
    return len(versions)
