import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email import policy
from email.parser import BytesParser
import os
import re
import secrets
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import SecretStr
import pyotp
import pytest
from sqlalchemy import select

from app.core.auth_settings import AuthSettings
from app.core.database import postgres_engine
from app.core.settings import Settings
from app.main import create_app
from app.models.identity import EmailVerificationToken, PasswordResetToken, User, UserSecuritySettings
from app.services.auth.security import Crypto, PASSWORDS, now, random_token, strong_password, totp_step

ORIGIN = "http://testserver"
PASSWORD = "Ravens carry seven velvet apricots"
NEW = "Copper lanterns shine across the winter harbor"
DB = os.environ.get("DATABASE_URL") if os.getenv("LIFEVAULT_SCHEMA_TEST") == "1" else None


def key():
    return SecretStr(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())


def config(directory=None):
    return AuthSettings(_env_file=None, web_origin="https://testserver", secure_cookies=True,
                        signing_key=key(), encryption_key=key(), digest_key=key(), mail_directory=directory)


def test_password_policy_and_signed_crypto_roundtrip(monkeypatch):
    assert not strong_password("password12345678")
    assert strong_password("Pañuelo suave sobre nieve violeta")
    assert not strong_password("a" * 129)
    encoded = PASSWORDS.hash(PASSWORD)
    assert encoded.startswith("$argon2id$") and PASSWORDS.verify(encoded, PASSWORD)
    c = Crypto(config())
    who, ref = uuid4(), uuid4()
    signed = c.encode("access", who, ref, 300)
    assert c.decode("access", signed)["sid"] == ref
    assert Crypto(config()).decode("access", signed) is None
    assert c.decode("access", c.encode("access", who, ref, -1)) is None
    assert c.decode("factor", signed) is None
    encrypted = c.seal(who, "totp", "synthetic")
    assert encrypted != c.seal(who, "totp", "synthetic")
    assert c.open(who, "totp", encrypted) == "synthetic"
    from cryptography.exceptions import InvalidTag
    with pytest.raises(InvalidTag):
        c.open(ref, "totp", encrypted)
    with pytest.raises(InvalidTag):
        c.open(who, "totp", encrypted[:-1] + bytes([encrypted[-1] ^ 1]))
    with pytest.raises(ValueError):
        Crypto(AuthSettings(_env_file=None, signing_key=None, digest_key=None, encryption_key=None))
    otp = pyotp.TOTP(pyotp.random_base32())
    instant = datetime.fromtimestamp(1700000000, tz=timezone.utc)
    monkeypatch.setattr("app.services.auth.security.now", lambda: instant)
    code = otp.at(instant)
    step = totp_step(otp.secret, code, None)
    assert step is not None and totp_step(otp.secret, code, step) is None


def test_fail_closed_and_cors_without_auth_keys():
    app = create_app(Settings(_env_file=None, database_url=None), AuthSettings(_env_file=None))
    client = TestClient(app)
    assert client.get("/api/v1/auth/me").status_code == 503
    assert "access-control-allow-origin" not in client.options("/api/v1/auth/login", headers={
        "Origin": "https://untrusted.invalid", "Access-Control-Request-Method": "POST",
    }).headers


@pytest.fixture
def workspace(tmp_path):
    if not DB:
        pytest.skip("Requires an explicitly isolated PostgreSQL database.")
    from sqlalchemy import make_url
    assert make_url(DB).database.startswith("lifevault_test_")
    cfg = config(tmp_path / "mail")
    settings = Settings(_env_file=None, app_env="test", database_url=DB, local_storage_root=tmp_path)
    app = create_app(settings, cfg)
    return app, cfg.mail_directory


class Browser:
    def __init__(self, app):
        self.client = TestClient(app, base_url="https://testserver")
        self.csrf = self.client.get("/api/v1/auth/csrf").json()["csrf"]

    def post(self, route, data=None, **kwargs):
        return self.client.post("/api/v1/auth/" + route, json=data,
                                headers={"Origin": "https://testserver", "X-CSRF-Token": self.csrf}, **kwargs)


