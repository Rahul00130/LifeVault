"""Validated owner requests for scheduling and notification preferences."""
from datetime import date, datetime, time
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator, model_validator
from app.schemas.assets import Input, LinkInput, Name, Notes

Module = Literal["personal", "finance", "assets", "documents"]
Priority = Literal["low", "normal", "high", "urgent"]
Channel = Literal["in_app", "email", "browser"]
Offset = Annotated[int, Field(ge=-30, le=365)]


def zone(value):
    try:
        ZoneInfo(value)
    except (ValueError, ZoneInfoNotFoundError):
        raise ValueError("Choose a valid IANA timezone") from None
    return value


class ReminderInput(Input):
    request_id: UUID
    revision: int | None = Field(None, ge=1)
    title: Name
    description: Notes = ""
    notes: Notes = ""
    category: Name = "Personal"
    day: date
    clock: time = time(9)
    timezone: str = Field("Asia/Kolkata", max_length=64)
    priority: Priority = "normal"
    cadence: Literal["daily", "weekly", "monthly", "yearly"] | None = None
    interval: int = Field(1, ge=1, le=365)
    offsets: list[Offset] = Field(default_factory=lambda: [0], min_length=1, max_length=8)
    channels: list[Channel] = Field(default_factory=lambda: ["in_app"], min_length=1, max_length=3)
    asset_id: UUID | None = None
    document: LinkInput | None = None
    finance_kind: Literal["bills","insurance","subscriptions","claims","expenses","budgets"] | None = None
    finance_id: UUID | None = None

    _zone = field_validator("timezone")(zone)

    @model_validator(mode="after")
    def valid(self):
        if not 1970 <= self.day.year <= 2200 or self.clock.tzinfo is not None:
            raise ValueError("Choose a local date and clock time")
        if len(set(self.offsets)) != len(self.offsets) or len(set(self.channels)) != len(self.channels):
            raise ValueError("Offsets and channels must be unique")
        if bool(self.finance_kind) != bool(self.finance_id):
            raise ValueError("Select both the financial record type and ID")
        return self


class Preferences(Input):
    timezone: str = Field("Asia/Kolkata", max_length=64)
    enabled_modules: list[Module] = Field(default_factory=lambda: ["personal","finance","assets","documents"], max_length=4)
    channels: list[Channel] = Field(default_factory=lambda: ["in_app"], max_length=3)
    module_offsets: dict[Module, list[Offset]] = Field(default_factory=lambda: {"assets":[7,0],"finance":[3,0],"documents":[7,0],"personal":[0]}, max_length=4)
    quiet_start: time | None = None
    quiet_end: time | None = None
    quiet_days: list[Annotated[int, Field(ge=0, le=6)]] = Field(default_factory=lambda: list(range(7)), max_length=7)
    allow_urgent: bool = False
    daily_digest: bool = False
    weekly_digest: bool = False
    browser_permission: Literal["default","granted","denied","unsupported"] = "default"
    _zone = field_validator("timezone")(zone)

    @model_validator(mode="after")
    def valid(self):
        if (self.quiet_start is None) != (self.quiet_end is None):
            raise ValueError("Provide both quiet-hour times")
        if self.quiet_start is not None and (self.quiet_start.tzinfo is not None or self.quiet_end.tzinfo is not None):
            raise ValueError("Quiet hours use local clock times")
        for values in [self.enabled_modules,self.channels,self.quiet_days,*self.module_offsets.values()]:
            if len(values) != len(set(values)) or len(values)>8:
                raise ValueError("Use unique preferences and at most eight offsets")
        return self


class Action(Input):
    action: Literal["complete","skip","snooze","cancel","pause","resume","archive","restore","read","unread","retry"]
    until: datetime | None = None


class RuleOverride(Input):
    offsets: list[Offset] | None = Field(None,max_length=8)
    priority: Priority | None = None
    enabled: bool = True
    dismissed: bool = False

    @field_validator("offsets")
    @classmethod
    def unique_offsets(cls, value):
        if value is not None and len(value)!=len(set(value)):
            raise ValueError("Offsets must be unique")
        return value
