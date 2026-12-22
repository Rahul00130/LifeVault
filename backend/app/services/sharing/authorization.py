
"""Recipient-specific document sharing authorization."""

from sqlalchemy import select

from app.models.documents import Document, DocumentVersion
from app.models.identity import User
from app.models.sharing import DocumentAccessGrant
from app.services.encryption.documents import (
    authenticate,
    utcnow,
)
from app.services.encryption.engine import AccessDenied


def require_grant(
    db,
    actor,
    grant_id,
    document_id,
    action,
    *,
    version_id,
    allow_synthetic=False,
    lock=False,
):
    """Validate a direct recipient grant without owner impersonation."""

    if action not in {"view", "download"}:
        raise AccessDenied("Shared document unavailable")

    authenticate(db, actor)

    # Resolve only grants belonging to the authenticated recipient.
    candidate = db.execute(
        select(
            DocumentAccessGrant.owner_id,
            DocumentAccessGrant.document_id,
        ).where(
            DocumentAccessGrant.id == grant_id,
            DocumentAccessGrant.recipient_id == actor.user_id,
            DocumentAccessGrant.document_id == document_id,
        )
    ).one_or_none()

    if candidate is None:
        raise AccessDenied("Shared document unavailable")

    owner_id = candidate.owner_id

    # Match the existing document-first locking order.
    document_query = select(Document).where(
        Document.id == document_id,
        Document.owner_id == owner_id,
        Document.status == "available",
        Document.deleted_at.is_(None),
    )

    if lock:
        document_query = document_query.with_for_update()

    document = db.scalar(document_query)

    if document is None:
        raise AccessDenied("Shared document unavailable")

    grant_query = select(DocumentAccessGrant).where(
        DocumentAccessGrant.id == grant_id,
        DocumentAccessGrant.owner_id == owner_id,
        DocumentAccessGrant.document_id == document_id,
        DocumentAccessGrant.recipient_id == actor.user_id,
        DocumentAccessGrant.revoked_at.is_(None),
    )

    if lock:
        grant_query = grant_query.with_for_update()

    grant = db.scalar(grant_query)

    if grant is None or grant.version_id is None:
        raise AccessDenied("Shared document unavailable")

    if grant.expires_at is not None:
        if grant.expires_at <= utcnow():
            raise AccessDenied("Shared document unavailable")

    if grant.permission not in {"view", "download"}:
        raise AccessDenied("Shared document unavailable")

    if action == "download" and grant.permission != "download":
        raise AccessDenied("Shared document unavailable")

    owner = db.scalar(
        select(User.id).where(
            User.id == owner_id,
            User.status == "active",
            User.email_verified_at.is_not(None),
        )
    )

    if owner is None:
        raise AccessDenied("Shared document unavailable")

    if version_id is None or grant.version_id != version_id:
        raise AccessDenied("Shared document unavailable")

    version_query = select(DocumentVersion).where(
        DocumentVersion.id == version_id,
        DocumentVersion.owner_id == owner_id,
        DocumentVersion.document_id == document_id,
        DocumentVersion.encryption_status == "available",
    )

    if lock:
        version_query = version_query.with_for_update()

    version = db.scalar(version_query)

    if version is None:
        raise AccessDenied("Shared document unavailable")

    if version.scan_status != "clean":
        if not (
            allow_synthetic
            and version.scan_status == "synthetic"
        ):
            raise AccessDenied("Shared document unavailable")

    return grant, document, version
