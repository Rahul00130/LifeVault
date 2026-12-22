from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class StatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["active", "suspended"]
    expected_status: Literal["active", "suspended"]


class AccountSummary(BaseModel):
    id: UUID
    status: str
    created_at: datetime
    manageable: bool


class Event(BaseModel):
    event_code: str
    outcome: str
    created_at: datetime
    severity: str | None = None


class Overview(BaseModel):
    accounts: list[AccountSummary]
    more: bool
    totals: dict[str, int]
    services: dict[str, str]
    flags: dict[str, bool]
    versions: int
    storage_bytes: int
    jobs: dict[str, int]
    ocr: dict[str, int]
    backup_verified_at: datetime | None
    security: list[Event]
    audit: list[Event]
    alerts: list[str]