def inbox(directory, address, subject):
    for f in directory.iterdir():
        message = BytesParser(policy=policy.default).parsebytes(f.read_bytes())
        if message["To"] == address and message["Subject"] == subject:
            return re.search(r"#token=([A-Za-z0-9_-]+)", message.get_body(preferencelist=("plain",)).get_content())[1]
    raise AssertionError("Expected a captured message")


def registration(email):
    return dict(email=email, display_name="Synthetic Account", password=PASSWORD, confirm_password=PASSWORD, accept_terms=True)


def onboard(browser, mail):
    email = f"{uuid4().hex}@example.invalid"
    assert browser.post("register", registration(email)).status_code == 202
    token = inbox(mail, email, "Verify your email")
    assert browser.post("verify-email", {"token": token}).json()["status"] == "completed"
    return email


def login(browser, email, password=PASSWORD):
    return browser.post("login", {"email": email, "password": password})


def test_register_verify_login_profile_sessions_and_revocation(workspace):
    app, mail = workspace
    one, two = Browser(app), Browser(app)
    email = f"{uuid4().hex}@example.invalid"
    assert one.post("register", registration(email) | {"accept_terms": False}).status_code == 422
    assert one.post("register", registration(email) | {"role": "administrator"}).status_code == 422
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda b: b.post("register", registration(email)), (one, two)))
    assert all(r.status_code == 202 and r.json() == {"status": "accepted"} for r in results)
    token = inbox(mail, email, "Verify your email")
    assert login(one, email).status_code == 401
    assert one.post("verify-email", {"token": token}).json()["status"] == "completed"
    assert one.post("verify-email", {"token": token}).json()["status"] == "already_verified"
    assert login(one, email, "wrong password").status_code == 401
    signed = login(one, email)
    assert signed.status_code == 200
    assert "HttpOnly" in signed.headers["set-cookie"] and "Secure" in signed.headers["set-cookie"]
    assert login(two, email).status_code == 200
    assert one.client.get("/api/v1/auth/me").json()["roles"] == ["member"]
    assert one.client.patch("/api/v1/users/me/profile", json={}).status_code == 403
    profile = dict(display_name="Updated Person", language="hi", timezone="Asia/Kolkata",
                   theme="dark", preferred_currency="INR", notification_enabled=False)
    assert one.client.patch("/api/v1/users/me/profile", json=profile, headers={
        "Origin": "https://testserver", "X-CSRF-Token": one.csrf,
    }).status_code == 200
    assert one.client.get("/api/v1/users/me/profile").json()["theme"] == "dark"
    sessions = one.client.get("/api/v1/auth/sessions").json()
    assert len(sessions) == 2
    target = next(row for row in sessions if not row["current"])
    assert one.client.delete("/api/v1/auth/sessions/" + target["id"], headers={
        "Origin": "https://testserver", "X-CSRF-Token": one.csrf,
    }).status_code == 204
    assert two.client.get("/api/v1/auth/me").status_code == 401
    assert one.post("logout-all").status_code == 204
    assert one.client.get("/api/v1/auth/me").status_code == 401


