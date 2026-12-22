
"""Authorized delivery of explicitly shared document versions."""

from contextlib import ExitStack
import subprocess

from fastapi import Response
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1.vault import (
    PRIVATE,
    DOWNLOAD_SLOTS,
    PREVIEW_SLOTS,
    PrivateDownload,
    error,
)

from app.services.auth.store import AuthError
from app.services.documents.upload import image_preview
from app.services.documents.pdf import process_pdf
from app.services.encryption.engine import EncryptionError
from app.services.sharing.authorization import require_grant
from app.services.sharing.access_audit import record_grant_access

PREVIEW_TYPES = {
    "image/png",
    "image/jpeg",
    "image/webp",
    "application/pdf",
}

class SharedDelivery:

    def __init__(self, actor, vault):
        self.actor = actor
        self.vault = vault

    @property
    def allow_synthetic(self):
        return (
            self.vault.settings.app_env == "test"
            and self.vault.settings.vault_test_scanner
        )

    def authorize(
        self,
        db,
        grant_id,
        document_id,
        version_id,
        action,
        *,
        lock=False,
    ):
        return require_grant(
            db,
            self.actor,
            grant_id,
            document_id,
            action,
            version_id=version_id,
            allow_synthetic=self.allow_synthetic,
            lock=lock,
        )

    def finalize(
        self,
        grant_id,
        document_id,
        version_id,
        action,
    ):
        with self.vault.sessions.begin() as db:
            grant, document, version = self.authorize(
                db,
                grant_id,
                document_id,
                version_id,
                action,
                lock=True,
            )

            record_grant_access(
                db,
                self.actor,
                grant,
                action,
                "granted",
            )

            return version.size_bytes

    def download(
        self,
        grant_id,
        document_id,
        version_id,
    ):
        if not DOWNLOAD_SLOTS.acquire(blocking=False):
            raise AuthError(
                429,
                "vault_downloads_busy",
                5,
            )

        stack = ExitStack()
        stack.callback(DOWNLOAD_SLOTS.release)

        try:
            file = stack.enter_context(
                self.vault.encrypted.open_shared(
                    self.actor,
                    grant_id,
                    document_id,
                    version_id,
                    action="download",
                    allow_synthetic=self.allow_synthetic,
                )
            )

            size = self.finalize(
                grant_id,
                document_id,
                version_id,
                "download",
            )

            return PrivateDownload(
                file,
                stack,
                {
                    **PRIVATE,
                    "Content-Length": str(size),
                    "Content-Disposition":
                        'attachment; filename="shared-document.bin"',
                },
            )

        except (
            EncryptionError,
            OSError,
            SQLAlchemyError,
        ) as exc:
            stack.close()
            raise error(exc) from None

        except BaseException:
            stack.close()
            raise

    def preview(
        self,
        grant_id,
        document_id,
        version_id,
        page=1,
    ):
        if not PREVIEW_SLOTS.acquire(blocking=False):
            raise AuthError(
                429,
                "vault_previews_busy",
                5,
            )

        try:
            with self.vault.sessions() as db:
                grant, document, version = self.authorize(
                    db,
                    grant_id,
                    document_id,
                    version_id,
                    "view",
                )

                mime = version.mime_type

            if mime not in PREVIEW_TYPES:
                raise AuthError(
                    415,
                    "preview_unavailable",
                )

            if (
                page < 1
                or page > 12
                or page > self.vault.settings.ocr_max_pages
                or (page != 1 and mime != "application/pdf")
            ):
                raise AuthError(
                    404,
                    "preview_page_unavailable",
                )

            with self.vault.encrypted.open_shared(
                self.actor,
                grant_id,
                document_id,
                version_id,
                action="view",
                allow_synthetic=self.allow_synthetic,
            ) as source:

                try:
                    if mime == "application/pdf":
                        pixels = process_pdf(
                            source,
                            "preview",
                            page - 1,
                        )
                    else:
                        pixels = image_preview(source)

                except (
                    ValueError,
                    OSError,
                    subprocess.TimeoutExpired,
                ):
                    raise AuthError(
                        415,
                        "preview_unavailable",
                    ) from None

                self.finalize(
                    grant_id,
                    document_id,
                    version_id,
                    "view",
                )

                return Response(
                    pixels,
                    media_type="image/png",
                    headers=PRIVATE,
                )

        except (
            EncryptionError,
            OSError,
            SQLAlchemyError,
        ) as exc:
            raise error(exc) from None

        finally:
            PREVIEW_SLOTS.release()
