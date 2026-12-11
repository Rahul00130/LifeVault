from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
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

from app.models.base import Base, Owned, Record


class FamilyGroup(Owned, Base):
    __tablename__ = "family_groups"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_family_groups_owner_page", "owner_id", "created_at", "id"),
    )

    name_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FamilyMember(Record, Base):
    __tablename__ = "family_members"
    __table_args__ = (
        ForeignKeyConstraint(("family_group_id",), ("lifevault.family_groups.id",), ondelete="CASCADE"),
        ForeignKeyConstraint(("user_id",), ("lifevault.users.id",), ondelete="RESTRICT"),
        UniqueConstraint("family_group_id", "user_id"),
        CheckConstraint("member_role IN ('manager', 'member')", name="member_role"),
        Index("ix_family_members_user", "user_id", "family_group_id"),
    )

    family_group_id: Mapped[UUID] = mapped_column(Uuid)
    user_id: Mapped[UUID] = mapped_column(Uuid)
    member_role: Mapped[str] = mapped_column(String(48), server_default="member")
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FamilyInvitation(Owned, Base):
    __tablename__ = "family_invitations"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_family_invitations_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "family_group_id",), ("lifevault.family_groups.owner_id", "lifevault.family_groups.id",), ondelete="CASCADE"),
        UniqueConstraint("token_digest"),
        CheckConstraint("octet_length(token_digest) = 32", name="token_digest_length"),
        CheckConstraint("expires_at > created_at", name="expiry"),
        Index("ix_family_invitations_expires", "expires_at", postgresql_where=text("accepted_at IS NULL AND revoked_at IS NULL")),
    )

    family_group_id: Mapped[UUID] = mapped_column(Uuid)
    invitee_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    token_digest: Mapped[bytes] = mapped_column(LargeBinary)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FamilyProfile(Owned, Base):
    __tablename__ = "family_profiles"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_family_profiles_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "family_group_id",), ("lifevault.family_groups.owner_id", "lifevault.family_groups.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("family_group_id", "linked_user_id",), ("lifevault.family_members.family_group_id", "lifevault.family_members.user_id",), ondelete="RESTRICT"),
        UniqueConstraint("family_group_id", "id"),
    )

    family_group_id: Mapped[UUID] = mapped_column(Uuid)
    linked_user_id: Mapped[UUID | None] = mapped_column(Uuid)
    display_name_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    consent_recorded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FamilyPermission(Owned, Base):
    __tablename__ = "family_permissions"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_family_permissions_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "family_group_id",), ("lifevault.family_groups.owner_id", "lifevault.family_groups.id",), ondelete="CASCADE"),
        ForeignKeyConstraint(("family_group_id", "profile_id",), ("lifevault.family_profiles.family_group_id", "lifevault.family_profiles.id",), ondelete="CASCADE"),
        ForeignKeyConstraint(("family_group_id", "grantee_user_id",), ("lifevault.family_members.family_group_id", "lifevault.family_members.user_id",), ondelete="RESTRICT"),
        CheckConstraint("scope IN ('view_profile', 'manage_profile')", name="scope"),
        Index("uq_family_permissions_active", "profile_id", "grantee_user_id", "scope", unique=True, postgresql_where=text("revoked_at IS NULL")),
        CheckConstraint("expires_at IS NULL OR expires_at > created_at", name="expiry"),
    )

    family_group_id: Mapped[UUID] = mapped_column(Uuid)
    profile_id: Mapped[UUID] = mapped_column(Uuid)
    grantee_user_id: Mapped[UUID] = mapped_column(Uuid)
    scope: Mapped[str] = mapped_column(String(48))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
