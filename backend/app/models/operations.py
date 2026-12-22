from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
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
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Owned, Record


class DocumentHealthCheck(Owned, Base):
    __tablename__ = "document_health_checks"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_document_health_checks_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "version_id",), ("lifevault.document_versions.owner_id", "lifevault.document_versions.id",), ondelete="CASCADE"),
        CheckConstraint("status IN ('passed', 'failed', 'skipped')", name="status"),
        CheckConstraint("check_kind ~ '^[a-z][a-z0-9_]{0,47}$'", name="check_kind_machine"),
        Index("ix_document_health_checks_version", "owner_id", "version_id", "checked_at"),
    )

    version_id: Mapped[UUID] = mapped_column(Uuid)
    check_kind: Mapped[str] = mapped_column(String(48))
    status: Mapped[str] = mapped_column(String(48))
    evidence_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SensitiveInformationDetection(Owned, Base):
    __tablename__ = "sensitive_information_detections"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_sensitive_information_detections_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "version_id",), ("lifevault.document_versions.owner_id", "lifevault.document_versions.id",), ondelete="CASCADE"),
        UniqueConstraint("version_id", "detection_version", "finding_type"),
        CheckConstraint("count > 0", name="count_positive"),
        CheckConstraint("finding_type ~ '^[a-z][a-z0-9_]{0,47}$'", name="finding_type_machine"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence"),
        CheckConstraint("review_status IN ('pending', 'verified', 'dismissed')", name="review_status"),
    )

    version_id: Mapped[UUID] = mapped_column(Uuid)
    finding_type: Mapped[str] = mapped_column(String(48))
    detection_version: Mapped[str] = mapped_column(String(48))
    count: Mapped[int] = mapped_column(Integer)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    findings_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    review_status: Mapped[str] = mapped_column(String(48), server_default="pending")


class DocumentRedactionJob(Owned, Base):
    __tablename__ = "document_redaction_jobs"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_document_redaction_jobs_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "source_version_id",), ("lifevault.document_versions.owner_id", "lifevault.document_versions.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "result_version_id",), ("lifevault.document_versions.owner_id", "lifevault.document_versions.id",), ondelete="RESTRICT"),
        UniqueConstraint("result_version_id"),
        CheckConstraint("status IN ('queued', 'running', 'completed', 'failed', 'cancelled')", name="status"),
        CheckConstraint("result_version_id IS NULL OR result_version_id <> source_version_id", name="independent_result"),
        CheckConstraint("status <> 'completed' OR (result_version_id IS NOT NULL AND completed_at IS NOT NULL)", name="completion"),
        CheckConstraint("failure_code ~ '^[a-z][a-z0-9_]{0,47}$'", name="failure_code_machine"),
        Index("ix_document_redaction_jobs_source", "owner_id", "source_version_id"),
    )

    source_version_id: Mapped[UUID] = mapped_column(Uuid)
    result_version_id: Mapped[UUID | None] = mapped_column(Uuid)
    instructions_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    status: Mapped[str] = mapped_column(String(48), server_default="queued")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_code: Mapped[str | None] = mapped_column(String(48))


