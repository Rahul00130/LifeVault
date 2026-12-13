"""Financial input contracts. Amounts represent recorded values only."""
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator

from app.schemas.assets import Input, Name, Short, Notes, Money, Currency, LinkInput

Cadence = Literal["weekly", "monthly", "quarterly", "half_yearly", "yearly", "custom_days"]
Kind = Literal["bills", "subscriptions", "insurance", "expenses", "budgets", "claims"]


class Editable(Input):
    request_id: UUID
    revision: int | None = Field(None, ge=1)
    title: Name


class Sensitive(Input):
    provider: Short = ""
    reference: Short = ""
    account_label: Short = ""
    payment_method: Short = ""
    notes: Notes = ""
    document: LinkInput | None = None


class BillInput(Editable, Sensitive):
    category_id: UUID
    amount: Money
    currency: Currency
    due_on: date
    issued_on: date | None = None
    period_start: date | None = None
    period_end: date | None = None
    base_amount: Money | None = None
    discount: Money = Decimal(0)
    tax: Money = Decimal(0)
    late_fee: Money = Decimal(0)
    adjustment: Money = Decimal(0)
    cadence: Cadence | None = None
    interval: int = Field(1, ge=1, le=366)
    variable: bool = False
    dispute: bool = False
    asset_id: UUID | None = None

    @model_validator(mode="after")
    def dates(self):
        if self.issued_on and self.issued_on > self.due_on or (
                self.period_start and self.period_end and self.period_start > self.period_end):
            raise ValueError("Bill dates out of order")
        if self.base_amount is not None and self.base_amount - self.discount + self.tax + self.late_fee + self.adjustment != self.amount:
            raise ValueError("Bill components differ from total payable")
        return self


class SubscriptionInput(Editable, Sensitive):
    amount: Money
    currency: Currency
    category: Literal["entertainment","music","software","cloud_storage","internet","gaming","gym","education","news","professional","other"] = "other"
    plan: Short = ""
    starts_on: date
    next_on: date | None = None
    trial_end: date | None = None
    cadence: Cadence
    interval: int = Field(1, ge=1, le=366)
    auto_renew: bool = False
    usage: Literal["unspecified","regular","rare","unused"] = "unspecified"
    cancellation_notes: Notes = ""
    status: Literal["active","paused","cancelled","expired"] = "active"

    @model_validator(mode="after")
    def dates(self):
        if any(value and value < self.starts_on for value in (self.next_on, self.trial_end)):
            raise ValueError("Billing or trial date precedes start")
        return self


class PolicyInput(Editable, Sensitive):
    type_id: UUID
    policyholder: Name
    premium: Money
    currency: Currency
    starts_on: date
    expires_on: date | None = None
    renewal_on: date | None = None
    premium_due_on: date | None = None
    frequency: Cadence | None = None
    warning_days: int = Field(30, ge=1, le=365)
    grace_days: int | None = Field(None, ge=0, le=365)
    sum_insured: Money | None = None
    deductible: Money | None = None
    coverage: Notes = ""
    exclusions: Notes = ""
    members: Short = ""
    nominee: Short = ""
    agent: Short = ""
    co_payment: Short = ""
    asset_id: UUID | None = None
    status: Literal["draft","active","cancelled"] = "active"

    @model_validator(mode="after")
    def dates(self):
        if any(value and value < self.starts_on for value in (self.expires_on, self.renewal_on, self.premium_due_on)):
            raise ValueError("Policy date precedes start")
        if not self.provider or not self.reference:
            raise ValueError("Provider and policy reference required")
        return self


class PaymentInput(Sensitive):
    request_id: UUID
    paid_on: date
    amount: Money
    currency: Currency
    category_id: UUID
    asset_id: UUID | None = None
    service_id: UUID | None = None
    occurrence_on: date | None = None

    @model_validator(mode="after")
    def sources(self):
        if self.amount <= 0:
            raise ValueError("Payment must be positive")
        if self.asset_id and self.service_id:
            raise ValueError("Select at most one asset source")
        return self


class ExpenseInput(Editable, Sensitive):
    category_id: UUID
    amount: Money
    currency: Currency
    occurred_on: date
    ocr_job_id: UUID | None = None
    asset_id: UUID | None = None
    service_id: UUID | None = None
    tags: list[Name] = Field(default_factory=list, max_length=20)


class AdjustmentInput(Input):
    request_id: UUID
    kind: Literal["refund","reimbursement"]
    amount: Money
    occurred_on: date
    notes: Notes = ""


class BudgetInput(Editable):
    amount: Money
    currency: Currency
    starts_on: date
    ends_on: date
    category_id: UUID | None = None
    thresholds: list[Annotated[int, Field(ge=1, le=1000)]] = Field(default_factory=lambda: [50, 80, 90, 100], min_length=1, max_length=10)

    @model_validator(mode="after")
    def dates(self):
        if self.ends_on < self.starts_on:
            raise ValueError("Invalid period")
        if self.thresholds != sorted(set(self.thresholds)):
            raise ValueError("Thresholds must be unique and ascending")
        return self


class ClaimInput(Editable, Sensitive):
    policy_id: UUID
    status: Literal["draft","submitted","review","documents_requested","approved","partially_approved","rejected","settled","cancelled"] = "draft"
    incident_on: date
    submitted_on: date | None = None
    settled_on: date | None = None
    follow_up_on: date | None = None
    claimed: Money
    approved: Money | None = None
    settled: Money | None = None
    deductible: Money | None = None
    response: Notes = ""

    @model_validator(mode="after")
    def dates(self):
        if any(value and value < self.incident_on for value in (self.submitted_on, self.settled_on, self.follow_up_on)):
            raise ValueError("Claim dates out of order")
        if self.approved is not None and self.approved > self.claimed or (
                self.settled is not None and self.settled > (self.approved if self.approved is not None else self.claimed)):
            raise ValueError("Settlement exceeds recorded approval or claim")
        if self.status == "settled" and (self.settled is None or self.settled_on is None):
            raise ValueError("Settlement date and amount required")
        return self


class RenewalInput(Sensitive):
    request_id: UUID
    starts_on: date
    expires_on: date
    premium: Money
    currency: Currency
    status: Literal["pending","renewed","declined"] = "pending"
    coverage: Notes = ""

    @model_validator(mode="after")
    def dates(self):
        if self.expires_on < self.starts_on:
            raise ValueError("Renewal end precedes start")
        return self


class RecurrenceAction(Input):
    revision: int = Field(ge=1)
    action: Literal["generate","skip","pause","resume","reschedule","cancel"]
    due_on: date | None = None
    amount: Money | None = None


class Revision(Input):
    revision: int = Field(ge=1)


class MatchInput(Sensitive):
    amount: Money
    currency: Currency
    occurred_on: date


class DraftInput(Input):
    job_id: UUID
    kind: Literal["bill","expense","insurance","renewal","subscription","payment"]
