from datetime import timedelta
from uuid import uuid4

import pyotp
from sqlalchemy import select, update

from app.models.authentication import AuthRateBucket, AuthState
from app.models.identity import RecoveryCode, UserSecuritySettings, UserSession
from app.services.auth.security import matches_password, now, random_token, totp_step
from app.services.auth.sessions import active
from app.services.auth.store import AuthError, account, audit, revoke


class Factors:
    def __init__(self, sessions, crypto, service, accounts):
        self.sessions, self.crypto, self.service, self.accounts = sessions, crypto, service, accounts

    def state(self, db, user):
        security = db.scalar(select(UserSecuritySettings).where(UserSecuritySettings.user_id == user.id))
        state = db.get(AuthState, user.id)
        if not security or not state:
            raise AuthError(409, "security_state_unavailable")
        return security, state

    def proof(self, db, user, security, state, code, *, allow_recovery):
        if not code:
            return False
        if len(code) == 6:
            secret = self.crypto.open(user.id, "totp", security.totp_ciphertext)
            step = totp_step(secret, code, state.last_totp_step)
            if step is not None:
                state.last_totp_step = step
                return True
        elif allow_recovery:
            used = db.scalar(update(RecoveryCode).where(
                RecoveryCode.user_id == user.id,
                RecoveryCode.code_digest == self.crypto.digest("recovery", code),
                RecoveryCode.consumed_at.is_(None), RecoveryCode.revoked_at.is_(None),
            ).values(consumed_at=now()).returning(RecoveryCode.id))
            if used:
                audit(db, user.id, "recovery_code_used")
                return True
        return False

    def reauthenticate(self, db, user, data):
        security, state = self.state(db, user)
        if not matches_password(user.password_hash, data.current_password):
            raise AuthError(403, "reauthentication_failed")
        if security.totp_enabled and not self.proof(db, user, security, state, data.code, allow_recovery=False):
            raise AuthError(403, "reauthentication_failed")
        return security, state

    def begin(self, db, user, data):
        security, state = self.reauthenticate(db, user, data)
        if security.totp_enabled:
            raise AuthError(409, "factor_already_enabled")
        secret = pyotp.random_base32()
        state.pending_totp = self.crypto.seal(user.id, "totp-pending", secret)
        state.pending_until = now() + timedelta(minutes=10)
        return secret, pyotp.TOTP(secret).provisioning_uri(user.email_normalized, issuer_name="LifeVault")

    def confirm(self, db, user, current, code):
        security, state = self.state(db, user)
        if security.totp_enabled or not state.pending_until or state.pending_until <= now():
            raise AuthError(409, "setup_expired")
        secret = self.crypto.open(user.id, "totp-pending", state.pending_totp)
        matched = totp_step(secret, code, None)
        if matched is None:
            raise AuthError(403, "invalid_factor")
        state.pending_totp, state.pending_until, state.last_totp_step = None, None, matched
        security.totp_ciphertext = self.crypto.seal(user.id, "totp", secret)
        security.totp_key_ref, security.totp_enabled = "auth-v1", True
        codes = self.recovery_codes(db, user)
        revoke(db, user.id, "factor_enabled", UserSession.id != current.id)
        audit(db, user.id, "factor_enabled")
        return codes

    def recovery_codes(self, db, user, *, generate=True):
        db.execute(update(RecoveryCode).where(
            RecoveryCode.user_id == user.id, RecoveryCode.consumed_at.is_(None), RecoveryCode.revoked_at.is_(None),
        ).values(revoked_at=now()))
        codes = [random_token()[:18] for _ in range(8)] if generate else []
        db.add_all([RecoveryCode(user_id=user.id, code_digest=self.crypto.digest("recovery", code)) for code in codes])
        return codes

    def challenge(self, data, agent, limiter, ip):
        claims = self.crypto.decode("factor", data.challenge)
        limiter.consume("factor", ip, str(claims["sub"]) if claims else None)
        if not claims:
            raise AuthError(401, "invalid_factor")
        issued = None
        with self.sessions.begin() as db:
            user = account(db, claims["sub"], lock=True)
            if active(user) and self.accounts.challenge_binding(user) == claims.get("bound"):
                security, state = self.state(db, user)
                marker = self.crypto.digest("factor-used", str(claims["sid"]))
                if security.totp_enabled and not db.get(AuthRateBucket, marker):
                    if self.proof(db, user, security, state, data.code, allow_recovery=True):
                        db.add(AuthRateBucket(bucket=marker, attempts=1, expires_at=now() + timedelta(minutes=5)))
                        issued = self.accounts.complete_login(db, user, agent)
        if not issued:
            raise AuthError(401, "invalid_factor")
        return issued

    def challenge_token(self, user_id, bound):
        return self.crypto.encode("factor", user_id, uuid4(), 300, bound=bound)
