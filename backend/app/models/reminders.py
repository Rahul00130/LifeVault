from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    Column,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    Table,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CodeReference, Owned


class Reminder(Owned, Base):
    __tablename__ = "reminders"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_reminders_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "document_id",), ("lifevault.documents.owner_id", "lifevault.documents.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "warranty_id",), ("lifevault.warranties.owner_id", "lifevault.warranties.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "policy_id",), ("lifevault.insurance_policies.owner_id", "lifevault.insurance_policies.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "bill_id",), ("lifevault.bills.owner_id", "lifevault.bills.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "subscription_id",), ("lifevault.subscriptions.owner_id", "lifevault.subscriptions.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "maintenance_id",), ("lifevault.maintenance_schedules.owner_id", "lifevault.maintenance_schedules.id",), ondelete="RESTRICT"),
        CheckConstraint("status IN ('active', 'paused', 'completed', 'cancelled')", name="status"),
        CheckConstraint("num_nonnulls(document_id,warranty_id,policy_id,bill_id,subscription_id,maintenance_id) <= 1", name="target"),
    )

    label_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    status: Mapped[str] = mapped_column(String(48), server_default="active")
    document_id: Mapped[UUID | None] = mapped_column(Uuid)
    warranty_id: Mapped[UUID | None] = mapped_column(Uuid)
    policy_id: Mapped[UUID | None] = mapped_column(Uuid)
    bill_id: Mapped[UUID | None] = mapped_column(Uuid)
    subscription_id: Mapped[UUID | None] = mapped_column(Uuid)
    maintenance_id: Mapped[UUID | None] = mapped_column(Uuid)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReminderRule(Owned, Base):
    __tablename__ = "reminder_rules"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_reminder_rules_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "reminder_id",), ("lifevault.reminders.owner_id", "lifevault.reminders.id",), ondelete="CASCADE"),
        CheckConstraint("lead_minutes >= 0", name="lead_minutes"),
        Index("ix_reminder_rules_reminder", "owner_id", "reminder_id"),
    )

    reminder_id: Mapped[UUID] = mapped_column(Uuid)
    timezone: Mapped[str] = mapped_column(String(64))
    recurrence_rule: Mapped[str | None] = mapped_column(String(160))
    anchor_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    lead_minutes: Mapped[int] = mapped_column(Integer, server_default="0")
    enabled: Mapped[bool] = mapped_column(Boolean, server_default="true")


class ReminderOccurrence(Owned, Base):
    __tablename__ = "reminder_occurrences"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_reminder_occurrences_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "rule_id",), ("lifevault.reminder_rules.owner_id", "lifevault.reminder_rules.id",), ondelete="CASCADE"),
        UniqueConstraint("rule_id", "scheduled_at"),
        CheckConstraint("status IN ('pending', 'snoozed', 'completed', 'dismissed', 'cancelled')", name="status"),
        CheckConstraint("status <> 'snoozed' OR snoozed_until IS NOT NULL", name="snooze_state"),
        CheckConstraint("status <> 'completed' OR completed_at IS NOT NULL", name="completion_state"),
        CheckConstraint("status <> 'dismissed' OR dismissed_at IS NOT NULL", name="dismissal_state"),
        Index("ix_reminder_occurrences_due", "available_at", postgresql_where=text("status IN ('pending','snoozed')")),
    )

    rule_id: Mapped[UUID] = mapped_column(Uuid)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(48), server_default="pending")
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dismissed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NotificationChannel(CodeReference, Base):
    __tablename__ = "notification_channels"


class Notification(Owned, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_notifications_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "occurrence_id",), ("lifevault.reminder_occurrences.owner_id", "lifevault.reminder_occurrences.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("channel_id",), ("lifevault.notification_channels.id",), ondelete="RESTRICT"),
        UniqueConstraint("owner_id", "dedupe_key"),
        Index("uq_notifications_occurrence_channel", "occurrence_id", "channel_id", unique=True, postgresql_where=text("occurrence_id IS NOT NULL")),
        CheckConstraint("read_at >= created_at", name="read_at_order"),
        Index("ix_notifications_unread", "owner_id", "created_at", "id", postgresql_where=text("read_at IS NULL")),
    )

    occurrence_id: Mapped[UUID | None] = mapped_column(Uuid)
    channel_id: Mapped[UUID] = mapped_column(Uuid)
    notification_type: Mapped[str] = mapped_column(String(48))
    payload_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dedupe_key: Mapped[UUID] = mapped_column(Uuid)


