"""Current-user DPAPI key registry. Registry files contain only sealed key material."""
import ctypes
import hashlib
import hmac
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
from typing import Protocol
from uuid import UUID, uuid4

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.services.storage.local import LocalObjectStore
from .engine import Context, IntegrityError, KeyUnavailable, SizeLimit


class KeyProvider(Protocol):
    reference: str
    def active(self) -> UUID: ...
    def versions(self) -> tuple[UUID, ...]: ...
    def wrap(self, key: bytes, context: Context, version: UUID) -> bytes: ...
    def unwrap(self, wrapped: bytes, context: Context, version: UUID) -> bytes: ...


class Blob(ctypes.Structure):
    _fields_ = [("length", ctypes.c_uint32), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def dpapi(data: bytes, label: bytes, *, decrypt: bool) -> bytes:
    if os.name != "nt":
        raise KeyUnavailable("Windows CurrentUser DPAPI is required")
    raw = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    entropy = (ctypes.c_ubyte * len(label)).from_buffer_copy(label)
    source, purpose, result = Blob(len(data), raw), Blob(len(label), entropy), Blob()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    call = crypt32.CryptUnprotectData if decrypt else crypt32.CryptProtectData
    call.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob),
                     ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(Blob)]
    call.restype = ctypes.c_int
    if not call(ctypes.byref(source), None, ctypes.byref(purpose), None, None, 1, ctypes.byref(result)):
        raise KeyUnavailable("Windows could not open or protect the document key")
    try:
        return ctypes.string_at(result.data, result.length)
    finally:
        ctypes.memset(result.data, 0, result.length)
        kernel32.LocalFree(result.data)


def private_directory(path: Path, *, initialize: bool = False) -> None:
    if os.name != "nt":
        raise KeyUnavailable("Windows private directories are required")
    if initialize:
        LocalObjectStore(path).prepare()
    else:
        LocalObjectStore(path)._checked_root()
    script = r"""
$ErrorActionPreference = 'Stop'
$p = $env:LIFEVAULT_PRIVATE_CHECK_PATH
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User
$acl = Get-Acl -LiteralPath $p
$owner = $acl.GetOwner([Security.Principal.SecurityIdentifier])
if ($owner.Value -ne $sid.Value) { throw 'Directory owner mismatch' }
if ($env:LIFEVAULT_PRIVATE_CHECK_INIT -eq '1') {
    $acl = New-Object Security.AccessControl.DirectorySecurity

    $acl.SetAccessRuleProtection($true, $false)
    $rule = [Security.AccessControl.FileSystemAccessRule]::new(
        $sid, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow')
    $acl.AddAccessRule($rule)
    [IO.Directory]::SetAccessControl($p, $acl)
    $acl = Get-Acl -LiteralPath $p
}
$rules = @($acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier]))
if (!$acl.AreAccessRulesProtected -or $rules.Count -ne 1 -or
    $rules[0].IdentityReference.Value -ne $sid.Value -or
    $rules[0].AccessControlType -ne 'Allow' -or $rules[0].FileSystemRights -ne 'FullControl' -or
    [int]$rules[0].InheritanceFlags -ne 3 -or [int]$rules[0].PropagationFlags -ne 0) {
    throw 'Private directory ACL verification failed'
}
"""
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            env={**os.environ, "LIFEVAULT_PRIVATE_CHECK_PATH": str(path),
                 "LIFEVAULT_PRIVATE_CHECK_INIT": "1" if initialize else "0"},
            capture_output=True, creationflags=0x08000000, timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise KeyUnavailable("Windows private directory verification unavailable") from None
    if result.returncode:
        raise KeyUnavailable("Owner-only Windows ACL verification failed")


