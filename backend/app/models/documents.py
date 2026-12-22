from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CodeReference, Owned


class Category(CodeReference, Base):
    __tablename__ = "categories"


class Folder(Owned, Base):
    __tablename__ = "folders"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_folders_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "parent_id",), ("lifevault.folders.owner_id", "lifevault.folders.id",), ondelete="RESTRICT"),
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="not_self"),
        Index("ix_folders_parent", "owner_id", "parent_id", postgresql_where=text("deleted_at IS NULL")),
    )

    parent_id: Mapped[UUID | None] = mapped_column(Uuid)
    name_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Document(Owned, Base):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_documents_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "folder_id",), ("lifevault.folders.owner_id", "lifevault.folders.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("category_id",), ("lifevault.categories.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "family_profile_id",), ("lifevault.family_profiles.owner_id", "lifevault.family_profiles.id",), ondelete="RESTRICT"),
        CheckConstraint("status IN ('pending', 'available', 'quarantined', 'archived')", name="status"),
        Index("ix_documents_folder", "owner_id", "folder_id", postgresql_where=text("deleted_at IS NULL")),
        Index("ix_documents_expiry", "owner_id", "expires_on", postgresql_where=text("deleted_at IS NULL AND expires_on IS NOT NULL")),
        Index("ix_documents_trash", "owner_id", "deleted_at", postgresql_where=text("deleted_at IS NOT NULL")),
    )

    folder_id: Mapped[UUID | None] = mapped_column(Uuid)
    category_id: Mapped[UUID | None] = mapped_column(Uuid)
    family_profile_id: Mapped[UUID | None] = mapped_column(Uuid)
    title_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    status: Mapped[str] = mapped_column(String(48), server_default="pending")
    details_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    document_date: Mapped[date | None] = mapped_column(Date)
    expires_on: Mapped[date | None] = mapped_column(Date)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
    )

    versions: Mapped[list[DocumentVersion]] = relationship(back_populates="document", lazy="raise", viewonly=True)


class DocumentVersion(Owned, Base):
    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_document_versions_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "document_id",), ("lifevault.documents.owner_id", "lifevault.documents.id",), ondelete="CASCADE"),
        ForeignKeyConstraint(("owner_id", "derivative_of_id",), ("lifevault.document_versions.owner_id", "lifevault.document_versions.id",), ondelete="RESTRICT"),
        UniqueConstraint("document_id", "version_number"),
        UniqueConstraint(
            "owner_id", "document_id", "id",
            name="uq_document_versions_share_binding",
        ),
        UniqueConstraint("storage_object_id"),
        CheckConstraint("scan_status IN ('unverified','clean','synthetic')", name="scan_status"),
        CheckConstraint("version_number > 0", name="version_number_positive"),
        CheckConstraint(
            "(encryption_status = 'legacy' AND ciphertext_size IS NULL) OR "
            "(encryption_status IN ('pending','available') AND ciphertext_size IS NOT NULL AND ciphertext_size = size_bytes + 41)",
            name="encryption_publication",
        ),
        CheckConstraint("size_bytes > 0", name="size_bytes_positive"),
        CheckConstraint("octet_length(content_lookup_digest) = 32", name="content_lookup_digest_length"),
        CheckConstraint("octet_length(encryption_nonce) = 12", name="nonce_length"),
        CheckConstraint("derivative_of_id IS NULL OR derivative_of_id <> id", name="not_self"),
        Index("ix_document_versions_lookup", "owner_id", "content_lookup_digest", postgresql_where=text("content_lookup_digest IS NOT NULL")),
    )

    document_id: Mapped[UUID] = mapped_column(Uuid)
    version_number: Mapped[int] = mapped_column(Integer)
    storage_object_id: Mapped[UUID] = mapped_column(Uuid)
    original_filename_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    scan_status: Mapped[str] = mapped_column(String(16), server_default="unverified")
    note_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    mime_type: Mapped[str] = mapped_column(String(160))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    encryption_status: Mapped[str] = mapped_column(String(16), server_default="legacy")
    ciphertext_size: Mapped[int | None] = mapped_column(BigInteger)
    content_lookup_digest: Mapped[bytes | None] = mapped_column(LargeBinary)
    encryption_nonce: Mapped[bytes] = mapped_column(LargeBinary)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    derivative_of_id: Mapped[UUID | None] = mapped_column(Uuid)

    document: Mapped[Document] = relationship(back_populates="versions", lazy="raise", viewonly=True, foreign_keys="[DocumentVersion.owner_id, DocumentVersion.document_id]")