def test_refresh_reuse_and_password_reset(workspace):
    app, mail = workspace
    browser = Browser(app)
    email = onboard(browser, mail)
    assert login(browser, email).status_code == 200
    old_refresh = browser.client.cookies.get("lv_refresh")
    assert browser.post("refresh").status_code == 200
    current_access = browser.client.cookies.get("lv_access")
    browser.client.cookies.set("lv_refresh", old_refresh, domain="testserver.local", path="/api/v1/auth")
    assert browser.post("refresh").status_code == 401
    browser.client.cookies.set("lv_access", current_access, domain="testserver.local", path="/api/v1")
    assert browser.client.get("/api/v1/auth/me").status_code == 401
    assert login(browser, email).status_code == 200
    assert browser.post("forgot-password", {"email": email}).status_code == 202
    assert browser.post("forgot-password", {"email": email}).status_code == 429
    token = inbox(mail, email, "Reset your password")
    payload = {"token": token, "password": NEW, "confirm_password": NEW}
    assert browser.post("reset-password", payload).status_code == 200
    assert browser.post("reset-password", payload).status_code == 400
    assert browser.client.get("/api/v1/auth/me").status_code == 401
    assert login(browser, email, NEW).status_code == 200
    assert browser.post("change-password", {"current_password": NEW, "password": PASSWORD,
                                            "confirm_password": PASSWORD}).status_code == 200
    assert browser.client.get("/api/v1/auth/me").status_code == 200


def test_totp_recovery_codes_and_security_activity(workspace):
    app, mail = workspace
    browser = Browser(app)
    email = onboard(browser, mail)
    assert login(browser, email).status_code == 200
    response = browser.post("2fa/setup", {"current_password": PASSWORD})
    assert response.status_code == 200
    result = response.json()
    assert result["qr_image"].startswith("data:image/svg+xml;base64,")
    assert browser.post("2fa/confirm", {"code": "invalid"}).status_code == 403
    totp = pyotp.TOTP(result["manual_key"])
    setup_code = totp.now()
    codes = browser.post("2fa/confirm", {"code": setup_code}).json()["recovery_codes"]
    assert len(codes) == 8
    engine = postgres_engine(DB)
    try:
        with engine.connect() as conn:
            security = conn.execute(select(UserSecuritySettings.totp_ciphertext).join(
                User, User.id == UserSecuritySettings.user_id,
            ).where(User.email_normalized == email)).scalar_one()
        assert result["manual_key"].encode() not in security
    finally:
        engine.dispose()
    assert browser.post("logout").status_code == 204
    data = login(browser, email).json()
    assert data["status"] == "factor_required"
    assert browser.post("2fa/challenge", {"challenge": data["challenge"], "code": setup_code}).status_code == 401
    assert browser.post("2fa/challenge", {"challenge": data["challenge"], "code": codes[0]}).status_code == 200
    assert browser.post("logout").status_code == 204
    again = login(browser, email).json()
    assert browser.post("2fa/challenge", {"challenge": again["challenge"], "code": codes[0]}).status_code == 401
    assert browser.post("2fa/challenge", {"challenge": again["challenge"], "code": codes[1]}).status_code == 200
    later = totp.at(now() + timedelta(seconds=30))
    assert browser.post("2fa/disable", {"current_password": PASSWORD, "code": later}).status_code == 200
    events = browser.client.get("/api/v1/users/me/security-activity").json()
    assert {"recovery_code_used", "factor_enabled", "factor_disabled"} <= {event["event"] for event in events}
    assert all(secret not in str(events) for secret in (PASSWORD, result["manual_key"], *codes))


def test_expired_verification_token_and_resend_limits(workspace):
    app, mail = workspace
    browser = Browser(app)
    email = f"{uuid4().hex}@example.invalid"
    browser.post("register", registration(email))
    raw = inbox(mail, email, "Verify your email")
    engine = postgres_engine(DB)
    try:
        from sqlalchemy import update
        with engine.begin() as conn:
            conn.execute(update(EmailVerificationToken).where(
                EmailVerificationToken.user_id == select(User.id).where(User.email_normalized == email).scalar_subquery(),
            ).values(created_at=now()-timedelta(hours=2), expires_at=now()-timedelta(hours=1)))
        assert browser.post("verify-email", {"token": raw}).status_code == 410
        assert browser.post("resend-verification", {"email": email}).status_code == 202
        limited = browser.post("resend-verification", {"email": email})
        assert limited.status_code == 429 and int(limited.headers["Retry-After"]) > 0
    finally:
        engine.dispose()
