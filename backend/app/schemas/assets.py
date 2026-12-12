"""Validated requests for asset and product lifecycle management."""
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=240)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Notes = Annotated[str, StringConstraints(strip_whitespace=True, max_length=3000)]
Money = Annotated[Decimal, Field(ge=0, max_digits=19, decimal_places=4)]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
Condition = Literal["new", "excellent", "good", "fair", "poor", "non_functional", "unknown"]
Lifecycle = Literal["active", "in_storage", "under_repair", "lost", "damaged", "retired", "sold", "donated", "disposed", "archived"]
LinkKind = Literal["invoice", "warranty", "receipt", "service", "other"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class LinkInput(Input):
    document_id: UUID
    version_id: UUID | None = None
    kind: LinkKind = "other"


class OcrSource(Input):
    job_id: UUID
    item: int | None = Field(None, ge=0, lt=30)


class AssetInput(Input):
    name: Name
    category_id: UUID | None = None
    custom_category_id: UUID | None = None
    brand: Short = ""
    model: Short = ""
    serial: Short = ""
    imei: Annotated[str, StringConstraints(pattern=r"^(?:[0-9]{15})?$")] = ""
    merchant: Short = ""
    merchant_contact: Short = ""
    purchase_location: Short = ""
    invoice_number: Short = ""
    payment_method: Short = ""
    purchased_on: date | None = None
    purchase_price: Money | None = None
    currency: Currency | None = None
    quantity: int = Field(1, ge=1, le=10000)
    ownership: Literal["owned", "shared", "leased", "borrowed", "other"] = "owned"
    condition: Condition = "unknown"
    location: Short = ""
    description: Notes = ""
    notes: Notes = ""
    tags: list[Name] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def coherent(self):
        if (self.purchase_price is None) != (self.currency is None):
            raise ValueError("Price and currency must be provided together")
        if self.category_id and self.custom_category_id:
            raise ValueError("Only one asset category can be selected")
        if self.imei:
            digits = [int(char) for char in self.imei]
            total = sum(value if index % 2 == 0 else (value * 2 - 9 if value >= 5 else value * 2)
                        for index, value in enumerate(digits))
            if total % 10:
                raise ValueError("IMEI checksum is invalid")
        return self


class WarrantyInput(Input):
    kind: Literal["manufacturer", "seller", "extended", "third_party", "component", "accidental_damage", "service"]
    provider: Name
    reference: Short = ""
    coverage: Notes = ""
    exclusions: Notes = ""
    terms: Notes = ""
    contact: Short = ""
    instructions: Notes = ""
    starts_on: date | None = None
    expires_on: date | None = None
    duration_months: int | None = Field(None, ge=1, le=1200)
    start_confirmed: bool = False
    lifetime: bool = False
    cancelled: bool = False
    warning_days: Literal[7, 15, 30, 60, 90] = 30
    document_id: UUID | None = None

    @model_validator(mode="after")
    def coherent(self):
        if self.lifetime and (self.expires_on or self.duration_months):
            raise ValueError("Lifetime coverage cannot include a fixed expiry")
        if self.expires_on and self.starts_on and self.expires_on < self.starts_on:
            raise ValueError("Expiry precedes the start")
        return self


class AssetCreate(AssetInput):
    request_id: UUID
    source: OcrSource | None = None
    documents: list[LinkInput] = Field(default_factory=list, max_length=12)
    warranty: WarrantyInput | None = None


class AssetUpdate(AssetInput):
    revision: int = Field(ge=1)


class Transition(Input):
    revision: int = Field(ge=1)
    status: Lifecycle
    occurred_on: date | None = None
    sale_price: Money | None = None
    currency: Currency | None = None
    notes: Notes = ""

    @model_validator(mode="after")
    def coherent(self):
        if (self.sale_price is None) != (self.currency is None):
            raise ValueError("Sale price and currency must be provided together")
        if self.status != "sold" and self.sale_price is not None:
            raise ValueError("Sale proceeds only apply to sold assets")
        return self


class ServiceInput(Input):
    kind: Literal["routine", "preventive", "repair", "component", "inspection", "cleaning", "software", "battery", "warranty", "other"]
    serviced_on: date
    provider: Name
    problem: Notes = ""
    work: Notes = ""
    components: Notes = ""
    labour: Money | None = None
    parts: Money | None = None
    tax: Money | None = None
    total: Money | None = None
    currency: Currency | None = None
    next_on: date | None = None
    service_warranty_on: date | None = None
    document_id: UUID | None = None
    notes: Notes = ""

    @model_validator(mode="after")
    def coherent(self):
        if self.total is None and any(x is not None for x in (self.labour, self.parts, self.tax)):
            raise ValueError("Recorded total is required when itemizing costs")
        if (self.total is None) != (self.currency is None):
            raise ValueError("Total and currency must be provided together")
        if any(x and x < self.serviced_on for x in (self.next_on, self.service_warranty_on)):
            raise ValueError("Service follow-up dates cannot precede service")
        return self


class ClaimInput(Input):
    status: Literal["draft", "submitted", "review", "information_required", "approved", "denied", "repair", "replacement", "closed", "cancelled"] = "draft"
    reference: Short = ""
    issue: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=3000)]
    occurred_on: date | None = None
    submitted_on: date | None = None
    expected_on: date | None = None
    resolved_on: date | None = None
    center: Short = ""
    contact: Short = ""
    response: Notes = ""
    resolution: Notes = ""
    reimbursement: Money | None = None
    currency: Currency | None = None
    documents: list[UUID] = Field(default_factory=list, max_length=12)
    notes: Notes = ""

    @model_validator(mode="after")
    def coherent(self):
        first = self.submitted_on or self.occurred_on
        if self.submitted_on and self.occurred_on and self.submitted_on < self.occurred_on:
            raise ValueError("Submission precedes issue")
        if first and any(value and value < first for value in (self.expected_on, self.resolved_on)):
            raise ValueError("Resolution dates precede submission or issue")
        if (self.reimbursement is None) != (self.currency is None):
            raise ValueError("Reimbursement and currency must be provided together")
        return self


class ScheduleInput(Input):
    title: Name
    due_on: date
    unit: Literal["once", "days", "weeks", "months", "years", "usage"] = "once"
    interval: int = Field(1, ge=1, le=1200)
    priority: Literal["low", "normal", "high"] = "normal"
    usage_target: int | None = Field(None, gt=0)
    notes: Notes = ""


class ScheduleAction(Input):
    expected_due: date
    action: Literal["complete", "skip", "reschedule", "cancel"]
    effective_on: date | None = Field(None, alias="date")
    usage_reading: int | None = Field(None, ge=0)
    notes: Notes = ""


class Depreciation(Input):
    method: Literal["straight_line", "declining_balance"]
    years: int = Field(ge=1, le=100)
    elapsed: int = Field(ge=0, le=100)
    residual: Money = Decimal(0)
    annual_percent: Annotated[Decimal, Field(gt=0, le=100, decimal_places=4)] | None = None


class ReminderCandidate(Input):
    idempotency_key: UUID
    asset_id: UUID
    source_id: UUID
    kind: Literal["warranty_expiry", "maintenance_due", "maintenance_overdue", "claim_follow_up", "service_warranty_expiry"]
    due_on: date
