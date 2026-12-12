import secrets
from datetime import timedelta

from sqlalchemy import case, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert

from app.models.authentication import AuthRateBucket
from app.models.identity import User, UserSession
from app.models.operations import SecurityEvent
from app.services.auth.security import now


class AuthError(Exception):
    def __init__(self, status: int, code: str, retry_after: int | None = None):
        self.status = status
        self.code = code
        self.retry_after = retry_after


def audit(db, user_id, code, outcome="observed"):
    db.add(SecurityEvent(subject_id=user_id, event_code=code, outcome=outcome, severity="info"))


def account(db, user_id, *, lock=False):
    query = select(User).where(User.id == user_id)
    return db.scalar(query.with_for_update().execution_options(populate_existing=True) if lock else query)


def revoke(db, user_id, reason, *filters):
    db.execute(update(UserSession).where(
        UserSession.user_id == user_id, UserSession.revoked_at.is_(None), *filters,
    ).values(revoked_at=func.greatest(func.now(), UserSession.created_at), revocation_reason=reason))


class Limiter:
    def __init__(self, sessions, crypto, settings):
        self.sessions, self.crypto, self.settings = sessions, crypto, settings

    def consume(self, action, ip, subject, *, cooldown=False):
        self.bump(action, "network", ip, self.settings.network_limit, self.settings.window_seconds)
        if subject is not None:
            limit = 1 if cooldown else self.settings.account_limit
            period = self.settings.resend_seconds if cooldown else self.settings.window_seconds
            self.bump(action, "account", subject, limit, period)

    def bump(self, action, scope, value, limit, period):
        timestamp = now()
        bucket = self.crypto.digest(f"rate/{action}/{scope}", value)
        expires = timestamp + timedelta(seconds=period)
        with self.sessions.begin() as db:
            if secrets.randbelow(64) == 0:
                expired = select(AuthRateBucket.bucket).where(
                    AuthRateBucket.expires_at <= timestamp,
                ).limit(256).with_for_update(skip_locked=True)
                db.execute(delete(AuthRateBucket).where(AuthRateBucket.bucket.in_(expired)))
            statement = insert(AuthRateBucket).values(bucket=bucket, expires_at=expires, attempts=1)
            accepted = db.scalar(statement.on_conflict_do_update(
                index_elements=[AuthRateBucket.bucket],
                set_={
                    "expires_at": case((AuthRateBucket.expires_at <= timestamp, expires), else_=AuthRateBucket.expires_at),
                    "attempts": case((AuthRateBucket.expires_at <= timestamp, 1), else_=AuthRateBucket.attempts + 1),
                },
                where=or_(AuthRateBucket.expires_at <= timestamp, AuthRateBucket.attempts < limit),
            ).returning(AuthRateBucket.attempts))
        if accepted is None:
            raise AuthError(429, "rate_limited", period)

