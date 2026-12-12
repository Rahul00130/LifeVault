"""Private OCR routes share the vault's verified session and CSRF boundary."""
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.api.v1.auth import csrf_guard, ip, runtime
from app.api.v1.vault import PRIVATE, error, services
from app.services.encryption.engine import EncryptionError
from app.services.ocr.jobs import Jobs
from app.services.ocr.provider import OCRFailure

router = APIRouter(prefix="/api/v1/vault/ocr", tags=["Document OCR"], dependencies=[Depends(csrf_guard)])


class Create(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    version_id: UUID
    language: Literal["eng", "hin", "eng+hin"] = "eng"


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    decision: Literal["verified", "rejected"]
    classification: str | None = Field(default=None, max_length=32)
    fields: dict[Annotated[str, StringConstraints(max_length=40)],
                 Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]] = Field(
                     default_factory=dict, max_length=48,
                 )
    line_items: dict[Annotated[int, Field(ge=0, lt=30)], dict[
        Literal["description", "quantity", "unit_price", "discount", "tax", "line_total"],
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)],
    ]] = Field(default_factory=dict, max_length=30)


def job_service(response: Response, context=Depends(services)):
    response.headers.update(PRIVATE)
    actor, vault = context
    return actor, Jobs(vault)


def limit_write(request: Request, rt=Depends(runtime), context=Depends(job_service)):
    actor, _ = context
    rt.limits.consume("ocr_write", ip(request), str(actor.user_id))
    return context


@router.get("/providers")
def providers(context=Depends(job_service)):
    _, jobs = context
    try:
        languages = jobs.provider.languages()
    except OCRFailure:
        languages = []
    return {"native_pdf": True, "tesseract": bool(languages), "languages": languages,
            "max_pages": jobs.settings.ocr_max_pages}


@router.post("/jobs", status_code=202)
def create(data: Create, context=Depends(limit_write)):
    actor, jobs = context
    return jobs.create(actor, data.version_id, data.language)


@router.get("/jobs")
def list_jobs(version_id: UUID | None = None, offset: int = Query(0, ge=0, le=1000), context=Depends(job_service)):
    actor, jobs = context
    return jobs.list(actor, version_id, offset)


@router.get("/stats")
def statistics(context=Depends(job_service)):
    actor, jobs = context
    return jobs.statistics(actor)


@router.get("/jobs/{job_id}")
def get(job_id: UUID, context=Depends(job_service)):
    actor, jobs = context
    try:
        return jobs.get(actor, job_id)
    except (EncryptionError, OSError) as exc:
        raise error(exc) from None


@router.post("/jobs/{job_id}/review")
def review(job_id: UUID, data: Review, context=Depends(limit_write)):
    actor, jobs = context
    try:
        return jobs.review(actor, job_id, data)
    except (EncryptionError, OSError) as exc:
        raise error(exc) from None


@router.get("/jobs/{job_id}/corrections")
def history(job_id: UUID, context=Depends(job_service)):
    actor, jobs = context
    try:
        return jobs.history(actor, job_id)
    except (EncryptionError, OSError) as exc:
        raise error(exc) from None


@router.post("/jobs/{job_id}/reprocess", status_code=202)
def reprocess(job_id: UUID, language: Literal["eng", "hin", "eng+hin"] = "eng", context=Depends(limit_write)):
    actor, jobs = context
    return jobs.create(actor, None, language, previous=job_id)


@router.post("/jobs/{job_id}/{action}")
def change(job_id: UUID, action: Literal["cancel", "retry"], context=Depends(limit_write)):
    actor, jobs = context
    return jobs.change(actor, job_id, action)
