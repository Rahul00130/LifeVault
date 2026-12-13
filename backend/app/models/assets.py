from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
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
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CodeReference, Owned


class AssetCategory(CodeReference, Base):
    __tablename__ = "asset_categories"


class CustomAssetCategory(Owned, Base):
    __tablename__ = "custom_asset_categories"
    __table_args__ = (UniqueConstraint("owner_id", "id"),)

    label_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)


class Asset(Owned, Base):
    __tablename__ = "assets"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_assets_owner_page", "owner_id", "created_at", "id"),
        Index("ix_assets_owner_serial_digest", "owner_id", "serial_digest"),
        Index("ix_assets_owner_imei_digest", "owner_id", "imei_digest"),
        ForeignKeyConstraint(("category_id",), ("lifevault.asset_categories.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "custom_category_id"), ("lifevault.custom_asset_categories.owner_id", "lifevault.custom_asset_categories.id"), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "replacement_asset_id",), ("lifevault.assets.owner_id", "lifevault.assets.id",), ondelete="RESTRICT"),
        CheckConstraint("purchase_price >= 0 AND purchase_price < 'Infinity'::numeric", name="purchase_price_nonnegative"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_code"),
        CheckConstraint("(purchase_price IS NULL) = (currency IS NULL)", name="purchase_price_pair"),
        CheckConstraint("status IN ('active', 'in_service', 'sold', 'disposed', 'lost', 'replaced', 'in_storage', 'under_repair', 'damaged', 'retired', 'donated', 'archived')", name="status"),
        CheckConstraint("replacement_asset_id IS NULL OR replacement_asset_id <> id", name="not_self"),
        CheckConstraint("disposed_on >= purchased_on", name="disposed_on_order"),
    )

    category_id: Mapped[UUID | None] = mapped_column(Uuid)
    custom_category_id: Mapped[UUID | None] = mapped_column(Uuid)
    details_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    revision: Mapped[int] = mapped_column(Integer, server_default="1")
    serial_digest: Mapped[bytes | None] = mapped_column(LargeBinary)
    imei_digest: Mapped[bytes | None] = mapped_column(LargeBinary)
    favourite: Mapped[bool] = mapped_column(Boolean, server_default="false")
    viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    name_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    manufacturer_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    model_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    serial_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    merchant_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    purchased_on: Mapped[date | None] = mapped_column(Date)
    purchase_price: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    currency: Mapped[str | None] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(48), server_default="active")
    disposed_on: Mapped[date | None] = mapped_column(Date)
    replacement_asset_id: Mapped[UUID | None] = mapped_column(Uuid)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AssetDocument(Owned, Base):
    __tablename__ = "asset_documents"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_asset_documents_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "asset_id",), ("lifevault.assets.owner_id", "lifevault.assets.id",), ondelete="CASCADE"),
        ForeignKeyConstraint(("owner_id", "document_id",), ("lifevault.documents.owner_id", "lifevault.documents.id",), ondelete="RESTRICT"),
        UniqueConstraint("asset_id", "document_id", "kind"),
        CheckConstraint("kind IN ('invoice', 'warranty', 'policy', 'receipt', 'service', 'other')", name="kind"),
        Index("ix_asset_documents_document", "owner_id", "document_id"),
    )

    asset_id: Mapped[UUID] = mapped_column(Uuid)
    document_id: Mapped[UUID] = mapped_column(Uuid)
    kind: Mapped[str] = mapped_column(String(48))


class Warranty(Owned, Base):
    __tablename__ = "warranties"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_warranties_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "asset_id",), ("lifevault.assets.owner_id", "lifevault.assets.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "warranty_document_id",), ("lifevault.documents.owner_id", "lifevault.documents.id",), ondelete="RESTRICT"),
        CheckConstraint("verification_status IN ('unverified', 'verified', 'rejected')", name="verification_status"),
        CheckConstraint("expires_on >= starts_on", name="expires_on_order"),
        Index("ix_warranties_asset", "owner_id", "asset_id"),
        Index("ix_warranties_expiry", "owner_id", "expires_on", postgresql_where=text("deleted_at IS NULL AND expires_on IS NOT NULL")),
    )

    asset_id: Mapped[UUID] = mapped_column(Uuid)
    warranty_document_id: Mapped[UUID | None] = mapped_column(Uuid)
    provider_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    details_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    starts_on: Mapped[date | None] = mapped_column(Date)
    expires_on: Mapped[date | None] = mapped_column(Date)
    verification_status: Mapped[str] = mapped_column(String(48), server_default="unverified")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WarrantyClaim(Owned, Base):
    __tablename__ = "warranty_claims"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_warranty_claims_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "warranty_id",), ("lifevault.warranties.owner_id", "lifevault.warranties.id",), ondelete="RESTRICT"),
        CheckConstraint("status IN ('submitted', 'review', 'approved', 'denied', 'closed', 'draft', 'information_required', 'repair', 'replacement', 'cancelled')", name="status"),
        CheckConstraint("closed_at >= submitted_at", name="closed_at_order"),
        Index("ix_warranty_claims_warranty", "owner_id", "warranty_id"),
    )

    warranty_id: Mapped[UUID] = mapped_column(Uuid)
    status: Mapped[str] = mapped_column(String(48), server_default="submitted")
    claim_reference_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcomes_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)


