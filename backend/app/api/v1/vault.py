"""Authenticated HTTP boundary for encrypted documents."""
from contextlib import ExitStack
from threading import BoundedSemaphore, Lock
import subprocess
from datetime import date
from typing import Literal
from urllib.parse import quote
from uuid import UUID
from pydantic import UUID4

import anyio
from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import ValidationError

from app.api.v1.auth import csrf_guard, current, ip, runtime
from app.schemas.vault import Bulk, Details, FolderInput, NameInput, RedactionPlan, Upload
from app.services.auth.store import AuthError
from app.services.documents.upload import ClamAV, SyntheticScanner, image_preview, receive
from app.services.documents.vault import Vault
from app.services.documents.insights import sensitive_counts
from app.services.documents.pdf import process_pdf, redact_pdf
from app.services.documents.activation import upload_status
from app.services.encryption.documents import Actor, EncryptedDocuments
from app.services.encryption.engine import AccessDenied, EncryptionError
from app.services.encryption.keys import WindowsKeys
from app.services.encryption.storage import EncryptedStore

router = APIRouter(prefix="/api/v1/vault", tags=["Document vault"], dependencies=[Depends(csrf_guard)])
PRIVATE = {"Cache-Control": "no-store, private", "X-Content-Type-Options": "nosniff",
           "Content-Security-Policy": "default-src 'none'; sandbox", "Referrer-Policy": "no-referrer"}

PREVIEW_SLOTS = BoundedSemaphore(2)
DOWNLOAD_SLOTS = BoundedSemaphore(4)
UPLOAD_STATES: dict[tuple[UUID, UUID], str] = {}
UPLOAD_STATE_LOCK = Lock()


def active_actor(request, rt):
    with rt.db() as db:
        user, session = current(request, db, rt)
        return Actor(user.id, session.id)


def services(request: Request, rt=Depends(runtime)):
    actor = active_actor(request, rt)
    settings = request.app.state.settings
    if settings.document_key_root is None:
        raise AuthError(503, "vault_keys_unavailable")
    keys = WindowsKeys(settings.document_key_root)
    store = EncryptedStore(settings.local_storage_root)
    return actor, Vault(rt.engine, rt.db, EncryptedDocuments(rt.db, keys, store), keys, settings)


def error(exc):
    if isinstance(exc, AccessDenied):
        return AuthError(404, "vault_item_unavailable")
    if isinstance(exc, EncryptionError):
        return AuthError(503, "vault_integrity_unavailable")
    return AuthError(503, "vault_storage_unavailable")


@router.get("/catalog")
def catalog(context=Depends(services)):
    actor, vault = context
    return vault.catalog(actor)


@router.get("/statistics")
def statistics(context=Depends(services)):
    actor, vault = context
    return vault.statistics(actor)


@router.get("/documents")
def documents(
    view: Literal["all", "trash", "favourites", "recent"] = "all",
    sort: Literal["newest", "oldest", "name", "size", "modified"] = "newest",
    search: str = Query("", max_length=180), page: int = Query(1, ge=1, le=500),
    folder: UUID | None = None, category: UUID | None = None, tag: UUID | None = None,
    mime: str | None = Query(None, max_length=160), favourite: bool = False,
    uploaded_from: date | None = None, uploaded_to: date | None = None,
    document_from: date | None = None, document_to: date | None = None,
    expiry_from: date | None = None, expiry_to: date | None = None,
    context=Depends(services),
):
    actor, vault = context
    try:
        return vault.library(actor, view=view, sort=sort, search=search, page=page, folder=folder,
            category=category, tag=tag, mime=mime, favourite=favourite, uploaded_from=uploaded_from,
            uploaded_to=uploaded_to, document_from=document_from, document_to=document_to,
            expiry_from=expiry_from, expiry_to=expiry_to)
    except EncryptionError as exc:
        raise error(exc) from None


@router.post("/uploads", status_code=201)
async def upload(request: Request, context=Depends(services), rt=Depends(runtime)):
    actor, vault = context
    settings = vault.settings
    status = await anyio.to_thread.run_sync(upload_status, settings, vault.keys)
    if status == "recovery_pending":
        raise AuthError(503, "vault_recovery_required")
    if status == "scanner_unavailable":
        raise AuthError(503, "scanner_unavailable")
    if status == "temporarily_unavailable":
        raise AuthError(503, "vault_upload_disabled")
    scanner = (SyntheticScanner() if status == "synthetic_ready" else
               ClamAV(settings.vault_clamav_executable, settings.vault_clamav_database))
    if settings.local_mode == "demo":
        from app.services.documents.demo import DemoAdmission
        scanner = DemoAdmission()
    await anyio.to_thread.run_sync(rt.limits.consume, "vault_upload", ip(request), str(actor.user_id))
    try:
        async with receive(request, vault.encrypted.store.incoming, settings.vault_max_file_bytes) as received:
            try:
                data = Upload.model_validate_json(received.metadata)
            except ValidationError:
                raise AuthError(422, "invalid_upload_metadata") from None
            key = actor.user_id, data.upload_id
            with UPLOAD_STATE_LOCK:
                if key in UPLOAD_STATES:
                    raise AuthError(409, "vault_change_in_progress")
                UPLOAD_STATES[key] = "received"

            def observe(stage: str):
                with UPLOAD_STATE_LOCK:
                    UPLOAD_STATES[key] = stage

            try:
                return await anyio.to_thread.run_sync(vault.accept, actor, received, data, scanner, observe)
            finally:
                with UPLOAD_STATE_LOCK:
                    UPLOAD_STATES.pop(key, None)
    except (EncryptionError, OSError) as exc:
        raise error(exc) from None


