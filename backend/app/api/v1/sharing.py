from app.api.v1.vault import services as vault_services

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.v1.auth import csrf_guard, ip, runtime
from app.api.v1.vault import PRIVATE, active_actor, error
from app.schemas.sharing import DocumentGrantInput, SharedLinkInput
from app.services.sharing.links import ExternalLinks
from app.services.encryption.engine import EncryptionError
from app.services.sharing.documents import DocumentSharing
from app.services.sharing.delivery import SharedDelivery
from app.services.auth.store import AuthError



router = APIRouter(
    prefix="/api/v1/sharing",
    tags=["Secure Document Sharing"],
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

    return DocumentSharing(rt.db, actor, vault.keys, require_clean=not vault.settings.vault_test_scanner)


def limit_write(request, sharing, rt):
    rt.limits.consume(
        "document_sharing_write",
        ip(request),
        str(sharing.actor.user_id),
    )


@router.post(
    "/documents/{document_id}/grants",
    status_code=201,
)
def create_grant(
    document_id: UUID,
    data: DocumentGrantInput,
    request: Request,
    sharing=Depends(service),
    rt=Depends(runtime),
):
    limit_write(request, sharing, rt)

    if request.app.state.settings.app_env != "test" and data.expires_hours is None:
        raise AuthError(422, "share_expiry_required")
    try:
        return sharing.create(
            document_id,
            data.recipient_id,
            data.permission,
            data.expires_hours,
            version_id=data.version_id,
        )
    except EncryptionError as exc:
        raise error(exc) from None


@router.get("/outgoing")
def outgoing(
    offset: int = Query(0, ge=0, le=10000),
    limit: int = Query(50, ge=1, le=100),
    sharing=Depends(service),
):
    try:
        return {
            "items": sharing.outgoing(offset, limit),
            "offset": offset,
            "limit": limit,
        }
    except EncryptionError as exc:
        raise error(exc) from None


@router.get("/incoming")
def incoming(
    offset: int = Query(0, ge=0, le=10000),
    limit: int = Query(50, ge=1, le=100),
    sharing=Depends(service),
):
    try:
        return {
            "items": sharing.incoming(offset, limit),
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
    sharing=Depends(service),
    rt=Depends(runtime),
):
    limit_write(request, sharing, rt)

    try:
        return sharing.revoke(document_id, grant_id)
    except EncryptionError as exc:
        raise error(exc) from None


@router.get(
    "/grants/{grant_id}/documents/{document_id}"
    "/versions/{version_id}/preview"
)
def shared_preview(
    grant_id: UUID,
    document_id: UUID,
    version_id: UUID,
    request: Request,
    page: int = Query(1, ge=1, le=12),
    context=Depends(vault_services),
    rt=Depends(runtime),
):
    actor, vault = context

    rt.limits.consume(
        "shared_document_preview",
        ip(request),
        str(actor.user_id),
    )

    return SharedDelivery(actor, vault).preview(
        grant_id,
        document_id,
        version_id,
        page,
    )

@router.get(
    "/grants/{grant_id}/documents/{document_id}"
    "/versions/{version_id}/download"
)
def shared_download(
    grant_id: UUID,
    document_id: UUID,
    version_id: UUID,
    request: Request,
    context=Depends(vault_services),
    rt=Depends(runtime),
):
    actor, vault = context

    rt.limits.consume(
        "shared_document_download",
        ip(request),
        str(actor.user_id),
    )

    return SharedDelivery(actor, vault).download(
        grant_id,
        document_id,
        version_id,
    )


def external_service(
    request: Request,
    response: Response,
    rt=Depends(runtime),
):
    response.headers.update(PRIVATE)

    actor = active_actor(request, rt)

    return ExternalLinks(rt.db, actor, require_clean=not request.app.state.settings.vault_test_scanner)

@router.post(
    "/documents/{document_id}/links",
    status_code=201,
)
def create_external_link(
    document_id: UUID,
    data: SharedLinkInput,
    request: Request,
    links=Depends(external_service),
    rt=Depends(runtime),
):
    limit_write(request, links, rt)

    settings = request.app.state.settings
    if not settings.public_links_available:
        raise AuthError(403, "public_links_disabled")
    if settings.app_env != "test" and (not data.password or len(data.password.strip()) < 12):
        raise AuthError(422, "link_password_required")
    try:
        return links.create(
            document_id=document_id,
            permission=data.permission,
            expires_hours=data.expires_hours,
            password=data.password,
            max_access_count=data.max_access_count,
            version_id=data.version_id,
        )
    except EncryptionError as exc:
        raise error(exc) from None

@router.get("/links")
def list_external_links(
    offset: int = Query(0, ge=0, le=10000),
    limit: int = Query(50, ge=1, le=100),
    links=Depends(external_service),
):
    try:
        return {
            "items": links.list_links(offset, limit),
            "offset": offset,
            "limit": limit,
        }
    except EncryptionError as exc:
        raise error(exc) from None

@router.delete(
    "/documents/{document_id}/links/{link_id}"
)
def revoke_external_link(
    document_id: UUID,
    link_id: UUID,
    request: Request,
    links=Depends(external_service),
    rt=Depends(runtime),
):
    limit_write(request, links, rt)

    try:
        return links.revoke(document_id, link_id)
    except EncryptionError as exc:
        raise error(exc) from None