class ServiceRecord(Owned, Base):
    __tablename__ = "service_records"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_service_records_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "asset_id",), ("lifevault.assets.owner_id", "lifevault.assets.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "document_id",), ("lifevault.documents.owner_id", "lifevault.documents.id",), ondelete="RESTRICT"),
        CheckConstraint("expense_amount >= 0 AND expense_amount < 'Infinity'::numeric", name="expense_amount_nonnegative"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_code"),
        CheckConstraint("(expense_amount IS NULL) = (currency IS NULL)", name="expense_amount_pair"),
        Index("ix_service_records_history", "owner_id", "asset_id", "serviced_on"),
    )

    asset_id: Mapped[UUID] = mapped_column(Uuid)
    document_id: Mapped[UUID | None] = mapped_column(Uuid)
    serviced_on: Mapped[date] = mapped_column(Date)
    provider_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    description_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    expense_amount: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    currency: Mapped[str | None] = mapped_column(String(3))


class MaintenanceSchedule(Owned, Base):
    __tablename__ = "maintenance_schedules"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_maintenance_schedules_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "asset_id",), ("lifevault.assets.owner_id", "lifevault.assets.id",), ondelete="RESTRICT"),
        Index("ix_maintenance_schedules_asset", "owner_id", "asset_id"),
        Index("ix_maintenance_schedules_due", "next_due_at", postgresql_where=text("active")),
    )

    asset_id: Mapped[UUID] = mapped_column(Uuid)
    next_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    timezone: Mapped[str] = mapped_column(String(64))
    recurrence_rule: Mapped[str | None] = mapped_column(String(160))
    active: Mapped[bool] = mapped_column(Boolean, server_default="true")
    label_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    details_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)


class InsuranceType(CodeReference, Base):
    __tablename__ = "insurance_types"


class InsurancePolicy(Owned, Base):
    __tablename__ = "insurance_policies"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_insurance_policies_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("type_id",), ("lifevault.insurance_types.id",), ondelete="RESTRICT"),
        CheckConstraint("premium >= 0 AND premium < 'Infinity'::numeric", name="premium_nonnegative"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_code"),
        CheckConstraint("expires_on >= starts_on", name="expires_on_order"),
        CheckConstraint("renewal_on >= starts_on", name="renewal_on_order"),
        CheckConstraint("status IN ('draft', 'active', 'expired', 'cancelled')", name="status"),
        Index("ix_insurance_policies_renewal", "owner_id", "renewal_on", postgresql_where=text("deleted_at IS NULL")),
    )

    type_id: Mapped[UUID] = mapped_column(Uuid)
    provider_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    policy_number_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    holder_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    coverage_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    premium: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    currency: Mapped[str] = mapped_column(String(3))
    starts_on: Mapped[date] = mapped_column(Date)
    expires_on: Mapped[date | None] = mapped_column(Date)
    renewal_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(48), server_default="active")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    details_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    revision: Mapped[int] = mapped_column(Integer, server_default="1")


class InsuranceDocument(Owned, Base):
    __tablename__ = "insurance_documents"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_insurance_documents_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "policy_id",), ("lifevault.insurance_policies.owner_id", "lifevault.insurance_policies.id",), ondelete="CASCADE"),
        ForeignKeyConstraint(("owner_id", "document_id",), ("lifevault.documents.owner_id", "lifevault.documents.id",), ondelete="RESTRICT"),
        UniqueConstraint("policy_id", "document_id", "kind"),
        CheckConstraint("kind IN ('invoice', 'warranty', 'policy', 'receipt', 'service', 'other')", name="kind"),
        Index("ix_insurance_documents_document", "owner_id", "document_id"),
    )

    policy_id: Mapped[UUID] = mapped_column(Uuid)
    document_id: Mapped[UUID] = mapped_column(Uuid)
    kind: Mapped[str] = mapped_column(String(48))


class InsuranceRenewal(Owned, Base):
    __tablename__ = "insurance_renewals"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_insurance_renewals_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "policy_id",), ("lifevault.insurance_policies.owner_id", "lifevault.insurance_policies.id",), ondelete="RESTRICT"),
        UniqueConstraint("policy_id", "period_starts_on"),
        CheckConstraint("period_ends_on >= period_starts_on", name="period_ends_on_order"),
        CheckConstraint("premium >= 0 AND premium < 'Infinity'::numeric", name="premium_nonnegative"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_code"),
        CheckConstraint("status IN ('pending', 'renewed', 'declined', 'expired')", name="status"),
    )

    policy_id: Mapped[UUID] = mapped_column(Uuid)
    period_starts_on: Mapped[date] = mapped_column(Date)
    period_ends_on: Mapped[date] = mapped_column(Date)
    renewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    premium: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(48), server_default="pending")
    details_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
