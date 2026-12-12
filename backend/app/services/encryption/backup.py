"""Portable, passphrase-encrypted recovery for document key registries."""
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from .engine import IntegrityError
from .keys import WindowsKeys, dpapi, private_directory

MAGIC = b"LifeVault/recovery/v1\0"
MAX_BACKUP = 128 * 1024


class RecoveryPassphraseError(ValueError):
    """Safe validation error with a fixed message."""


def passphrase_bytes(passphrase: str) -> bytes:
    if not 24 <= len(passphrase) <= 256:
        raise RecoveryPassphraseError("Recovery passphrase must contain 24 to 256 characters.")
    try:
        return passphrase.encode("utf-8")
    except UnicodeEncodeError:
        raise RecoveryPassphraseError("Recovery passphrase contains text that cannot be encoded as UTF-8.") from None


def _cipher(passphrase: bytes, salt: bytes) -> AESGCM:
    return AESGCM(Scrypt(salt=salt, length=32, n=2**17, r=8, p=1).derive(passphrase))


def export_keys(provider: WindowsKeys, destination: Path, passphrase: str):
    encoded_passphrase = passphrase_bytes(passphrase)
    provider.check()
    names = ("metadata", "fingerprints", *(version.hex for version in provider.versions()))
    active = provider.active().hex
    if active not in names or len(names) > 1000:
        raise IntegrityError("Invalid recovery registry")
    payload = json.dumps({
        "active": active,
        "keys": {name: base64.b64encode(provider._key(name)).decode("ascii") for name in names},
    }, separators=(",", ":")).encode()
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    header = MAGIC + salt + nonce
    raw = header + _cipher(encoded_passphrase, salt).encrypt(nonce, payload, header)
    with destination.open("xb") as file:
        file.write(raw)
        file.flush()
        os.fsync(file.fileno())


def restore_keys(source: Path, destination: WindowsKeys, passphrase: str):
    from uuid import UUID
    encoded_passphrase = passphrase_bytes(passphrase)
    if destination.root.exists():
        raise ValueError("Restore to a new registry directory")
    with source.open("rb") as file:
        raw = file.read(MAX_BACKUP + 1)
    prefix = len(MAGIC)
    offset = prefix + 28
    if not raw.startswith(MAGIC) or not offset+16 <= len(raw) <= MAX_BACKUP:
        raise IntegrityError("Unsupported recovery backup")
    salt, nonce = raw[prefix:prefix+16], raw[prefix+16:offset]
    try:
        data = json.loads(_cipher(encoded_passphrase, salt).decrypt(nonce, raw[offset:], raw[:offset]))
        keys = {name: base64.b64decode(value, validate=True) for name, value in data["keys"].items()}
        active = data["active"]
        if not 3 <= len(keys) <= 1000 or active not in keys or active in {"metadata", "fingerprints"}:
            raise ValueError
        for name, key in keys.items():
            if len(key) != 32 or (name not in {"metadata", "fingerprints"}
                and (UUID(hex=name).hex != name or UUID(hex=name).version != 4)):
                raise ValueError
        if not {"metadata", "fingerprints"} <= keys.keys():
            raise ValueError
    except (InvalidTag, ValueError, TypeError, KeyError, AttributeError):
        raise IntegrityError("Recovery backup authentication or validation failed") from None
    private_directory(destination.root, initialize=True)
    for name, key in keys.items():
        destination._store(name, dpapi(key, b"LifeVault/keys/v1/" + name.encode(), decrypt=False))
    destination._store("active", active.encode("ascii"))
    destination._store("restored-backup-digest", hashlib.sha256(raw).digest())
    destination.check()