class DocumentVersionKey(Owned, Base):
    __tablename__ = "document_version_keys"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_document_version_keys_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "version_id",), ("lifevault.document_versions.owner_id", "lifevault.document_versions.id",), ondelete="CASCADE"),
        UniqueConstraint("version_id", "key_provider_ref", "key_version"),
        Index("uq_document_version_keys_active", "version_id", unique=True, postgresql_where=text("retired_at IS NULL")),
        CheckConstraint("algorithm IN ('AES-256-GCM')", name="algorithm"),
        CheckConstraint("format_version > 0", name="format_version_positive"),
        CheckConstraint("octet_length(wrapped_data_key) > 32", name="wrapped_length"),
        CheckConstraint("retired_at >= created_at", name="retired_at_order"),
    )

    version_id: Mapped[UUID] = mapped_column(Uuid)
    wrapped_data_key: Mapped[bytes] = mapped_column(LargeBinary)
    algorithm: Mapped[str] = mapped_column(String(48), server_default="AES-256-GCM")
    key_provider_ref: Mapped[str] = mapped_column(String(160))
    key_version: Mapped[str] = mapped_column(String(48))
    format_version: Mapped[int] = mapped_column(Integer, server_default="1")
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Tag(Owned, Base):
    __tablename__ = "tags"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_tags_owner_page", "owner_id", "created_at", "id"),
        UniqueConstraint("owner_id", "label_lookup_digest"),
        CheckConstraint("octet_length(label_lookup_digest) = 32", name="label_lookup_digest_length"),
    )

    name_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    label_lookup_digest: Mapped[bytes] = mapped_column(LargeBinary)


class DocumentTag(Owned, Base):
    __tablename__ = "document_tags"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_document_tags_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "document_id",), ("lifevault.documents.owner_id", "lifevault.documents.id",), ondelete="CASCADE"),
        ForeignKeyConstraint(("owner_id", "tag_id",), ("lifevault.tags.owner_id", "lifevault.tags.id",), ondelete="CASCADE"),
        UniqueConstraint("document_id", "tag_id"),
        Index("ix_document_tags_tag", "owner_id", "tag_id"),
    )

    document_id: Mapped[UUID] = mapped_column(Uuid)
    tag_id: Mapped[UUID] = mapped_column(Uuid)


class DocumentFavorite(Owned, Base):
    __tablename__ = "document_favorites"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_document_favorites_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "document_id",), ("lifevault.documents.owner_id", "lifevault.documents.id",), ondelete="CASCADE"),
        UniqueConstraint("owner_id", "document_id"),
    )

    document_id: Mapped[UUID] = mapped_column(Uuid)


class OCRJob(Owned, Base):
    __tablename__ = "ocr_jobs"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_ocr_jobs_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "version_id",), ("lifevault.document_versions.owner_id", "lifevault.document_versions.id",), ondelete="CASCADE"),
        UniqueConstraint("version_id", "engine_code", "processing_version"),
        CheckConstraint("status IN ('queued', 'running', 'retry', 'failed', 'completed', 'cancelled')", name="status"),
        CheckConstraint("max_attempts > 0 AND attempts BETWEEN 0 AND max_attempts", name="attempts"),
        CheckConstraint("started_at >= queued_at", name="started_at_order"),
        CheckConstraint("completed_at >= started_at", name="completed_at_order"),
        Index("ix_ocr_jobs_queue", "status", "retry_at", "queued_at"),
    )

    version_id: Mapped[UUID] = mapped_column(Uuid)
    status: Mapped[str] = mapped_column(String(48), server_default="queued")
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, server_default="3")
    queued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(48))
    engine_code: Mapped[str] = mapped_column(String(48))
    processing_version: Mapped[str] = mapped_column(String(48))
    request_session_id: Mapped[UUID | None] = mapped_column(Uuid)
    language: Mapped[str] = mapped_column(String(12), server_default="eng")
    stage: Mapped[str | None] = mapped_column(String(24))
    pages_done: Mapped[int] = mapped_column(Integer, server_default="0")
    pages_total: Mapped[int | None] = mapped_column(Integer)


class OCRResult(Owned, Base):
    __tablename__ = "ocr_results"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_ocr_results_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "job_id",), ("lifevault.ocr_jobs.owner_id", "lifevault.ocr_jobs.id",), ondelete="CASCADE"),
        UniqueConstraint("job_id"),
        CheckConstraint("extraction_schema_version > 0", name="extraction_schema_version_positive"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence"),
        CheckConstraint("review_status IN ('pending', 'verified', 'rejected')", name="review_status"),
        CheckConstraint("extracted_text_ciphertext IS NOT NULL OR structured_data_ciphertext IS NOT NULL", name="content"),
    )

    job_id: Mapped[UUID] = mapped_column(Uuid)
    extracted_text_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    structured_data_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    extraction_schema_version: Mapped[int] = mapped_column(Integer)
    review_status: Mapped[str] = mapped_column(String(48), server_default="pending")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OCRCorrection(Owned, Base):
    __tablename__ = "ocr_corrections"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_ocr_corrections_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "result_id",), ("lifevault.ocr_results.owner_id", "lifevault.ocr_results.id",), ondelete="CASCADE"),
        ForeignKeyConstraint(("editor_id",), ("lifevault.users.id",), ondelete="RESTRICT"),
        Index("ix_ocr_corrections_result", "owner_id", "result_id"),
    )

    result_id: Mapped[UUID] = mapped_column(Uuid)
    editor_id: Mapped[UUID] = mapped_column(Uuid)
    revised_data_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
