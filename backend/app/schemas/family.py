from pydantic import BaseModel, ConfigDict, Field


class FamilyInput(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    name: str = Field(min_length=1, max_length=100)

from typing import Literal

class FamilyInviteInput(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    email: str = Field(min_length=5, max_length=254)
    expires_hours: int = Field(default=48, ge=1, le=168)

class FamilyAcceptInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(
        min_length=43,
        max_length=43,
        pattern=r"^[A-Za-z0-9_-]+$",
    )

class FamilyRoleInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["manager", "member"]

from uuid import UUID


class FamilyProfileInput(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    display_name: str = Field(
        min_length=1,
        max_length=100,
    )


class FamilyProfileLinkInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    linked_user_id: UUID


class FamilyProfileConsentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consent: bool


class FamilyPermissionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    grantee_user_id: UUID

    scope: Literal[
        "view_profile",
        "manage_profile",
    ]

    expires_hours: int | None = Field(
        default=None,
        ge=1,
        le=8760,
    )
