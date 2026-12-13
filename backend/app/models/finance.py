from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Integer,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CodeReference, Owned


class BillCategory(CodeReference, Base):
    __tablename__ = "bill_categories"


class Bill(Owned, Base):
    __tablename__ = "bills"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_bills_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("category_id",), ("lifevault.bill_categories.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "invoice_document_id",), ("lifevault.documents.owner_id", "lifevault.documents.id",), ondelete="RESTRICT"),
        UniqueConstraint("owner_id", "id", "currency"),
        Index("uq_bills_external", "owner_id", "external_lookup_digest", unique=True, postgresql_where=text("external_lookup_digest IS NOT NULL")),
        CheckConstraint("octet_length(external_lookup_digest) = 32", name="external_lookup_digest_length"),
        CheckConstraint("amount >= 0 AND amount < 'Infinity'::numeric", name="amount_nonnegative"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_code"),
        CheckConstraint("status IN ('pending', 'partial', 'paid', 'cancelled')", name="status"),
        CheckConstraint("(recurrence_rule IS NULL) = (recurrence_timezone IS NULL)", name="recurrence_rule_pair"),
        Index("ix_bills_due", "owner_id", "due_on", postgresql_where=text("deleted_at IS NULL AND status IN ('pending','partial')")),
    )

    category_id: Mapped[UUID] = mapped_column(Uuid)
    invoice_document_id: Mapped[UUID | None] = mapped_column(Uuid)
    title_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    vendor_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    external_lookup_digest: Mapped[bytes | None] = mapped_column(LargeBinary)
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    currency: Mapped[str] = mapped_column(String(3))
    due_on: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(48), server_default="pending")
    recurrence_rule: Mapped[str | None] = mapped_column(String(160))
    recurrence_timezone: Mapped[str | None] = mapped_column(String(64))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    details_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    revision: Mapped[int] = mapped_column(Integer, server_default="1")


class BillPayment(Owned, Base):
    __tablename__ = "bill_payments"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_bill_payments_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "bill_id", "currency",), ("lifevault.bills.owner_id", "lifevault.bills.id", "lifevault.bills.currency",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "receipt_document_id",), ("lifevault.documents.owner_id", "lifevault.documents.id",), ondelete="RESTRICT"),
        UniqueConstraint("owner_id", "idempotency_key"),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("amount >= 0 AND amount < 'Infinity'::numeric", name="amount_nonnegative"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_code"),
        CheckConstraint("status IN ('pending', 'completed', 'void')", name="status"),
        CheckConstraint("status <> 'completed' OR paid_at IS NOT NULL", name="paid_time"),
        Index("ix_bill_payments_bill", "owner_id", "bill_id", "paid_at"),
        UniqueConstraint("owner_id", "id", "currency"),
    )

    bill_id: Mapped[UUID] = mapped_column(Uuid)
    receipt_document_id: Mapped[UUID | None] = mapped_column(Uuid)
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    currency: Mapped[str] = mapped_column(String(3))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(48), server_default="pending")
    idempotency_key: Mapped[UUID] = mapped_column(Uuid)
    details_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)


class Subscription(Owned, Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_subscriptions_owner_page", "owner_id", "created_at", "id"),
        CheckConstraint("amount >= 0 AND amount < 'Infinity'::numeric", name="amount_nonnegative"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_code"),
        UniqueConstraint("owner_id", "id", "currency"),
        CheckConstraint("status IN ('active', 'paused', 'cancelled', 'expired')", name="status"),
        Index("ix_subscriptions_renewal", "owner_id", "renewal_on", postgresql_where=text("deleted_at IS NULL AND status = 'active'")),
    )

    name_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    vendor_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    currency: Mapped[str] = mapped_column(String(3))
    renewal_on: Mapped[date | None] = mapped_column(Date)
    recurrence_rule: Mapped[str] = mapped_column(String(160))
    timezone: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(48), server_default="active")
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    details_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    revision: Mapped[int] = mapped_column(Integer, server_default="1")


class SubscriptionPayment(Owned, Base):
    __tablename__ = "subscription_payments"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_subscription_payments_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("owner_id", "subscription_id", "currency",), ("lifevault.subscriptions.owner_id", "lifevault.subscriptions.id", "lifevault.subscriptions.currency",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "invoice_document_id",), ("lifevault.documents.owner_id", "lifevault.documents.id",), ondelete="RESTRICT"),
        UniqueConstraint("owner_id", "idempotency_key"),
        CheckConstraint("amount >= 0 AND amount < 'Infinity'::numeric", name="amount_nonnegative"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_code"),
        CheckConstraint("status IN ('pending', 'completed', 'void')", name="status"),
        CheckConstraint("status <> 'completed' OR paid_at IS NOT NULL", name="paid_time"),
        Index("ix_subscription_payments_cycle", "owner_id", "subscription_id", "occurrence_on"),
        UniqueConstraint("owner_id", "id", "currency"),
    )

    subscription_id: Mapped[UUID] = mapped_column(Uuid)
    invoice_document_id: Mapped[UUID | None] = mapped_column(Uuid)
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    currency: Mapped[str] = mapped_column(String(3))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(48), server_default="pending")
    occurrence_on: Mapped[date] = mapped_column(Date)
    idempotency_key: Mapped[UUID] = mapped_column(Uuid)
    details_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)


