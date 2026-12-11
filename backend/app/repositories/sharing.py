"""Transaction-local reservation primitive for future authorized download services."""

from uuid import UUID

from sqlalchemy import exists, func, or_, select, update
from sqlalchemy.orm import Session

from app.models.documents import Document
from app.models.sharing import SharedLink


def reserve_link_download(session: Session, *, owner_id: UUID, link_id: UUID) -> UUID | None:
    """Reserve one use after token/password verification by the caller."""
    document_available = exists(select(Document.id).where(
        Document.owner_id == owner_id,
        Document.id == SharedLink.document_id,
        Document.deleted_at.is_(None),
        Document.status == "available",
    ))
    return session.scalar(
        update(SharedLink)
        .where(
            SharedLink.id == link_id,
            SharedLink.owner_id == owner_id,
            SharedLink.permission == "download",
            SharedLink.revoked_at.is_(None),
            SharedLink.expires_at > func.statement_timestamp(),
            or_(SharedLink.max_access_count.is_(None), SharedLink.access_count < SharedLink.max_access_count),
            document_available,
        )
        .values(access_count=SharedLink.access_count + 1, last_access_at=func.statement_timestamp())
        .returning(SharedLink.id)
    )
