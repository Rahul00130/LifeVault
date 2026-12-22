import base64
import hmac
from threading import Lock
from uuid import UUID

import qrcode
from qrcode.image.svg import SvgPathImage
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select

from app.core.auth_settings import AuthSettings
from app.core.database import postgres_engine, runtime_sessions
from app.models.identity import Role, UserProfile, UserRole, UserSecuritySettings, UserSession
from app.models.operations import SecurityEvent
from app.schemas import authentication as schema
from app.services.auth.accounts import Accounts
from app.services.auth.factors import Factors
from app.services.auth.mail import Mailer
from app.services.auth.security import Crypto, now, random_token
from app.services.auth.sessions import Sessions
from app.services.auth.store import AuthError, Limiter, audit, revoke

LOCK = Lock()
ACCESS, REFRESH, CSRF = "lv_access", "lv_refresh", "lv_csrf"


class AuthRuntime:
    def __init__(self, settings, config):
        if not settings.database_url or (settings.app_env == "production" and (
            not config.secure_cookies or not config.web_origin.startswith("https://")
        )):
            raise ValueError("Authentication configuration is incomplete")
        self.config = config
        self.crypto = Crypto(config)
        self.mailer = Mailer(config, settings.app_env)
        self.engine = postgres_engine(settings.database_url.get_secret_value(), pooled=True, statement_timeout_ms=10000)
        self.db = runtime_sessions(self.engine)
        self.sessions = Sessions(self.db, self.crypto, config)
        self.accounts = Accounts(self.db, self.crypto, config, self.mailer, self.sessions)
        self.factors = Factors(self.db, self.crypto, self.sessions, self.accounts)
        self.limits = Limiter(self.db, self.crypto, config)

    def cookie(self, response, key, value, path, seconds):
        response.set_cookie(key, value, max_age=seconds, path=path, httponly=True,
                            secure=self.config.secure_cookies, samesite="strict")

    def establish(self, response, bundle):
        access, refresh, remaining = bundle
        self.cookie(response, ACCESS, access, "/api/v1", self.config.access_seconds)
        self.cookie(response, REFRESH, refresh, "/api/v1/auth", remaining)

    def clear(self, response):
        self.cookie(response, ACCESS, "", "/api/v1", 0)
        self.cookie(response, REFRESH, "", "/api/v1/auth", 0)


def runtime(request: Request):
    state = request.app.state
    if not state.auth_runtime:
        with LOCK:
            if not state.auth_runtime:
                try:
                    state.auth_runtime = AuthRuntime(state.settings, state.auth_settings or AuthSettings())
                except (ValueError, OSError):
                    raise AuthError(503, "authentication_unavailable") from None
    return state.auth_runtime


def csrf_guard(request: Request, rt=Depends(runtime)):
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    cookie, header = request.cookies.get(CSRF, ""), request.headers.get("X-CSRF-Token", "")
    if (request.headers.get("Origin") != rt.config.web_origin or len(cookie) != 43
            or not cookie.isascii() or not header.isascii() or not hmac.compare_digest(cookie, header)):
        raise AuthError(403, "csrf_failed")


router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"], dependencies=[Depends(csrf_guard)])
users = APIRouter(prefix="/api/v1/users/me", tags=["Account"], dependencies=[Depends(csrf_guard)])


def ip(request):
    return request.client.host if request.client else "unknown"


@router.get("/csrf")
def csrf(request: Request, response: Response, rt=Depends(runtime)):
    origin = request.headers.get("Origin")
    if origin and origin != rt.config.web_origin:
        raise AuthError(403, "csrf_failed")
    token = request.cookies.get(CSRF)
    if not token or len(token) != 43 or not token.isascii():
        token = random_token()
    rt.cookie(response, CSRF, token, "/", rt.config.refresh_seconds)
    return {"csrf": token}


@router.post("/register", status_code=202)
def register(data: schema.Register, request: Request, rt=Depends(runtime)):
    rt.limits.consume("register", ip(request), data.email)
    rt.accounts.register(data)
    return {"status": "accepted"}


@router.post("/login")
def login(data: schema.Login, request: Request, response: Response, rt=Depends(runtime)):
    rt.limits.consume("login", ip(request), data.email)
    result = rt.accounts.login(data, request.headers.get("user-agent", "")[:512])
    if result[0] == "factor":
        return {"status": "factor_required", "challenge": rt.factors.challenge_token(result[1], result[2])}
    rt.establish(response, result[1])
    return {"status": "authenticated"}