class ExpenseCategory(CodeReference, Base):
    __tablename__ = "expense_categories"


class Expense(Owned, Base):
    __tablename__ = "expenses"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index("ix_expenses_owner_page", "owner_id", "created_at", "id"),
        ForeignKeyConstraint(("category_id",), ("lifevault.expense_categories.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "invoice_document_id",), ("lifevault.documents.owner_id", "lifevault.documents.id",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "bill_payment_id", "currency",), ("lifevault.bill_payments.owner_id", "lifevault.bill_payments.id", "lifevault.bill_payments.currency",), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "subscription_payment_id", "currency",), ("lifevault.subscription_payments.owner_id", "lifevault.subscription_payments.id", "lifevault.subscription_payments.currency",), ondelete="RESTRICT"),
        CheckConstraint("amount >= 0 AND amount < 'Infinity'::numeric", name="amount_nonnegative"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_code"),
        CheckConstraint("num_nonnulls(bill_payment_id,subscription_payment_id) <= 1", name="one_payment"),
        UniqueConstraint("owner_id", "posting_key"),
        Index("uq_expenses_bill_payment", "owner_id", "bill_payment_id", unique=True, postgresql_where=text("bill_payment_id IS NOT NULL")),
        Index("uq_expenses_subscription_payment", "owner_id", "subscription_payment_id", unique=True, postgresql_where=text("subscription_payment_id IS NOT NULL")),
        Index("uq_expenses_invoice", "owner_id", "invoice_document_id", unique=True, postgresql_where=text("invoice_document_id IS NOT NULL")),
        Index("ix_expenses_analytics", "owner_id", "currency", "occurred_on", postgresql_where=text("deleted_at IS NULL")),
        ForeignKeyConstraint(("owner_id", "asset_id"), ("lifevault.assets.owner_id", "lifevault.assets.id"), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "service_id"), ("lifevault.service_records.owner_id", "lifevault.service_records.id"), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "parent_id"), ("lifevault.expenses.owner_id", "lifevault.expenses.id"), ondelete="RESTRICT"),
        ForeignKeyConstraint(("owner_id", "renewal_id"), ("lifevault.insurance_renewals.owner_id", "lifevault.insurance_renewals.id"), ondelete="RESTRICT"),
        UniqueConstraint("owner_id", "asset_id"),
        UniqueConstraint("owner_id", "service_id"),
        UniqueConstraint("owner_id", "renewal_id"),
        CheckConstraint("num_nonnulls(asset_id,service_id) <= 1 AND num_nonnulls(bill_payment_id,subscription_payment_id,renewal_id) <= 1", name="canonical_sources"),
        CheckConstraint("kind IN ('expense','refund','reimbursement')", name="kind"),
        CheckConstraint("(kind = 'expense') = (parent_id IS NULL)", name="adjustment_source"),
    )

    category_id: Mapped[UUID] = mapped_column(Uuid)
    invoice_document_id: Mapped[UUID | None] = mapped_column(Uuid)
    bill_payment_id: Mapped[UUID | None] = mapped_column(Uuid)
    subscription_payment_id: Mapped[UUID | None] = mapped_column(Uuid)
    description_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    currency: Mapped[str] = mapped_column(String(3))
    occurred_on: Mapped[date] = mapped_column(Date)
    posting_key: Mapped[UUID] = mapped_column(Uuid)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    asset_id: Mapped[UUID | None] = mapped_column(Uuid)
    service_id: Mapped[UUID | None] = mapped_column(Uuid)
    renewal_id: Mapped[UUID | None] = mapped_column(Uuid)
    parent_id: Mapped[UUID | None] = mapped_column(Uuid)
    kind: Mapped[str] = mapped_column(String(16), server_default="expense")
    revision: Mapped[int] = mapped_column(Integer, server_default="1")


class Budget(Owned, Base):
    __tablename__ = "budgets"
    __table_args__ = (
        ForeignKeyConstraint(("category_id",), ("lifevault.expense_categories.id",), ondelete="RESTRICT"),
        CheckConstraint("ends_on >= starts_on", name="period_order"),
        CheckConstraint("amount >= 0 AND amount < 'Infinity'::numeric", name="amount"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency"),
        Index("ix_budgets_owner_period", "owner_id", "starts_on", "ends_on"),
    )
    category_id: Mapped[UUID | None] = mapped_column(Uuid)
    label_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    currency: Mapped[str] = mapped_column(String(3))
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    revision: Mapped[int] = mapped_column(Integer, server_default="1")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class InsuranceClaim(Owned, Base):
    __tablename__ = "insurance_claims"
    __table_args__ = (
        ForeignKeyConstraint(("owner_id", "policy_id"), ("lifevault.insurance_policies.owner_id", "lifevault.insurance_policies.id"), ondelete="RESTRICT"),
        Index("ix_insurance_claims_owner_policy", "owner_id", "policy_id"),
        CheckConstraint("status IN ('draft','submitted','review','documents_requested','approved','partially_approved','rejected','settled','cancelled')", name="status"),
    )
    policy_id: Mapped[UUID] = mapped_column(Uuid)
    status: Mapped[str] = mapped_column(String(24))
    details_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    revision: Mapped[int] = mapped_column(Integer, server_default="1")