class EmergencyAccessGrant(Owned, Base):
    __tablename__ = "emergency_access_grants"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_emergency_access_grants_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "document_id",), ("lifevault.documents.owner_id", "lifevault.documents.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("grantee_id",), ("lifevault.users.id",), ondelete="RESTRICT"),
        UniqueConstraint("owner_id", "id", "grantee_id"),

        ForeignKeyConstraint(
            ("owner_id", "document_id", "version_id"),
            (
                "lifevault.document_versions.owner_id",
                "lifevault.document_versions.document_id",
                "lifevault.document_versions.id",
            ),
            name="fk_emergency_access_grants_version_binding",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "version_id IS NOT NULL OR revoked_at IS NOT NULL",
            name="active_version_required",
        ),
        Index(
            "ix_emergency_access_grants_version",
            "version_id",
        ),

        CheckConstraint("grantee_id <> owner_id", name="not_owner"),
        CheckConstraint("permission IN ('view', 'download')", name="permission"),
        CheckConstraint("wait_seconds >= 0", name="waiting_period"),
        CheckConstraint("expires_at IS NULL OR expires_at > authorized_at", name="expiry"),
        Index("ix_emergency_access_grants_grantee", "grantee_id", "created_at"),
    )

    grantee_id: Mapped[UUID] = mapped_column(Uuid)
    version_id: Mapped[UUID | None] = mapped_column(Uuid)
    document_id: Mapped[UUID] = mapped_column(Uuid)
    permission: Mapped[str] = mapped_column(String(48), server_default="view")
    wait_seconds: Mapped[int] = mapped_column(Integer, server_default="0")
    authorized_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EmergencyAccessRequest(Owned, Base):
    __tablename__ = "emergency_access_requests"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_emergency_access_requests_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "grant_id", "requester_id",), ("lifevault.emergency_access_grants.owner_id", "lifevault.emergency_access_grants.id", "lifevault.emergency_access_grants.grantee_id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("reviewed_by_id",), ("lifevault.users.id",), ondelete="RESTRICT"),
        CheckConstraint("status IN ('pending', 'approved', 'denied', 'revoked', 'expired')", name="status"),
        CheckConstraint("eligible_at >= created_at AND expires_at > eligible_at", name="window"),
        CheckConstraint("(reviewed_at IS NULL) = (reviewed_by_id IS NULL)", name="reviewed_at_pair"),
        CheckConstraint("status <> 'approved' OR (reviewed_by_id IS NOT NULL AND reviewed_by_id <> requester_id AND reviewed_at >= eligible_at AND reviewed_at < expires_at AND revoked_at IS NULL)", name="explicit_approval"),
        Index("uq_emergency_access_requests_pending", "grant_id", unique=True, postgresql_where=text("status = 'pending'")),
    )

    grant_id: Mapped[UUID] = mapped_column(Uuid)
    requester_id: Mapped[UUID] = mapped_column(Uuid)
    status: Mapped[str] = mapped_column(String(48), server_default="pending")
    eligible_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by_id: Mapped[UUID | None] = mapped_column(Uuid)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BackupMetadata(Owned, Base):
    __tablename__ = "backup_metadata"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_backup_metadata_owner_page", "owner_id", "created_at", "id"),
        UniqueConstraint("storage_object_id"),
        CheckConstraint("format_version > 0", name="format_version_positive"),
        CheckConstraint("bytes_total > 0", name="bytes_total_positive"),
        CheckConstraint("algorithm IN ('AES-256-GCM')", name="algorithm"),
        Index("ix_backup_metadata_expiry", "expires_at", postgresql_where=text("deleted_at IS NULL")),
    )

    storage_object_id: Mapped[UUID] = mapped_column(Uuid)
    format_version: Mapped[int] = mapped_column(Integer)
    bytes_total: Mapped[int] = mapped_column(BigInteger)
    algorithm: Mapped[str] = mapped_column(String(48), server_default="AES-256-GCM")
    key_provider_ref: Mapped[str] = mapped_column(String(160))
    key_version: Mapped[str] = mapped_column(String(48))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SecurityEvent(Record, Base):
    __tablename__ = "security_events"
    __table_args__ = (
        ForeignKeyConstraint(("subject_id",), ("lifevault.users.id",), ondelete="SET NULL"),
        CheckConstraint("event_code ~ '^[a-z][a-z0-9_]{0,47}$'", name="event_code_machine"),
        CheckConstraint("outcome IN ('allowed', 'denied', 'failed', 'observed')", name="outcome"),
        CheckConstraint("severity IN ('info', 'warning', 'critical')", name="severity"),
        Index("ix_security_events_subject", "subject_id", "created_at"),
        Index("ix_security_events_retention", "created_at", "id"),
    )

    subject_id: Mapped[UUID | None] = mapped_column(Uuid)
    event_code: Mapped[str] = mapped_column(String(48))
    outcome: Mapped[str] = mapped_column(String(48))
    severity: Mapped[str] = mapped_column(String(48))
    request_id: Mapped[UUID | None] = mapped_column(Uuid)


class AuditLog(Record, Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        ForeignKeyConstraint(("actor_id",), ("lifevault.users.id",), ondelete="SET NULL"),
        ForeignKeyConstraint(("subject_id",), ("lifevault.users.id",), ondelete="SET NULL"),
        CheckConstraint("resource_kind ~ '^[a-z][a-z0-9_]{0,47}$'", name="resource_kind_machine"),
        CheckConstraint("event_code ~ '^[a-z][a-z0-9_]{0,47}$'", name="event_code_machine"),
        CheckConstraint("outcome IN ('allowed', 'denied', 'failed')", name="outcome"),
        Index("ix_audit_logs_subject", "subject_id", "created_at"),
        Index("ix_audit_logs_retention", "created_at", "id"),
    )

    actor_id: Mapped[UUID | None] = mapped_column(Uuid)
    subject_id: Mapped[UUID | None] = mapped_column(Uuid)
    resource_id: Mapped[UUID | None] = mapped_column(Uuid)
    resource_kind: Mapped[str] = mapped_column(String(48))
    event_code: Mapped[str] = mapped_column(String(48))
    outcome: Mapped[str] = mapped_column(String(48))
    request_id: Mapped[UUID | None] = mapped_column(Uuid)
