from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from app.core.emergency_policy import MIN_WAIT_SECONDS


class DocumentGrantInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient_id: UUID
    version_id: UUID | None = None
    permission: Literal["view", "download"] = "view"
    expires_hours: int | None = Field(
        default=None,
        ge=1,
        le=8760,
        strict=True,
    )


class SharedLinkInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: UUID | None = None

    permission: Literal["view", "download"] = "view"
    expires_hours: int = Field(
        default=24,
        ge=1,
        le=720,
        strict=True,
    )
    password: str | None = Field(
        default=None,
        min_length=12,
        max_length=128,
        repr=False,
    )
    max_access_count: int | None = Field(
        default=None,
        ge=1,
        le=1000,
        strict=True,
    )


class ExternalAccessInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(
        min_length=43,
        max_length=43,
        pattern=r"^[A-Za-z0-9_-]{43}$",
        repr=False,
    )

    password: str | None = Field(
        default=None,
        max_length=128,
        repr=False,
    )

    page: int = Field(
        default=1,
        ge=1,
        le=12,
        strict=True,
    )


class EmergencyGrantInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    grantee_id: UUID
    version_id: UUID | None = None

    permission: Literal["view", "download"] = "view"

    wait_seconds: int = Field(
        default=86400,
        ge=MIN_WAIT_SECONDS,
        le=604800,
        strict=True,
    )

    expires_hours: int = Field(
        default=720,
        ge=1,
        le=8760,
        strict=True,
    )

class EmergencyRequestInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    grant_id: UUID

class EmergencyReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "deny"]
