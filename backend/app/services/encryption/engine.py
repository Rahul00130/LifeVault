"""Versioned AES-GCM streams. Plaintext is returned only after full authentication."""
from contextlib import contextmanager
from dataclasses import dataclass
from io import BytesIO
from secrets import token_bytes
from struct import Struct
from threading import BoundedSemaphore
from typing import BinaryIO
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

HEADER = Struct(">4sBQ12s")
MAX_SIZE = 100 * 1024 * 1024
CHUNK = 256 * 1024
TAG_SIZE = 16
LIMIT = BoundedSemaphore(2)


class EncryptionError(Exception):
    pass


class IntegrityError(EncryptionError):
    pass


class SizeLimit(EncryptionError):
    pass


class UnsupportedFormat(EncryptionError):
    pass


class KeyUnavailable(EncryptionError):
    pass


class AccessDenied(EncryptionError):
    pass


@dataclass(frozen=True)
class Context:
    owner: UUID
    document: UUID
    version: UUID

    def aad(self, purpose: bytes) -> bytes:
        return b"LifeVault/document/v1/" + purpose + b"\0" + self.owner.bytes + self.document.bytes + self.version.bytes


def _read(source: BinaryIO, size: int) -> bytes:
    data = bytearray()
    while len(data) < size:
        part = source.read(size - len(data))
        if not part:
            raise IntegrityError("Incomplete encrypted stream")
        data.extend(part)
    return bytes(data)


def encrypt(source: BinaryIO, target: BinaryIO, size: int, context: Context, *, observe=None,
            chunk_size: int = CHUNK) -> tuple[bytes, bytes]:
    if not 0 <= size <= MAX_SIZE or not 4096 <= chunk_size <= 1024 * 1024:
        raise SizeLimit("Document size or I/O block is outside supported limits")
    key, nonce = token_bytes(32), token_bytes(12)
    header = HEADER.pack(b"LVDF", 1, size, nonce)
    with LIMIT:
        operation = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
        operation.authenticate_additional_data(context.aad(b"content") + header)
        target.write(header)
        remaining = size
        while remaining:
            block = _read(source, min(remaining, chunk_size))
            if observe is not None:
                observe(block)
            target.write(operation.update(block))
            remaining -= len(block)
        if source.read(1):
            raise IntegrityError("Source size changed")
        target.write(operation.finalize() + operation.tag)
    return key, nonce


@contextmanager
def open_verified(source: BinaryIO, stage_factory, key: bytes, context: Context,
                  *, expected_nonce: bytes | None = None, expected_size: int | None = None):
    """The trusted staging factory must return a private, disposable binary file context."""
    if len(key) != 32:
        raise IntegrityError("Invalid document key")
    with stage_factory() as stage:
        with LIMIT:
            header = _read(source, HEADER.size)
            magic, version, remaining, nonce = HEADER.unpack(header)
            if magic != b"LVDF" or version != 1:
                raise UnsupportedFormat("Unsupported encrypted file format")
            if remaining > MAX_SIZE:
                raise SizeLimit("Encrypted file exceeds the supported limit")
            if ((expected_nonce is not None and expected_nonce != nonce)
                    or (expected_size is not None and expected_size != remaining)):
                raise IntegrityError("Invalid encrypted file metadata")
            operation = Cipher(algorithms.AES(key), modes.GCM(nonce)).decryptor()
            operation.authenticate_additional_data(context.aad(b"content") + header)
            while remaining:
                block = _read(source, min(remaining, CHUNK))
                stage.write(operation.update(block))
                remaining -= len(block)
            tag = _read(source, TAG_SIZE)
            if source.read(1):
                raise IntegrityError("Unexpected encrypted stream suffix")
            try:
                stage.write(operation.finalize_with_tag(tag))
            except InvalidTag:
                raise IntegrityError("Encrypted document authentication failed") from None
        stage.seek(0)
        yield stage


def encrypt_bytes(data: bytes, context: Context) -> tuple[bytes, bytes]:
    if len(data) > 1024 * 1024:
        raise SizeLimit("Use private file staging for larger inputs")
    target = BytesIO()
    key, _ = encrypt(BytesIO(data), target, len(data), context)
    return target.getvalue(), key


def decrypt_bytes(data: bytes, key: bytes, context: Context) -> bytes:
    if len(data) > 1024 * 1024 + HEADER.size + TAG_SIZE:
        raise SizeLimit("Use private file staging for larger inputs")
    with open_verified(BytesIO(data), BytesIO, key, context) as stage:
        return stage.read()
