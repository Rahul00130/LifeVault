"""Only the browser harness's maintenance process can create these synthetic accounts."""
import os
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.browser_reference import browser_url, verify_identity
from app.core.database import postgres_engine
from app.models.authentication import AuthState
from app.models.identity import Role, User, UserProfile, UserRole, UserSecuritySettings
from app.services.auth.security import PASSWORDS, now


def main():
    url = browser_url(migrate=True)
    if browser_url().database != url.database or browser_url().port != url.port:
        raise RuntimeError("Mismatched test databases")
    password = os.environ["LIFEVAULT_ADMIN_FIXTURE_PASSWORD"]
    if len(password) < 32:
        raise RuntimeError("Use an ephemeral test secret")
    engine = postgres_engine(url)
    with Session(engine) as db, db.begin():
        verify_identity(db.connection(), url)
        if db.scalar(select(User.id).limit(1)):
            raise RuntimeError("Expected empty browser accounts")
        for code in ("administrator", "member"):
            uid = uuid4()
            db.add(User(id=uid, email_normalized=f"{code}@example.invalid",
                        password_hash=PASSWORDS.hash(password), status="active", email_verified_at=now()))
            db.flush()
            db.add_all([
                UserProfile(owner_id=uid, display_name="Synthetic " + code, preferred_currency="USD"),
                UserSecuritySettings(user_id=uid),
                AuthState(user_id=uid, accepted_at=now(), notice_version="dev-2026-12-12"),
                UserRole(user_id=uid, role_id=db.scalar(select(Role.id).where(Role.code == code))),
            ])


if __name__ == "__main__":
    main()
