"""Versioned, verified OCR handoff for future record services."""
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ConfirmedField(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=40)
    value: str = Field(min_length=1, max_length=240)
    page: int = Field(ge=1, le=12)
    evidence: str = Field(max_length=300)
    method: Literal["label_rule"]


class VerifiedHandoff(BaseModel):
    """Future asset, warranty, service, insurance, bill and reminder services consume this."""
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    document_id: UUID
    version_id: UUID
    job_id: UUID
    result_id: UUID
    classification: str = Field(min_length=1, max_length=32)
    fields: list[ConfirmedField] = Field(max_length=48)