@router.get("/uploads/{upload_id}/status")
def status_of_upload(upload_id: UUID4, request: Request, rt=Depends(runtime)):
    actor = active_actor(request, rt)
    with UPLOAD_STATE_LOCK:
        return {"stage": UPLOAD_STATES.get((actor.user_id, upload_id))}


@router.get("/documents/{document_id}")
def detail(document_id: UUID, context=Depends(services)):
    actor, vault = context
    try:
        return vault.detail(actor, document_id)
    except EncryptionError as exc:
        raise error(exc) from None


@router.patch("/documents/{document_id}", status_code=204)
def edit(document_id: UUID, data: Details, context=Depends(services)):
    actor, vault = context
    try:
        vault.edit(actor, document_id, data)
    except EncryptionError as exc:
        raise error(exc) from None


@router.post("/bulk")
def bulk(data: Bulk, context=Depends(services)):
    actor, vault = context
    result = []
    for identifier in data.ids:
        try:
            status = vault.step(actor, identifier, data.action, folder=data.folder_id, confirmed=data.confirmed)
            result.append({"id": identifier, "ok": True, **status})
        except AuthError as exc:
            result.append({"id": identifier, "ok": False, "error": exc.code})
    return {"results": result}


@router.post("/folders", status_code=201)
def create_folder(data: FolderInput, context=Depends(services)):
    actor, vault = context
    return {"id": vault.folder(actor, data)}


@router.patch("/folders/{identifier}")
def change_folder(identifier: UUID, data: FolderInput, context=Depends(services)):
    actor, vault = context
    return {"id": vault.folder(actor, data, identifier)}


@router.delete("/folders/{identifier}", status_code=204)
def delete_folder(identifier: UUID, context=Depends(services)):
    actor, vault = context
    vault.folder(actor, identifier=identifier)


@router.post("/tags", status_code=201)
def create_tag(data: NameInput, context=Depends(services)):
    actor, vault = context
    return {"id": vault.tag(actor, data)}


@router.patch("/tags/{identifier}")
def change_tag(identifier: UUID, data: NameInput, context=Depends(services)):
    actor, vault = context
    return {"id": vault.tag(actor, data, identifier)}


@router.delete("/tags/{identifier}", status_code=204)
def delete_tag(identifier: UUID, context=Depends(services)):
    actor, vault = context
    vault.tag(actor, identifier=identifier)


class PrivateDownload(StreamingResponse):
    def __init__(self, file, stack, headers):
        self.stack = stack
        super().__init__(iter(lambda: file.read(256 * 1024), b""), headers=headers, media_type="application/octet-stream")

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            with anyio.CancelScope(shield=True):
                await anyio.to_thread.run_sync(self.stack.close)


def require_scan(vault, version):
    if version["scan_status"] == "clean" or (version["scan_status"] == "synthetic" and vault.settings.vault_test_scanner):
        return
    raise AuthError(409, "document_scan_required")


@router.get("/documents/{document_id}/versions/{version_id}/download")
def download(document_id: UUID, version_id: UUID, context=Depends(services)):
    actor, vault = context
    if not DOWNLOAD_SLOTS.acquire(blocking=False):
        raise AuthError(429, "vault_downloads_busy", 5)
    stack = ExitStack()
    stack.callback(DOWNLOAD_SLOTS.release)
    try:
        version = vault.get_version(actor, document_id, version_id)
        require_scan(vault, version)
        file = stack.enter_context(vault.encrypted.open(actor, document_id, version_id))
        with vault.sessions.begin() as db:
            vault.event(db, actor, document_id, "document_downloaded")
        return PrivateDownload(file, stack, {**PRIVATE, "Content-Length": str(version["size"]),
            "Content-Disposition": "attachment; filename*=UTF-8''" + quote(version["filename"], safe="")})
    except (EncryptionError, OSError) as exc:
        stack.close()
        raise error(exc) from None
    except BaseException:
        stack.close()
        raise


@router.post("/documents/{document_id}/category-suggestion/{code}")
def apply_category(document_id: UUID, code: Literal["invoice", "insurance", "warranty", "identity",
                                                    "medical", "finance", "education"], context=Depends(services)):
    actor, vault = context
    return vault.apply_category(actor, document_id, code)