class WindowsKeys:
    reference = "windows-dpapi-current-user"

    def __init__(self, root: Path):
        self.root = root

    def _store(self, name: str, data: bytes, *, replace: bool = False):
        fd, raw = tempfile.mkstemp(prefix=".pending-", dir=self.root)
        staged = Path(raw)
        try:
            with os.fdopen(fd, "wb") as file:
                file.write(data)
                file.flush()
                os.fsync(file.fileno())
            target = self.root / name
            if replace:
                os.replace(staged, target)
            else:
                os.rename(staged, target)  # Windows rename rejects an existing target.
        finally:
            staged.unlink(missing_ok=True)

    def _read(self, name: str, limit: int) -> bytes:
        from app.services.storage.local import is_redirected
        import stat
        path = self.root / name
        try:
            info = path.lstat()
            if is_redirected(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise KeyUnavailable("Invalid document key registry entry")
            with path.open("rb") as file:
                value = file.read(limit + 1)
        except OSError:
            raise KeyUnavailable("Document key registry entry unavailable") from None
        if not value or len(value) > limit:
            raise KeyUnavailable("Invalid document key registry entry")
        return value

    def _key(self, name: str) -> bytes:
        key = dpapi(self._read(name, 16384), b"LifeVault/keys/v1/" + name.encode(), decrypt=True)
        if len(key) != 32:
            raise KeyUnavailable("Invalid document key size")
        return key

    def initialize(self):
        if self.root.exists():
            self.check()
            return
        private_directory(self.root, initialize=True)
        for name in ("metadata", "fingerprints"):
            self._store(name, dpapi(secrets.token_bytes(32), b"LifeVault/keys/v1/" + name.encode(), decrypt=False))
        self.create_version()

    def check(self):
        private_directory(self.root)
        version = self.active()
        self._key(version.hex)
        self._key("metadata")
        self._key("fingerprints")

    def active(self) -> UUID:
        try:
            version = UUID(hex=self._read("active", 32).decode("ascii"))
        except (ValueError, UnicodeError):
            raise KeyUnavailable("Invalid active document key version") from None
        if version.version != 4:
            raise KeyUnavailable("Invalid active document key version")
        return version

    def versions(self) -> tuple[UUID, ...]:
        import re
        return tuple(UUID(hex=p.name) for p in sorted(self.root.iterdir())
                     if re.fullmatch(r"[a-f0-9]{32}", p.name))

    def create_version(self) -> UUID:
        version = uuid4()
        name = version.hex
        self._store(name, dpapi(secrets.token_bytes(32), b"LifeVault/keys/v1/" + name.encode(), decrypt=False))
        self._key(name)
        self._store("active", name.encode("ascii"), replace=True)
        return version

    def wrap(self, key: bytes, context: Context, version: UUID) -> bytes:
        if len(key) != 32:
            raise IntegrityError("Invalid document key length")
        nonce = secrets.token_bytes(12)
        associated = context.aad(b"wrap") + version.bytes
        return nonce + AESGCM(self._key(version.hex)).encrypt(nonce, key, associated)

    def unwrap(self, wrapped: bytes, context: Context, version: UUID) -> bytes:
        if len(wrapped) != 60:
            raise IntegrityError("Invalid wrapped document key")
        try:
            return AESGCM(self._key(version.hex)).decrypt(
                wrapped[:12], wrapped[12:], context.aad(b"wrap") + version.bytes)
        except InvalidTag:
            raise IntegrityError("Wrapped document key authentication failed") from None

    def fingerprint(self, owner: UUID):
        owner_key = hmac.digest(self._key("fingerprints"), b"LifeVault/fingerprint/v1/" + owner.bytes, "sha256")
        return hmac.new(owner_key, digestmod=hashlib.sha256)

    def tag_fingerprint(self, owner: UUID, label: str) -> bytes:
        key = hmac.digest(self._key("fingerprints"), b"LifeVault/tag-label/v1/" + owner.bytes, "sha256")
        return hmac.digest(key, label.casefold().encode("utf-8"), "sha256")

    def metadata(self, owner: UUID, record: UUID, field: str, value: bytes, *, decrypt: bool = False):
        purpose = field.encode("utf-8")
        if not 1 <= len(purpose) <= 64 or len(value) > 1024 * 1024 + 29:
            raise SizeLimit("Sensitive metadata exceeds supported limits")
        associated = b"LifeVault/metadata/v1/" + owner.bytes + record.bytes + purpose
        cipher = AESGCM(self._key("metadata"))
        if decrypt:
            if len(value) < 29 or value[0] != 1:
                raise IntegrityError("Invalid metadata format")
            try:
                return cipher.decrypt(value[1:13], value[13:], associated)
            except InvalidTag:
                raise IntegrityError("Sensitive metadata authentication failed") from None
        if len(value) > 1024 * 1024:
            raise SizeLimit("Sensitive metadata exceeds supported limits")
        nonce = secrets.token_bytes(12)
        return b"\x01" + nonce + cipher.encrypt(nonce, value, associated)
