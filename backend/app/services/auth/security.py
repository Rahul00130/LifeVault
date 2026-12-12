import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timezone
from functools import lru_cache
from uuid import UUID

import jwt
import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def now() -> datetime:
    return datetime.now(timezone.utc)


def random_token() -> str:
    return secrets.token_urlsafe(32)


def load_key(value) -> bytes:
    if value is None:
        raise ValueError("Authentication requires initialized keys")
    key = base64.b64decode(value.get_secret_value(), altchars=b"-_", validate=True)
    if len(key) != 32:
        raise ValueError("Authentication keys must contain 32 bytes")
    return key


PASSWORDS = PasswordHasher(time_cost=2, memory_cost=32768, parallelism=1)
COMMON = {
    "password", "password123", "password12345678", "123456789012345",
    "1234567890123456", "qwertyuiopasdfgh", "correcthorsebatterystaple",
    "letmeinletmeinletmein", "iloveyouiloveyou", "changemechangeme",
    "adminadminadmin", "welcome123456789", "lifevaultlifevault",
}


def strong_password(password: str, email: str = "") -> bool:
    folded = password.casefold()
    local = email.partition("@")[0].lower()
    return (15 <= len(password) <= 128 and folded not in COMMON
            and len(set(folded)) > 2 and password == password.strip()
            and (not local or folded not in {local, local + "1234567890"}))


@lru_cache(maxsize=1)
def dummy_hash() -> str:
    return PASSWORDS.hash(random_token())


def matches_password(encoded: str | None, password: str) -> bool:
    try:
        return PASSWORDS.verify(encoded or dummy_hash(), password) and encoded is not None
    except (VerificationError, InvalidHashError):
        return False


class Crypto:
    def __init__(self, settings):
        self.settings = settings
        self.signing = load_key(settings.signing_key)
        self.digest_key = load_key(settings.digest_key)
        key = load_key(settings.encryption_key)
        if len({key, self.signing, self.digest_key}) != 3:
            raise ValueError("Authentication keys must be independent")
        self.aead = AESGCM(key)

    def digest(self, purpose: str, value: str) -> bytes:
        return hmac.digest(self.digest_key, f"{purpose}\0{value}".encode(), hashlib.sha256)

    def encode(self, purpose: str, user: UUID, ref: UUID, seconds: int, **claims) -> str:
        timestamp = int(now().timestamp())
        return jwt.encode({
            "sub": str(user), "sid": str(ref), "iat": timestamp, "exp": timestamp + seconds,
            "iss": self.settings.issuer, "aud": self.settings.audience, "purpose": purpose,
            **claims,
        }, self.signing, algorithm="HS256")

    def decode(self, purpose: str, token: str | None) -> dict | None:
        if not token or len(token) > 2048:
            return None
        try:
            claims = jwt.decode(token, self.signing, algorithms=["HS256"], issuer=self.settings.issuer,
                                audience=self.settings.audience, options={
                                    "require": ["sub", "sid", "iat", "exp", "iss", "aud", "purpose"],
                                })
            if claims["purpose"] != purpose:
                return None
            claims["sub"] = UUID(claims["sub"])
            claims["sid"] = UUID(claims["sid"])
            return claims
        except (jwt.InvalidTokenError, ValueError, TypeError, AttributeError):
            return None

    def seal(self, user: UUID, purpose: str, value: str) -> bytes:
        nonce = secrets.token_bytes(12)
        return b"\x01" + nonce + self.aead.encrypt(nonce, value.encode(), self.aad(user, purpose))

    def open(self, user: UUID, purpose: str, sealed: bytes) -> str:
        if len(sealed) < 29 or sealed[0] != 1:
            raise ValueError("Unsupported authentication ciphertext")
        return self.aead.decrypt(sealed[1:13], sealed[13:], self.aad(user, purpose)).decode()

    @staticmethod
    def aad(user: UUID, purpose: str) -> bytes:
        return f"lifevault/auth/v1/{purpose}/{user}".encode()


def totp_step(secret: str, code: str, previous: int | None) -> int | None:
    if len(code) != 6 or not code.isascii() or not code.isdecimal():
        return None
    totp = pyotp.TOTP(secret)
    step = int(now().timestamp()) // totp.interval
    for candidate in (step - 1, step, step + 1):
        if candidate > (previous if previous is not None else -1) and hmac.compare_digest(totp.generate_otp(candidate), code):
            return candidate
    return None