@router.post("/refresh")
def refresh(request: Request, response: Response, rt=Depends(runtime)):
    refresh_cookie = request.cookies.get(REFRESH)
    rt.limits.consume("refresh", ip(request), None)
    rt.establish(response, rt.sessions.rotate(refresh_cookie))
    return {"status": "authenticated"}


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, rt=Depends(runtime)):
    rt.sessions.logout(request.cookies.get(REFRESH), request.cookies.get(ACCESS))
    rt.clear(response)


def current(request, db, rt, **kwargs):
    return rt.sessions.authenticate(db, request.cookies.get(ACCESS), **kwargs)


def roles(db, user_id):
    return list(db.scalars(select(Role.code).join(UserRole, UserRole.role_id == Role.id).where(
        UserRole.user_id == user_id, UserRole.revoked_at.is_(None),
    ).order_by(Role.code)))


def require_role(role):
    def dependency(request: Request, rt=Depends(runtime)):
        with rt.db() as db:
            user, _ = current(request, db, rt)
            if role not in roles(db, user.id):
                raise AuthError(403, "permission_denied")
            return user.id
    return dependency


@router.get("/me")
def me(request: Request, rt=Depends(runtime)):
    with rt.db() as db:
        user, session = current(request, db, rt)
        security = db.scalar(select(UserSecuritySettings).where(UserSecuritySettings.user_id == user.id))
        profile = db.scalar(select(UserProfile).where(UserProfile.owner_id == user.id))
        return {"id": user.id, "email": user.email_normalized, "verified": True,
                "sharing_available": request.app.state.settings.sharing_available,
                "public_links_available": request.app.state.settings.public_links_available,
                "link_password_required": request.app.state.settings.app_env != "test",
                "display_name": profile.display_name if profile else user.email_normalized,
                "theme": profile.theme if profile else "system", "two_factor": bool(security and security.totp_enabled),
                "roles": roles(db, user.id), "session_id": session.id, "last_login_at": user.last_login_at}


@router.post("/verify-email")
def verify(data: schema.LinkToken, request: Request, rt=Depends(runtime)):
    rt.limits.consume("verification_token", ip(request), None)
    return {"status": rt.accounts.consume_link(data.token, "verify")}


@router.post("/resend-verification", status_code=202)
def resend(data: schema.EmailInput, request: Request, rt=Depends(runtime)):
    rt.limits.consume("resend", ip(request), data.email, cooldown=True)
    rt.accounts.request_link(data.email, "verify")
    return {"status": "accepted", "retry_after": rt.config.resend_seconds}


@router.post("/forgot-password", status_code=202)
def forgot(data: schema.EmailInput, request: Request, rt=Depends(runtime)):
    rt.limits.consume("reset_request", ip(request), data.email, cooldown=True)
    rt.accounts.request_link(data.email, "reset")
    return {"status": "accepted"}


@router.post("/reset-password")
def reset(data: schema.ResetPassword, request: Request, rt=Depends(runtime)):
    rt.limits.consume("reset_token", ip(request), None)
    return {"status": rt.accounts.consume_link(data.token, "reset", data)}


@router.post("/change-password")
def change_password(data: schema.ChangePassword, request: Request, response: Response, rt=Depends(runtime)):
    sensitive_limit(request, rt)
    with rt.db.begin() as db:
        user, session = current(request, db, rt, lock=True)
        rt.factors.reauthenticate(db, user, data)
        user.password_hash = rt.accounts.password_hash(data, user.email_normalized)
        revoke(db, user.id, "password_change")
        audit(db, user.id, "password_changed")
        bundle = rt.sessions.issue(db, user, request.headers.get("user-agent", "")[:512])
        email = user.email_normalized
    rt.establish(response, bundle)
    rt.accounts.alert(email, "Password changed")
    return {"status": "completed"}


def sensitive_limit(request, rt):
    with rt.db() as db:
        user, _ = current(request, db, rt)
        owner = str(user.id)
    rt.limits.consume("security_action", ip(request), owner)


@router.post("/2fa/setup")
def setup(data: schema.Reauthenticate, request: Request, rt=Depends(runtime)):
    sensitive_limit(request, rt)
    with rt.db.begin() as db:
        user, _ = current(request, db, rt, lock=True, recent=True)
        secret, uri = rt.factors.begin(db, user, data)
        qr = qrcode.make(uri, image_factory=SvgPathImage).to_string()
    return {"manual_key": secret, "qr_image": "data:image/svg+xml;base64," + base64.b64encode(qr).decode()}


@router.post("/2fa/confirm")
def confirm(data: schema.VerifyCode, request: Request, rt=Depends(runtime)):
    sensitive_limit(request, rt)
    with rt.db.begin() as db:
        user, session = current(request, db, rt, lock=True, recent=True)
        recovery = rt.factors.confirm(db, user, session, data.code)
        email = user.email_normalized
    rt.accounts.alert(email, "Two-factor authentication enabled")
    return {"recovery_codes": recovery}


