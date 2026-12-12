from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import select

from app.models.identity import UserSession
from app.services.auth.security import now, random_token
from app.services.auth.store import AuthError, account, audit, revoke


def active(user) -> bool:
    return bool(user and user.status == "active" and user.email_verified_at and not user.deleted_at)


class Sessions:
    def __init__(self, sessions, crypto, config):
        self.sessions, self.crypto, self.config = sessions, crypto, config

    def issue(self, db, user, agent="", *, old=None):
        timestamp = now()
        refresh = random_token()
        device = old.device_label_ciphertext if old else self.crypto.seal(user.id, "device", safe_device(agent))
        session = UserSession(
            id=uuid4(), user_id=user.id, token_digest=self.crypto.digest("refresh", refresh),
            token_family_id=old.token_family_id if old else uuid4(),
            created_at=old.created_at if old else timestamp, last_activity_at=timestamp,
            expires_at=old.expires_at if old else timestamp + timedelta(seconds=self.config.refresh_seconds),
            device_label_ciphertext=device,
        )
        db.add(session)
        return (
            self.crypto.encode("access", user.id, session.id, self.config.access_seconds),
            refresh,
            max(0, int((session.expires_at - timestamp).total_seconds())),
        )

    def authenticate(self, db, access, *, lock=False, recent=False):
        claims = self.crypto.decode("access", access)
        if not claims:
            raise AuthError(401, "session_required")
        user = account(db, claims["sub"], lock=lock)
        current = db.scalar(select(UserSession).where(
            UserSession.id == claims["sid"], UserSession.user_id == claims["sub"],
            UserSession.revoked_at.is_(None), UserSession.expires_at > now(),
        ))
        if not active(user) or not current:
            raise AuthError(401, "session_required")
        if recent and current.created_at < now() - timedelta(minutes=10):
            raise AuthError(403, "recent_login_required")
        return user, current

    def rotate(self, refresh):
        result = None
        with self.sessions.begin() as db:
            old = self.find_refresh(db, refresh)
            if old:
                user = account(db, old.user_id, lock=True)
                db.refresh(old)
                if old.revocation_reason == "rotated" and old.expires_at > now():
                    revoke(db, old.user_id, "reuse", UserSession.token_family_id == old.token_family_id)
                    audit(db, old.user_id, "refresh_reuse", "denied")
                elif not old.revoked_at and old.expires_at > now() and active(user):
                    old.revoked_at, old.revocation_reason = now(), "rotated"
                    result = self.issue(db, user, old=old)
        if not result:
            raise AuthError(401, "session_required")
        return result

    def find_refresh(self, db, refresh):
        if refresh and len(refresh) == 43:
            return db.scalar(select(UserSession).where(
                UserSession.token_digest == self.crypto.digest("refresh", refresh),
            ))
        return None

    def logout(self, refresh, access):
        with self.sessions.begin() as db:
            row = self.find_refresh(db, refresh)
            if row:
                account(db, row.user_id, lock=True)
                revoke(db, row.user_id, "logout", UserSession.token_family_id == row.token_family_id)
                audit(db, row.user_id, "logout")
            elif access:
                claims = self.crypto.decode("access", access)
                if claims:
                    account(db, claims["sub"], lock=True)
                    revoke(db, claims["sub"], "logout", UserSession.id == claims["sid"])
                    audit(db, claims["sub"], "logout")

    def list(self, db, user, current):
        records = db.scalars(select(UserSession).where(
            UserSession.user_id == user.id, UserSession.revoked_at.is_(None), UserSession.expires_at > now(),
        ).order_by(UserSession.last_activity_at.desc()).limit(100))
        return [{
            "id": row.id, "current": row.id == current.id, "created_at": row.created_at,
            "last_activity_at": row.last_activity_at, "expires_at": row.expires_at,
            "device": self.crypto.open(user.id, "device", row.device_label_ciphertext)
            if row.device_label_ciphertext else "Browser",
        } for row in records]


def safe_device(agent: str) -> str:
    browser = next((name for needle, name in (
        ("Edg/", "Edge"), ("Firefox/", "Firefox"), ("Chrome/", "Chrome"), ("Safari/", "Safari"),
    ) if needle in agent), "Browser")
    system = next((name for needle, name in (
        ("Android", "Android"), ("iPhone", "iOS"), ("Windows", "Windows"), ("Macintosh", "macOS"),
    ) if needle in agent), "")
    return f"{browser} on {system}" if system else browser
