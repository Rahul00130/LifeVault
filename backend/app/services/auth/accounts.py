from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from app.models.authentication import AuthState
from app.models.identity import (
    EmailVerificationToken, PasswordResetToken, Role, User, UserProfile, UserRole, UserSecuritySettings,
)
from app.services.auth.security import PASSWORDS, dummy_hash, matches_password, now, random_token, strong_password
from app.services.auth.sessions import active
from app.services.auth.store import AuthError, account, audit, revoke


class Accounts:
    def __init__(self, sessions, crypto, config, mailer, session_manager):
        self.sessions, self.crypto, self.config, self.mailer, self.session_manager = (
            sessions, crypto, config, mailer, session_manager,
        )
        dummy_hash()

    def password_hash(self, data, email=""):
        if data.password != data.confirm_password:
            raise AuthError(422, "passwords_do_not_match")
        if not strong_password(data.password, email):
            raise AuthError(422, "password_requirements")
        return PASSWORDS.hash(data.password)

    def register(self, data):
        encoded = self.password_hash(data, data.email)
        token = None
        with self.sessions.begin() as db:
            user_id = db.scalar(insert(User).values(
                email_normalized=data.email, password_hash=encoded,
            ).on_conflict_do_nothing(index_elements=[User.email_normalized]).returning(User.id))
            if user_id:
                db.add_all([
                    UserProfile(owner_id=user_id, display_name=data.display_name, preferred_currency="USD"),
                    UserSecuritySettings(user_id=user_id),
                    AuthState(user_id=user_id, accepted_at=now(), notice_version="dev-2026-12-12"),
                ])
                member = db.scalar(select(Role.id).where(Role.code == "member"))
                if member:
                    db.add(UserRole(user_id=user_id, role_id=member))
                token = self.issue_link(db, user_id, "verify")
                audit(db, user_id, "account_registration")
        if token:
            self.mail_link(data.email, token, "verify")

    def request_link(self, email, purpose):
        token = None
        with self.sessions.begin() as db:
            user = db.scalar(select(User).where(User.email_normalized == email).with_for_update())
            eligible = user and (
                (purpose == "verify" and user.status == "pending") or (purpose == "reset" and active(user))
            )
            if eligible:
                token = self.issue_link(db, user.id, purpose)
                audit(db, user.id, "verification_requested" if purpose == "verify" else "password_reset_requested")
        if token:
            self.mail_link(email, token, purpose)

    def issue_link(self, db, user_id, purpose):
        model, lifetime = self.link_type(purpose)
        timestamp = now()
        db.execute(update(model).where(
            model.user_id == user_id, model.consumed_at.is_(None), model.revoked_at.is_(None),
        ).values(revoked_at=timestamp))
        token = random_token()
        db.add(model(user_id=user_id, created_at=timestamp, token_digest=self.crypto.digest(purpose, token),
                     expires_at=timestamp + timedelta(seconds=lifetime)))
        return token

    def link_type(self, purpose):
        if purpose == "verify":
            return EmailVerificationToken, self.config.verification_seconds
        return PasswordResetToken, self.config.reset_seconds

    def mail_link(self, email, token, purpose):
        action = "verify-email" if purpose == "verify" else "reset-password"
        subject = "Verify your email" if purpose == "verify" else "Reset your password"
        self.mailer.send(email, subject, f"{subject} with this single-use LifeVault link.",
                         f"{self.config.web_origin}/{action}#token={token}")

    def consume_link(self, raw, purpose, data=None):
        encoded = self.password_hash(data) if data else None
        timestamp = now()
        model, _ = self.link_type(purpose)
        with self.sessions.begin() as db:
            token = db.scalar(select(model).where(model.token_digest == self.crypto.digest(purpose, raw)))
            if not token:
                raise AuthError(400, "invalid_link")
            user = account(db, token.user_id, lock=True)
            db.refresh(token)
            if purpose == "verify" and active(user):
                return "already_verified"
            if token.consumed_at or token.revoked_at:
                raise AuthError(400, "invalid_link")
            if token.expires_at <= timestamp:
                raise AuthError(410, "expired_link")
            if not user or (purpose == "verify" and user.status != "pending") or (purpose == "reset" and not active(user)):
                raise AuthError(400, "invalid_link")
            token.consumed_at = timestamp
            if purpose == "verify":
                user.status, user.email_verified_at = "active", timestamp
                audit(db, user.id, "email_verified")
            else:
                user.password_hash = encoded
                db.execute(update(model).where(
                    model.user_id == user.id, model.id != token.id, model.consumed_at.is_(None),
                    model.revoked_at.is_(None),
                ).values(revoked_at=timestamp))
                revoke(db, user.id, "password_reset")
                audit(db, user.id, "password_reset")
            email = user.email_normalized
        if purpose == "reset":
            self.alert(email, "Password reset completed")
        return "completed"

    def login(self, request, agent):
        encoded = None
        with self.sessions() as db:
            found = db.scalar(select(User).where(User.email_normalized == request.email))
            if found:
                user_id, encoded = found.id, found.password_hash
            else:
                user_id = None
        verified = matches_password(encoded, request.password)
        updated_hash = PASSWORDS.hash(request.password) if verified and PASSWORDS.check_needs_rehash(encoded) else None
        result = None
        with self.sessions.begin() as db:
            user = account(db, user_id, lock=True) if user_id else None
            if verified and active(user) and user.password_hash == encoded:
                if updated_hash:
                    user.password_hash = updated_hash
                security = db.scalar(select(UserSecuritySettings).where(UserSecuritySettings.user_id == user.id))
                if security and security.totp_enabled:
                    result = ("factor", user.id, self.challenge_binding(user))
                else:
                    result = ("ready", user, None)
            else:
                audit(db, None, "login_failed", "denied")
            if result and result[0] == "ready":
                result = ("ready", self.complete_login(db, user, agent))
        if not result:
            raise AuthError(401, "invalid_credentials")
        return result

    def complete_login(self, db, user, agent):
        user.last_login_at = now()
        audit(db, user.id, "login_success", "allowed")
        return self.session_manager.issue(db, user, agent)

    def challenge_binding(self, user):
        return self.crypto.digest("challenge-password", user.password_hash).hex()

    def alert(self, email, subject):
        self.mailer.send(email, subject, f"{subject} on your LifeVault account.")
