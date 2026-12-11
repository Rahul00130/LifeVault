from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CodeReference, Owned, Record


class User(Record, Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email_normalized"),
        CheckConstraint("email_normalized = lower(btrim(email_normalized)) AND position('@' in email_normalized) > 1", name="email_normalized"),
        CheckConstraint("password_hash LIKE '$argon2id$%'", name="argon2id"),
        CheckConstraint("status IN ('pending', 'active', 'suspended', 'deleted')", name="status"),
        CheckConstraint("(status = 'deleted') = (deleted_at IS NOT NULL)", name="deleted_state"),
    )

    email_normalized: Mapped[str] = mapped_column(String(320))
    password_hash: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(48), server_default="pending")
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UserProfile(Owned, Base):
    __tablename__ = "user_profiles"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_user_profiles_owner_page", "owner_id", "created_at", "id"),
        UniqueConstraint("owner_id"),
        ForeignKeyConstraint(("owner_id", "profile_image_version_id",), ("lifevault.document_versions.owner_id", "lifevault.document_versions.id",), ondelete="RESTRICT"),
        CheckConstraint("preferred_currency ~ '^[A-Z]{3}$'", name="preferred_currency_code"),
        CheckConstraint("theme IN ('system', 'light', 'dark')", name="theme"),
    )

    display_name: Mapped[str] = mapped_column(String(160))
    profile_image_version_id: Mapped[UUID | None] = mapped_column(Uuid)
    language: Mapped[str] = mapped_column(String(35), server_default="en")
    timezone: Mapped[str] = mapped_column(String(64), server_default="UTC")
    theme: Mapped[str] = mapped_column(String(48), server_default="system")
    preferred_currency: Mapped[str] = mapped_column(String(3))
    notification_enabled: Mapped[bool] = mapped_column(Boolean, server_default="true")


class UserSession(Record, Base):
    __tablename__ = "user_sessions"
    __table_args__ = (
        ForeignKeyConstraint(("user_id",), ("lifevault.users.id",), ondelete="CASCADE"),
        UniqueConstraint("token_digest"),
        CheckConstraint("octet_length(token_digest) = 32", name="token_digest_length"),
        CheckConstraint("(revoked_at IS NULL) = (revocation_reason IS NULL)", name="revoked_at_pair"),
        CheckConstraint("expires_at > created_at", name="expires_order"),
        CheckConstraint("last_activity_at >= created_at", name="last_activity_at_order"),
        CheckConstraint("revoked_at >= created_at", name="revoked_at_order"),
        Index("ix_user_sessions_family", "user_id", "token_family_id"),
        Index("ix_user_sessions_live_expiration", "expires_at", postgresql_where=text("revoked_at IS NULL")),
    )

    user_id: Mapped[UUID] = mapped_column(Uuid)
    token_digest: Mapped[bytes] = mapped_column(LargeBinary)
    token_family_id: Mapped[UUID] = mapped_column(Uuid)
    device_label_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revocation_reason: Mapped[str | None] = mapped_column(String(48))


class EmailVerificationToken(Record, Base):
    __tablename__ = "email_verification_tokens"
    __table_args__ = (
        ForeignKeyConstraint(("user_id",), ("lifevault.users.id",), ondelete="CASCADE"),
        UniqueConstraint("token_digest"),
        CheckConstraint("octet_length(token_digest) = 32", name="token_digest_length"),
        CheckConstraint("expires_at > created_at", name="expiry"),
        CheckConstraint("consumed_at >= created_at", name="consumed_at_order"),
        CheckConstraint("revoked_at >= created_at", name="revoked_at_order"),
        Index("ix_email_verification_tokens_user_expiry", "user_id", "expires_at"),
    )

    user_id: Mapped[UUID] = mapped_column(Uuid)
    token_digest: Mapped[bytes] = mapped_column(LargeBinary)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PasswordResetToken(Record, Base):
    __tablename__ = "password_reset_tokens"
    __table_args__ = (
        ForeignKeyConstraint(("user_id",), ("lifevault.users.id",), ondelete="CASCADE"),
        UniqueConstraint("token_digest"),
        CheckConstraint("octet_length(token_digest) = 32", name="token_digest_length"),
        CheckConstraint("expires_at > created_at", name="expiry"),
        CheckConstraint("consumed_at >= created_at", name="consumed_at_order"),
        CheckConstraint("revoked_at >= created_at", name="revoked_at_order"),
        Index("ix_password_reset_tokens_user_expiry", "user_id", "expires_at"),
    )

    user_id: Mapped[UUID] = mapped_column(Uuid)
    token_digest: Mapped[bytes] = mapped_column(LargeBinary)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UserSecuritySettings(Record, Base):
    __tablename__ = "user_security_settings"
    __table_args__ = (
        ForeignKeyConstraint(("user_id",), ("lifevault.users.id",), ondelete="CASCADE"),
        UniqueConstraint("user_id"),
        CheckConstraint("(totp_ciphertext IS NULL) = (totp_key_ref IS NULL)", name="totp_ciphertext_pair"),
        CheckConstraint("NOT totp_enabled OR totp_ciphertext IS NOT NULL", name="totp_enabled"),
    )

    user_id: Mapped[UUID] = mapped_column(Uuid)
    totp_enabled: Mapped[bool] = mapped_column(Boolean, server_default="false")
    totp_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    totp_key_ref: Mapped[str | None] = mapped_column(String(160))
    security_alerts_enabled: Mapped[bool] = mapped_column(Boolean, server_default="true")
    require_sensitive_reauth: Mapped[bool] = mapped_column(Boolean, server_default="true")


class RecoveryCode(Record, Base):
    __tablename__ = "recovery_codes"
    __table_args__ = (
        ForeignKeyConstraint(("user_id",), ("lifevault.users.id",), ondelete="CASCADE"),
        UniqueConstraint("user_id", "code_digest"),
        CheckConstraint("octet_length(code_digest) = 32", name="code_digest_length"),
        CheckConstraint("consumed_at >= created_at", name="consumed_at_order"),
        CheckConstraint("revoked_at >= created_at", name="revoked_at_order"),
    )

    user_id: Mapped[UUID] = mapped_column(Uuid)
    code_digest: Mapped[bytes] = mapped_column(LargeBinary)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Role(CodeReference, Base):
    __tablename__ = "roles"


class UserRole(Record, Base):
    __tablename__ = "user_roles"
    __table_args__ = (
        ForeignKeyConstraint(("user_id",), ("lifevault.users.id",), ondelete="CASCADE"),
        ForeignKeyConstraint(("role_id",), ("lifevault.roles.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("granted_by_id",), ("lifevault.users.id",), ondelete="SET NULL"),
        Index("uq_user_roles_active", "user_id", "role_id", unique=True, postgresql_where=text("revoked_at IS NULL")),
    )

    user_id: Mapped[UUID] = mapped_column(Uuid)
    role_id: Mapped[UUID] = mapped_column(Uuid)
    granted_by_id: Mapped[UUID | None] = mapped_column(Uuid)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
