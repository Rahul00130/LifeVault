import re

from argon2.exceptions import VerificationError, InvalidHashError
from sqlalchemy import select

from app.models.documents import Document, DocumentVersion
from app.models.identity import User
from app.models.sharing import SharedLink, ShareAccessEvent
from app.services.encryption.documents import utcnow
from app.services.encryption.engine import AccessDenied
from app.services.sharing.links import PASSWORDS, token_digest

TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")

def deny():
    raise AccessDenied("Shared document unavailable")

def require_link(
    db,
    token,
    password,
    action,
    *,
    allow_synthetic=False,
    lock=False,
):
    if action not in {"view", "download"}:
        deny()

    if not isinstance(token, str):
        deny()

    if TOKEN_PATTERN.fullmatch(token) is None:
        deny()

    if password is not None and (
        not isinstance(password, str)
        or len(password) > 128
    ):
        deny()

    digest = token_digest(token)

    candidate = db.execute(
        select(
            SharedLink.id,
            SharedLink.owner_id,
            SharedLink.document_id,
        ).where(
            SharedLink.token_digest == digest
        )
    ).one_or_none()

    if candidate is None:
        deny()

    document_query = select(Document).where(
        Document.id == candidate.document_id,
        Document.owner_id == candidate.owner_id,
        Document.status == "available",
        Document.deleted_at.is_(None),
    )

    if lock:
        document_query = document_query.with_for_update()

    document = db.scalar(document_query)

    if document is None:
        deny()

    link_query = select(SharedLink).where(
        SharedLink.id == candidate.id,
        SharedLink.owner_id == candidate.owner_id,
        SharedLink.document_id == document.id,
        SharedLink.token_digest == digest,
        SharedLink.revoked_at.is_(None),
    )

    if lock:
        link_query = link_query.with_for_update()

    link = db.scalar(link_query)

    if link is None or link.version_id is None:
        deny()

    if link.expires_at <= utcnow():
        deny()

    if link.permission not in {"view", "download"}:
        deny()

    if action == "download" and link.permission != "download":
        deny()

    if (
        link.max_access_count is not None
        and link.access_count >= link.max_access_count
    ):
        deny()

    if link.access_password_hash is not None:
        if password is None:
            deny()

        try:
            if not PASSWORDS.verify(
                link.access_password_hash,
                password,
            ):
                deny()
        except (VerificationError, InvalidHashError):
            deny()

    owner = db.scalar(
        select(User.id).where(
            User.id == link.owner_id,
            User.status == "active",
            User.email_verified_at.is_not(None),
        )
    )

    if owner is None:
        deny()

    version_query = select(DocumentVersion).where(
        DocumentVersion.id == link.version_id,
        DocumentVersion.owner_id == link.owner_id,
        DocumentVersion.document_id == document.id,
        DocumentVersion.encryption_status == "available",
    )

    if lock:
        version_query = version_query.with_for_update()

    version = db.scalar(version_query)

    if version is None:
        deny()

    if version.scan_status != "clean":
        if not (
            allow_synthetic
            and version.scan_status == "synthetic"
        ):
            deny()

    return link, document, version

def reserve_access(
    db,
    token,
    password,
    action,
    *,
    expected_link_id,
    expected_version_id,
    allow_synthetic=False,
):
    link, document, version = require_link(
        db,
        token,
        password,
        action,
        allow_synthetic=allow_synthetic,
        lock=True,
    )

    if link.id != expected_link_id:
        deny()

    if version.id != expected_version_id:
        deny()

    if link.expires_at <= utcnow():
        deny()

    link.access_count += 1
    link.last_access_at = utcnow()

    db.add(
        ShareAccessEvent(
            owner_id=link.owner_id,
            shared_link_id=link.id,
            grant_id=None,
            actor_id=None,
            action=action,
            outcome="granted",
        )
    )

    db.flush()

    return version.size_bytes
