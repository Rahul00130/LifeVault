from io import BytesIO
import os
from pathlib import Path
from uuid import uuid4

import pytest

from app.core.readiness import check_services
from app.core.settings import Settings
from app.services.encryption.backup import export_keys, restore_keys
from app.services.encryption.engine import (
    Context, HEADER, IntegrityError, KeyUnavailable, MAX_SIZE, SizeLimit, UnsupportedFormat,
    decrypt_bytes, encrypt, encrypt_bytes, open_verified,
)
from app.services.encryption.keys import WindowsKeys
from app.services.encryption.storage import EncryptedStore
from app.services.encryption.recovery import recovery_verified, verify_restore


@pytest.fixture
def context():
    return Context(uuid4(), uuid4(), uuid4())


@pytest.mark.parametrize("payload", [b"", b"synthetic file", b"x" * 1000000])
def test_roundtrip_and_new_keys(context, payload):
    first, key = encrypt_bytes(payload, context)
    second, other = encrypt_bytes(payload, context)
    assert key != other
    assert HEADER.unpack(first[:HEADER.size])[-1] != HEADER.unpack(second[:HEADER.size])[-1]
    assert len(first) == len(payload) + 41
    assert decrypt_bytes(first, key, context) == payload


@pytest.mark.parametrize("change", ["tag", "ciphertext", "nonce", "suffix", "truncate", "duplicate", "reorder", "header"])
def test_no_plaintext_released_on_tamper(context, change):
    raw, key = encrypt_bytes(b"abcdefgh" * 8192, context)
    mid = HEADER.size + (len(raw)-HEADER.size-16)//2
    if change in {"tag", "ciphertext", "nonce"}:
        index = {"tag": -1, "ciphertext": HEADER.size, "nonce": HEADER.size-1}[change]
        data = bytearray(raw)
        data[index] ^= 1
    elif change == "suffix":
        data = raw + b"x"
    elif change == "truncate":
        data = raw[:-16]
    elif change == "duplicate":
        data = raw[:mid] + raw[HEADER.size:mid] + raw[-16:]
    elif change == "reorder":
        data = raw[:HEADER.size] + raw[mid:-16] + raw[HEADER.size:mid] + raw[-16:]
        # Ensure swapping changes bytes even when the plaintext repeats.
        assert data != raw
    else:
        data = raw[:4] + b"\xff" + raw[5:]
    with pytest.raises((IntegrityError, UnsupportedFormat)):
        with open_verified(BytesIO(data), BytesIO, key, context):
            pytest.fail("Unverified plaintext was released")


def test_context_and_size(context):
    raw, key = encrypt_bytes(b"synthetic", context)
    for different in (Context(uuid4(),context.document,context.version),
                      Context(context.owner,uuid4(),context.version),
                      Context(context.owner,context.document,uuid4())):
        with pytest.raises(IntegrityError):
            decrypt_bytes(raw, key, different)
    with pytest.raises(IntegrityError):
        decrypt_bytes(raw, os.urandom(32), context)
    with pytest.raises(SizeLimit):
        encrypt(BytesIO(), BytesIO(), MAX_SIZE+1, context)
    with pytest.raises(IntegrityError):
        encrypt(BytesIO(b"long"), BytesIO(), 1, context)


def test_missing_config_and_key(tmp_path):
    with pytest.raises(ValueError):
        Settings(_env_file=None, document_key_root=Path("relative"))
    settings = Settings(_env_file=None, database_url=None, local_storage_root=tmp_path / "storage",
                        document_key_root=tmp_path / "keys")
    assert check_services(settings)["document_keys"] == "down"
    with pytest.raises(KeyUnavailable):
        WindowsKeys(tmp_path / "keys").active()


@pytest.mark.skipif(os.name != "nt", reason="Uses Windows CurrentUser DPAPI and ACLs")
def test_windows_keys_wrap_metadata_fingerprint_recovery_and_atomic_store(tmp_path, context):
    keys = WindowsKeys(tmp_path / "keys")
    keys.initialize()
    previous = keys.active()
    keys.initialize()
    assert keys.active() == previous
    dek = os.urandom(32)
    wrapped = keys.wrap(dek, context, previous)
    assert wrapped != keys.wrap(dek, context, previous)
    current = keys.create_version()
    assert current != previous and set(keys.versions()) == {previous, current}
    assert keys.unwrap(wrapped, context, previous) == dek
    with pytest.raises(KeyUnavailable):
        keys.unwrap(wrapped, context, uuid4())
    with pytest.raises(IntegrityError):
        keys.unwrap(wrapped, Context(uuid4(), context.document, context.version), previous)
    with pytest.raises(IntegrityError):
        keys.unwrap(wrapped[:-1]+bytes([wrapped[-1]^1]), context, previous)
    field = keys.metadata(context.owner, context.version, "filename", b"synthetic")
    assert keys.metadata(context.owner, context.version, "filename", field, decrypt=True) == b"synthetic"
    with pytest.raises(IntegrityError):
        keys.metadata(context.owner, context.version, "description", field, decrypt=True)
    def digest(owner):
        operation = keys.fingerprint(owner)
        for block in (b"synthetic", b" document"):
            operation.update(block)
        return operation.digest()
    assert digest(context.owner) == digest(context.owner) != digest(uuid4())
    backup = tmp_path / "portable.lvkey"
    passphrase = "Synthetic recovery story remains local forever"
    export_keys(keys, backup, passphrase)
    restored = WindowsKeys(tmp_path / "restored")
    with pytest.raises(IntegrityError):
        restore_keys(backup, restored, passphrase+" wrong")
    assert not restored.root.exists()
    restore_keys(backup, restored, passphrase)
    assert verify_restore(keys, restored, backup) == 2
    assert not recovery_verified(keys)
    assert verify_restore(keys, restored, backup, activate=True) == 2
    assert recovery_verified(keys)
    keys.create_version()
    assert not recovery_verified(keys)
    assert restored.active() == current
    assert restored.unwrap(wrapped, context, previous) == dek
    with pytest.raises(ValueError):
        restore_keys(backup, restored, passphrase)
    store = EncryptedStore(tmp_path/"storage")
    store.prepare()
    payload = b"synthetic" * (1024 * 1024)
    identifier = uuid4()
    with store.create(identifier) as (target, staged):
        key, nonce = encrypt(BytesIO(payload), target, len(payload), context)
        target.close()
        store.publish(identifier, staged)
    with store.open(identifier) as source, open_verified(
        source, store.stage_plaintext, key, context, expected_nonce=nonce,
    ) as stage:
        assert stage.read() == payload
    assert list(store.plaintext.iterdir()) == []
    with store.create(identifier) as (target, staged):
        target.close()
        with pytest.raises(FileExistsError):
            store.publish(identifier, staged)
    assert list(store.staging.iterdir()) == []
