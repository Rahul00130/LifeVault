from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Owned


class SharedLink(Owned, Base):
    __tablename__ = "shared_links"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),

        ForeignKeyConstraint(
            ("owner_id", "document_id", "version_id"),
            (
                "lifevault.document_versions.owner_id",
                "lifevault.document_versions.document_id",
                "lifevault.document_versions.id",
            ),
            name="fk_shared_links_version_binding",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "version_id IS NOT NULL OR revoked_at IS NOT NULL",
            name="active_version_required",
        ),
        Index(
            "ix_shared_links_version",
            "owner_id", "document_id", "version_id",
        ),

        Index("ix_shared_links_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "document_id",), ("lifevault.documents.owner_id", "lifevault.documents.id",), ondelete="RESTRICT"),
        UniqueConstraint("token_digest"),
        CheckConstraint("octet_length(token_digest) = 32", name="token_digest_length"),
        CheckConstraint("permission IN ('view', 'download')", name="permission"),
        CheckConstraint("access_password_hash IS NULL OR access_password_hash LIKE '$argon2id$%'", name="password_hash"),
        CheckConstraint("expires_at > created_at", name="expiry"),
        CheckConstraint("access_count >= 0 AND (max_access_count IS NULL OR (max_access_count > 0 AND access_count <= max_access_count))", name="access_limit"),
        Index("ix_shared_links_document", "owner_id", "document_id"),
    )

    document_id: Mapped[UUID] = mapped_column(Uuid)
    version_id: Mapped[UUID | None] = mapped_column(Uuid)
    token_digest: Mapped[bytes] = mapped_column(LargeBinary)
    access_password_hash: Mapped[str | None] = mapped_column(String(160))
    permission: Mapped[str] = mapped_column(String(48), server_default="view")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    max_access_count: Mapped[int | None] = mapped_column(Integer)
    access_count: Mapped[int] = mapped_column(Integer, server_default="0")
    last_access_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DocumentAccessGrant(Owned, Base):
    __tablename__ = "document_access_grants"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        ForeignKeyConstraint(
            ("owner_id", "document_id", "version_id"),
            (
                "lifevault.document_versions.owner_id",
                "lifevault.document_versions.document_id",
                "lifevault.document_versions.id",
            ),
            name="fk_document_access_grants_version_binding",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "version_id IS NOT NULL OR revoked_at IS NOT NULL",
            name="active_version_required",
        ),
        Index(
            "ix_document_access_grants_version",
            "owner_id", "document_id", "version_id",
        ),
        Index("ix_document_access_grants_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "document_id",), ("lifevault.documents.owner_id", "lifevault.documents.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("recipient_id",), ("lifevault.users.id",), ondelete="RESTRICT"),
        CheckConstraint("permission IN ('view', 'download')", name="permission"),
        CheckConstraint("recipient_id <> owner_id", name="not_owner"),
        CheckConstraint("expires_at IS NULL OR expires_at > created_at", name="expiry"),
        Index("uq_document_access_grants_active", "document_id", "recipient_id", unique=True, postgresql_where=text("revoked_at IS NULL")),
        Index("ix_document_access_grants_recipient", "recipient_id", "created_at"),
    )

    document_id: Mapped[UUID] = mapped_column(Uuid)
    version_id: Mapped[UUID | None] = mapped_column(Uuid)
    recipient_id: Mapped[UUID] = mapped_column(Uuid)
    permission: Mapped[str] = mapped_column(String(48), server_default="view")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ShareAccessEvent(Owned, Base):
    __tablename__ = "share_access_events"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_share_access_events_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "shared_link_id",), ("lifevault.shared_links.owner_id", "lifevault.shared_links.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "grant_id",), ("lifevault.document_access_grants.owner_id", "lifevault.document_access_grants.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("actor_id",), ("lifevault.users.id",), ondelete="SET NULL"),
        CheckConstraint("num_nonnulls(shared_link_id,grant_id) = 1", name="one_source"),
        CheckConstraint("action IN ('view', 'download')", name="action"),
        CheckConstraint("outcome IN ('granted', 'denied')", name="outcome"),
        Index("ix_share_access_events_link", "owner_id", "shared_link_id"),
        Index("ix_share_access_events_grant", "owner_id", "grant_id"),
    )

    shared_link_id: Mapped[UUID | None] = mapped_column(Uuid)
    grant_id: Mapped[UUID | None] = mapped_column(Uuid)
    actor_id: Mapped[UUID | None] = mapped_column(Uuid)
    action: Mapped[str] = mapped_column(String(48))
    outcome: Mapped[str] = mapped_column(String(48))