@router.get("/documents/{document_id}/versions/{version_id}/sensitive-text")
def sensitive_text(document_id: UUID, version_id: UUID, context=Depends(services)):
    actor, vault = context
    version = vault.get_version(actor, document_id, version_id)
    require_scan(vault, version)
    if version["mime"] != "text/plain":
        raise AuthError(415, "text_required")
    if not PREVIEW_SLOTS.acquire(blocking=False):
        raise AuthError(429, "vault_previews_busy", 5)
    try:
        with vault.encrypted.open(actor, document_id, version_id) as source:
            content = source.read(1024 * 1024 + 1)
        return {"partial": len(content) > 1024 * 1024,
                "findings": sensitive_counts(content[:1024 * 1024].decode("utf-8-sig", errors="replace"))}
    except EncryptionError as exc:
        raise error(exc) from None
    finally:
        PREVIEW_SLOTS.release()


@router.get("/documents/{document_id}/versions/{version_id}/preview")
def preview(document_id: UUID, version_id: UUID, page: int = Query(1, ge=1, le=12), context=Depends(services)):
    actor, vault = context
    version = vault.get_version(actor, document_id, version_id)
    require_scan(vault, version)
    if version["mime"] not in {"image/png", "image/jpeg", "image/webp", "application/pdf"}:
        raise AuthError(415, "preview_unavailable")
    if page > vault.settings.ocr_max_pages or (page != 1 and version["mime"] != "application/pdf"):
        raise AuthError(404, "preview_page_unavailable")
    if not PREVIEW_SLOTS.acquire(blocking=False):
        raise AuthError(429, "vault_previews_busy", 5)
    try:
        with vault.encrypted.open(actor, document_id, version_id) as source:
            try:
                pixels = process_pdf(source, "preview", page - 1) if version["mime"] == "application/pdf" else image_preview(source)
            except (ValueError, OSError, subprocess.TimeoutExpired):
                raise AuthError(415, "preview_unavailable") from None
            return Response(pixels, media_type="image/png", headers=PRIVATE)
    except (EncryptionError, OSError) as exc:
        raise error(exc) from None
    finally:
        PREVIEW_SLOTS.release()


def redaction_response(context, document_id, version_id, *, page=None, plan=None):
    actor, vault = context
    version = vault.get_version(actor, document_id, version_id)
    require_scan(vault, version)
    if version["mime"] != "application/pdf":
        raise AuthError(415, "pdf_required")
    if not PREVIEW_SLOTS.acquire(blocking=False):
        raise AuthError(429, "vault_previews_busy", 5)
    try:
        with vault.encrypted.open(actor, document_id, version_id) as source:
            if plan is None:
                if page is None:
                    return Response(process_pdf(source, "page-count"), media_type="application/json", headers=PRIVATE)
                return Response(process_pdf(source, "preview", page - 1), media_type="image/png", headers=PRIVATE)
            data = redact_pdf(source, plan)
        require_scan(vault, vault.get_version(actor, document_id, version_id))
        with vault.sessions.begin() as db:
            vault.event(db, actor, document_id, "document_redacted_export")
        return Response(data, media_type="application/pdf", headers={
            **PRIVATE, "Content-Disposition": 'attachment; filename="redacted.pdf"',
        })
    except EncryptionError as exc:
        raise error(exc) from None
    except (ValueError, OSError, subprocess.TimeoutExpired):
        raise AuthError(422, "redaction_unavailable") from None
    finally:
        PREVIEW_SLOTS.release()


@router.get("/documents/{document_id}/versions/{version_id}/redaction")
def redaction_preview(document_id: UUID, version_id: UUID, page: int | None = Query(None, ge=1, le=100),
                      context=Depends(services)):
    return redaction_response(context, document_id, version_id, page=page)


@router.post("/documents/{document_id}/versions/{version_id}/redaction")
def redaction_export(document_id: UUID, version_id: UUID, plan: RedactionPlan, context=Depends(services)):
    return redaction_response(context, document_id, version_id, plan=plan)


@router.post("/documents/{document_id}/versions/{version_id}/restore", status_code=201)
def restore_version(document_id: UUID, version_id: UUID, upload_id: UUID4, context=Depends(services)):
    actor, vault = context
    version = vault.get_version(actor, document_id, version_id)
    require_scan(vault, version)
    try:
        with vault.encrypted.open(actor, document_id, version_id) as source:
            data = Upload(title="Historical version", upload_id=upload_id, target_document_id=document_id,
                          duplicate="copy", note="Restored from version " + str(version["number"]))
            return vault.add_version(actor, source, version["size"], version["filename"], version["mime"], data,
                                     scan_status=version["scan_status"], verified_restore=True)
    except (EncryptionError, OSError) as exc:
        raise error(exc) from None