@router.post("/2fa/challenge")
def challenge(data: schema.Challenge, request: Request, response: Response, rt=Depends(runtime)):
    bundle = rt.factors.challenge(data, request.headers.get("user-agent", "")[:512], rt.limits, ip(request))
    rt.establish(response, bundle)
    return {"status": "authenticated"}


@router.post("/2fa/disable")
def disable(data: schema.Reauthenticate, request: Request, rt=Depends(runtime)):
    sensitive_limit(request, rt)
    with rt.db.begin() as db:
        user, session = current(request, db, rt, lock=True, recent=True)
        security, state = rt.factors.reauthenticate(db, user, data)
        if not security.totp_enabled:
            raise AuthError(409, "factor_disabled")
        security.totp_enabled, security.totp_ciphertext, security.totp_key_ref = False, None, None
        state.last_totp_step = None
        rt.factors.recovery_codes(db, user, generate=False)
        revoke(db, user.id, "factor_disabled", UserSession.id != session.id)
        audit(db, user.id, "factor_disabled")
        email = user.email_normalized
    rt.accounts.alert(email, "Two-factor authentication disabled")
    return {"status": "completed"}


@router.post("/2fa/recovery-codes/regenerate")
def regenerate(data: schema.Reauthenticate, request: Request, rt=Depends(runtime)):
    sensitive_limit(request, rt)
    with rt.db.begin() as db:
        user, _ = current(request, db, rt, lock=True, recent=True)
        security, _ = rt.factors.reauthenticate(db, user, data)
        if not security.totp_enabled:
            raise AuthError(409, "factor_disabled")
        codes = rt.factors.recovery_codes(db, user)
        audit(db, user.id, "recovery_codes_regenerated")
    return {"recovery_codes": codes}


@router.get("/sessions")
def sessions(request: Request, rt=Depends(runtime)):
    with rt.db() as db:
        user, session = current(request, db, rt)
        return rt.sessions.list(db, user, session)


@router.delete("/sessions/{session_id}", status_code=204)
def revoke_session(session_id: UUID, request: Request, response: Response, rt=Depends(runtime)):
    with rt.db.begin() as db:
        user, session = current(request, db, rt, lock=True)
        target = db.scalar(select(UserSession).where(
            UserSession.id == session_id, UserSession.user_id == user.id, UserSession.revoked_at.is_(None),
        ))
        if not target:
            raise AuthError(404, "session_not_found")
        revoke(db, user.id, "user_revocation", UserSession.token_family_id == target.token_family_id)
        audit(db, user.id, "session_revoked")
        if target.id == session.id:
            rt.clear(response)


@router.post("/logout-others", status_code=204)
def logout_others(request: Request, rt=Depends(runtime)):
    with rt.db.begin() as db:
        user, session = current(request, db, rt, lock=True)
        revoke(db, user.id, "logout_others", UserSession.token_family_id != session.token_family_id)
        audit(db, user.id, "sessions_revoked")


@router.post("/logout-all", status_code=204)
def logout_all(request: Request, response: Response, rt=Depends(runtime)):
    with rt.db.begin() as db:
        user, _ = current(request, db, rt, lock=True)
        revoke(db, user.id, "logout_all")
        audit(db, user.id, "sessions_revoked")
    rt.clear(response)


def profile_data(user, profile):
    return {"email": user.email_normalized, **{
        name: getattr(profile, name) for name in schema.ProfileInput.model_fields
    }}


@users.get("/profile")
def profile(request: Request, rt=Depends(runtime)):
    with rt.db() as db:
        user, _ = current(request, db, rt)
        record = db.scalar(select(UserProfile).where(UserProfile.owner_id == user.id))
        if not record:
            raise AuthError(404, "profile_not_found")
        return profile_data(user, record)


@users.patch("/profile")
def update_profile(data: schema.ProfileInput, request: Request, rt=Depends(runtime)):
    with rt.db.begin() as db:
        user, _ = current(request, db, rt, lock=True)
        record = db.scalar(select(UserProfile).where(UserProfile.owner_id == user.id))
        if not record:
            raise AuthError(404, "profile_not_found")
        for field, value in data.model_dump().items():
            setattr(record, field, value)
        return profile_data(user, record)


@users.get("/security-activity")
def security_activity(request: Request, rt=Depends(runtime)):
    with rt.db() as db:
        user, _ = current(request, db, rt)
        events = db.scalars(select(SecurityEvent).where(SecurityEvent.subject_id == user.id)
                            .order_by(SecurityEvent.created_at.desc(), SecurityEvent.id.desc()).limit(50))
        return [{"event": row.event_code, "outcome": row.outcome, "created_at": row.created_at} for row in events]
