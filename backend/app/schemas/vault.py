"""Validated payloads for owner-scoped vault operations."""
from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, UUID4, field_validator, model_validator


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, hide_input_in_errors=True)


class Mask(Payload):
    left: int = Field(strict=True, ge=0, lt=100)
    top: int = Field(strict=True, ge=0, lt=100)
    right: int = Field(strict=True, gt=0, le=100)
    bottom: int = Field(strict=True, gt=0, le=100)

    @model_validator(mode="after")
    def check_area(self):
        if self.left >= self.right or self.top >= self.bottom:
            raise ValueError("Empty mask")
        return self


class ReviewedPage(Payload):
    masks: list[Mask] = Field(max_length=32)
    reviewed: bool = Field(strict=True)


class RedactionPlan(Payload):
    pages: list[ReviewedPage] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def complete(self):
        if not all(page.reviewed for page in self.pages) or not any(page.masks for page in self.pages):
            raise ValueError("Review every page and apply at least one mask")
        return self


class Details(Payload):
    title: str = Field(min_length=1, max_length=180)
    category_id: UUID | None = None
    folder_id: UUID | None = None
    description: str = Field(default="", max_length=4000)
    issuer: str = Field(default="", max_length=180)
    document_date: date | None = None
    expires_on: date | None = None
    tags: list[UUID] = Field(default_factory=list, max_length=20)


class Upload(Details):
    upload_id: UUID4
    target_document_id: UUID | None = None
    duplicate: Literal["reject", "copy"] = "reject"
    note: str = Field(default="", max_length=1000)


class FolderInput(Payload):
    name: str = Field(min_length=1, max_length=120)
    parent_id: UUID | None = None


class NameInput(Payload):
    name: str = Field(min_length=1, max_length=80)


class Bulk(Payload):
    ids: list[UUID] = Field(min_length=1, max_length=25)
    action: Literal["move", "favourite", "unfavourite", "trash", "restore", "purge"]
    folder_id: UUID | None = None
    confirmed: bool = False

    @field_validator("ids")
    @classmethod
    def unique(cls, values):
        return list(dict.fromkeys(values))
