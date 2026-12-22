from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from app.models.sharing import SharedLink

from app.api.v1.auth import runtime, ip
from app.services.auth.store import AuthError

from app.schemas.sharing import ExternalAccessInput

from app.services.documents.vault import Vault
from app.services.encryption.documents import EncryptedDocuments
from app.services.encryption.keys import WindowsKeys
from app.services.encryption.storage import EncryptedStore

from app.services.sharing.link_delivery import ExternalDelivery
from app.services.sharing.links import token_digest

router = APIRouter(
    prefix="/api/v1/public/sharing",
    tags=["Public secure sharing"],
)

def authorize_request(request, rt, data):
    settings = request.app.state.settings
    if not settings.public_links_available:
        raise AuthError(404, "shared_document_unavailable")
    if request.headers.get("Origin") != rt.config.web_origin:
        raise AuthError(403, "origin_not_allowed")

    if request.query_params:
        raise AuthError(400, "query_parameters_not_allowed")

    network = ip(request)

    rt.limits.bump(
        "public_sharing",
        "network",
        network,
        30,
        60,
    )

    subject = token_digest(data.token).hex()

    rt.limits.bump(
        "public_sharing",
        "link",
        subject,
        10,
        60,
    )
    if settings.app_env != "test":
        # Never expose an old passwordless link after a change of deployment policy.
        with rt.db() as db:
            if not data.password or not db.scalar(select(SharedLink.id).where(
                SharedLink.token_digest == token_digest(data.token),
                SharedLink.access_password_hash.is_not(None),
                SharedLink.version_id.is_not(None),
            )):
                raise AuthError(404, "shared_document_unavailable")

def delivery(request, rt):
    settings = request.app.state.settings

    if not settings.public_links_available:
        raise AuthError(503, "public_sharing_disabled")

    if settings.document_key_root is None:
        raise AuthError(503, "vault_keys_unavailable")

    keys = WindowsKeys(settings.document_key_root)

    store = EncryptedStore(settings.local_storage_root)

    encrypted = EncryptedDocuments(
        rt.db,
        keys,
        store,
    )

    vault = Vault(
        rt.engine,
        rt.db,
        encrypted,
        keys,
        settings,
    )

    return ExternalDelivery(vault)

@router.post("/preview")
def public_preview(
    data: ExternalAccessInput,
    request: Request,
    rt=Depends(runtime),
):
    authorize_request(request, rt, data)

    service = delivery(request, rt)

    return service.preview(
        token=data.token,
        password=data.password,
        page=data.page,
    )

@router.post("/download")
def public_download(
    data: ExternalAccessInput,
    request: Request,
    rt=Depends(runtime),
):
    authorize_request(request, rt, data)

    service = delivery(request, rt)

    return service.download(
        token=data.token,
        password=data.password,
    )