class NotificationPreference(Owned, Base):
    __tablename__ = "notification_preferences"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_notification_preferences_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("channel_id",), ("lifevault.notification_channels.id",), ondelete="RESTRICT"),
        UniqueConstraint("owner_id", "channel_id", "notification_type"),
    )

    channel_id: Mapped[UUID] = mapped_column(Uuid)
    notification_type: Mapped[str] = mapped_column(String(48))
    enabled: Mapped[bool] = mapped_column(Boolean, server_default="true")
    settings_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)


class NotificationDeliveryAttempt(Owned, Base):
    __tablename__ = "notification_delivery_attempts"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_notification_delivery_attempts_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "notification_id",), ("lifevault.notifications.owner_id", "lifevault.notifications.id",), ondelete="CASCADE"),
        UniqueConstraint("notification_id", "attempt_number"),
        UniqueConstraint("provider_idempotency_key"),
        CheckConstraint("attempt_number > 0", name="attempt_number_positive"),
        CheckConstraint("status IN ('pending', 'sending', 'delivered', 'failed', 'retry')", name="status"),
        CheckConstraint("failure_code ~ '^[a-z][a-z0-9_]{0,47}$'", name="failure_code_machine"),
        Index("ix_notification_delivery_attempts_retry", "available_at", postgresql_where=text("status IN ('pending','retry')")),
    )

    notification_id: Mapped[UUID] = mapped_column(Uuid)
    attempt_number: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(48), server_default="pending")
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    attempted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_code: Mapped[str | None] = mapped_column(String(48))
    provider_idempotency_key: Mapped[UUID] = mapped_column(Uuid)


class BackgroundJob(Owned, Base):
    __tablename__ = "background_jobs"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_background_jobs_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "occurrence_id",), ("lifevault.reminder_occurrences.owner_id", "lifevault.reminder_occurrences.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "ocr_job_id",), ("lifevault.ocr_jobs.owner_id", "lifevault.ocr_jobs.id",), ondelete="CASCADE"),
        UniqueConstraint("owner_id", "idempotency_key"),
        CheckConstraint("num_nonnulls(occurrence_id,ocr_job_id) <= 1", name="one_target"),
        CheckConstraint("max_attempts > 0 AND attempt_count BETWEEN 0 AND max_attempts", name="attempts"),
        CheckConstraint("(lease_until IS NULL) = (claim_token IS NULL)", name="lease_until_pair"),
        CheckConstraint("last_failure_code ~ '^[a-z][a-z0-9_]{0,47}$'", name="last_failure_code_machine"),
        CheckConstraint("status IN ('queued', 'running', 'retry', 'completed', 'failed', 'cancelled')", name="status"),
        Index("ix_background_jobs_due", "status", "due_at"),
        Index("ix_background_jobs_lease", "lease_until", postgresql_where=text("status = 'running'")),
    )

    occurrence_id: Mapped[UUID | None] = mapped_column(Uuid)
    ocr_job_id: Mapped[UUID | None] = mapped_column(Uuid)
    kind: Mapped[str] = mapped_column(String(48))
    status: Mapped[str] = mapped_column(String(48), server_default="queued")
    idempotency_key: Mapped[UUID] = mapped_column(Uuid)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempt_count: Mapped[int] = mapped_column(Integer, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, server_default="3")
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    claim_token: Mapped[UUID | None] = mapped_column(Uuid)
    last_failure_code: Mapped[str | None] = mapped_column(String(48))


class JobExecution(Owned, Base):
    __tablename__ = "job_execution_ledger"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_job_execution_ledger_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "job_id",), ("lifevault.background_jobs.owner_id", "lifevault.background_jobs.id",), ondelete="CASCADE"),
        UniqueConstraint("execution_key"),
        UniqueConstraint("job_id", "attempt_number"),
        Index("uq_job_execution_ledger_completed_once", "job_id", unique=True, postgresql_where=text("status = 'completed'")),
        CheckConstraint("attempt_number > 0", name="attempt_number_positive"),
        CheckConstraint("status IN ('running', 'completed', 'failed', 'expired')", name="status"),
        CheckConstraint("ended_at >= started_at", name="ended_at_order"),
        CheckConstraint("failure_code ~ '^[a-z][a-z0-9_]{0,47}$'", name="failure_code_machine"),
    )

    job_id: Mapped[UUID] = mapped_column(Uuid)
    execution_key: Mapped[UUID] = mapped_column(Uuid)
    attempt_number: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(48))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_code: Mapped[str | None] = mapped_column(String(48))


# APScheduler 3 uses this internal contract. serialized jobs are trusted code.
scheduler_jobs = Table(
    "scheduler_jobs",
    Base.metadata,
    Column("id", String(191), primary_key=True),
    Column("next_run_time", Float(25), index=True),
    Column("job_state", LargeBinary, nullable=False),
)
