from app.api.v1.vault import services as vault_services
"""Authenticated emergency access management API."""

from typing import Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Query,
    Request,
    Response,
)

from app.api.v1.auth import (
    csrf_guard,
    ip,
    runtime,
)

from app.api.v1.vault import (
    PRIVATE,
    active_actor,
    error,
)

from app.schemas.sharing import (
    EmergencyGrantInput,
    EmergencyRequestInput,
    EmergencyReviewInput,
)

from app.services.encryption.engine import EncryptionError

from app.services.sharing.emergency import EmergencyAccess


router = APIRouter(
    prefix="/api/v1/sharing/emergency",
    tags=["Emergency Access"],
    dependencies=[Depends(csrf_guard)],
)


def service(
    request: Request,
    response: Response,
    rt=Depends(runtime),
    context=Depends(vault_services),
):
    response.headers.update(PRIVATE)

    actor, vault = context

    return EmergencyAccess(rt.db, actor, vault.keys, require_clean=not vault.settings.vault_test_scanner)


def limit_write(request, emergency, rt):
    rt.limits.consume(
        "emergency_access_write",
        ip(request),
        str(emergency.actor.user_id),
    )


@router.post(
    "/documents/{document_id}/grants",
    status_code=201,
)
def create_grant(
    document_id: UUID,
    data: EmergencyGrantInput,
    request: Request,
    emergency=Depends(service),
    rt=Depends(runtime),
):
    limit_write(request, emergency, rt)

    try:
        return emergency.create_grant(
            document_id=document_id,
            grantee_id=data.grantee_id,
            permission=data.permission,
            wait_seconds=data.wait_seconds,
            expires_hours=data.expires_hours,
            version_id=data.version_id,
        )

    except EncryptionError as exc:
        raise error(exc) from None


@router.get("/grants")
def list_grants(
    direction: Literal[
        "incoming", "outgoing"
    ] = "outgoing",
    offset: int = Query(0, ge=0, le=10000),
    limit: int = Query(50, ge=1, le=100),
    emergency=Depends(service),
):
    try:
        return {
            "items": emergency.list_grants(
                direction, offset, limit
            ),
            "offset": offset,
            "limit": limit,
        }

    except EncryptionError as exc:
        raise error(exc) from None


@router.delete(
    "/documents/{document_id}/grants/{grant_id}"
)
def revoke_grant(
    document_id: UUID,
    grant_id: UUID,
    request: Request,
    emergency=Depends(service),
    rt=Depends(runtime),
):
    limit_write(request, emergency, rt)

    try:
        return emergency.revoke_grant(
            document_id, grant_id
        )

    except EncryptionError as exc:
        raise error(exc) from None


@router.post("/requests", status_code=201)
def create_request(
    data: EmergencyRequestInput,
    request: Request,
    emergency=Depends(service),
    rt=Depends(runtime),
):
    limit_write(request, emergency, rt)

    try:
        return emergency.create_request(
            data.grant_id
        )

    except EncryptionError as exc:
        raise error(exc) from None


@router.get("/requests")
def list_requests(
    direction: Literal[
        "received", "submitted"
    ] = "received",
    offset: int = Query(0, ge=0, le=10000),
    limit: int = Query(50, ge=1, le=100),
    emergency=Depends(service),
):
    try:
        return {
            "items": emergency.list_requests(
                direction, offset, limit
            ),
            "offset": offset,
            "limit": limit,
        }

    except EncryptionError as exc:
        raise error(exc) from None


@router.post("/requests/{request_id}/review")
def review_request(
    request_id: UUID,
    data: EmergencyReviewInput,
    request: Request,
    emergency=Depends(service),
    rt=Depends(runtime),
):
    limit_write(request, emergency, rt)

    try:
        return emergency.review_request(
            request_id,
            data.decision,
        )

    except EncryptionError as exc:
        raise error(exc) from None


@router.delete("/requests/{request_id}")
def revoke_request(
    request_id: UUID,
    request: Request,
    emergency=Depends(service),
    rt=Depends(runtime),
):
    limit_write(request, emergency, rt)

    try:
        return emergency.revoke_request(
            request_id
        )

    except EncryptionError as exc:
        raise error(exc) from None




from app.services.sharing.emergency_delivery import (
    EmergencyDelivery,
)

@router.get(
    "/requests/{request_id}/documents/{document_id}"
    "/versions/{version_id}/preview"
)
def emergency_preview(
    request_id: UUID,
    document_id: UUID,
    version_id: UUID,
    request: Request,
    page: int = Query(1, ge=1, le=12),
    context=Depends(vault_services),
    rt=Depends(runtime),
):
    actor, vault = context

    rt.limits.consume(
        "emergency_document_preview",
        ip(request),
        str(actor.user_id),
    )

    return EmergencyDelivery(
        actor, vault
    ).preview(
        request_id,
        document_id,
        version_id,
        page,
    )

@router.get(
    "/requests/{request_id}/documents/{document_id}"
    "/versions/{version_id}/download"
)
def emergency_download(
    request_id: UUID,
    document_id: UUID,
    version_id: UUID,
    request: Request,
    context=Depends(vault_services),
    rt=Depends(runtime),
):
    actor, vault = context

    rt.limits.consume(
        "emergency_document_download",
        ip(request),
        str(actor.user_id),
    )

    return EmergencyDelivery(
        actor, vault
    ).download(
        request_id,
        document_id,
        version_id,
    )
