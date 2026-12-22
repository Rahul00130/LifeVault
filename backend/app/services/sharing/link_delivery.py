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

from app.services.sharing.link_authorization import (
    reserve_access,
)

PREVIEW_TYPES = {
    "image/png",
    "image/jpeg",
    "image/webp",
    "application/pdf",
}

class ExternalDelivery:

    def __init__(self, vault):
        self.vault = vault

    @property
    def allow_synthetic(self):
        return (
            self.vault.settings.app_env == "test"
            and self.vault.settings.vault_test_scanner
        )

    def finalize(
        self,
        token,
        password,
        action,
        link_id,
        version_id,
    ):
        with self.vault.sessions.begin() as db:
            return reserve_access(
                db,
                token,
                password,
                action,
                expected_link_id=link_id,
                expected_version_id=version_id,
                allow_synthetic=self.allow_synthetic,
            )

    def download(self, token, password=None):
        if not DOWNLOAD_SLOTS.acquire(blocking=False):
            raise AuthError(
                429, "vault_downloads_busy", 5
            )

        stack = ExitStack()
        stack.callback(DOWNLOAD_SLOTS.release)

        try:
            file, link_id, version_id, mime = stack.enter_context(
                self.vault.encrypted.open_external(
                    token,
                    password,
                    action="download",
                    allow_synthetic=self.allow_synthetic,
                )
            )

            size = self.finalize(
                token,
                password,
                "download",
                link_id,
                version_id,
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

    def preview(self, token, password=None, page=1):
        if not PREVIEW_SLOTS.acquire(blocking=False):
            raise AuthError(
                429, "vault_previews_busy", 5
            )

        try:
            with self.vault.encrypted.open_external(
                token,
                password,
                action="view",
                allow_synthetic=self.allow_synthetic,
            ) as result:

                source, link_id, version_id, mime = result

                if mime not in PREVIEW_TYPES:
                    raise AuthError(
                        415, "preview_unavailable"
                    )

                if (
                    page < 1
                    or page > 12
                    or page > self.vault.settings.ocr_max_pages
                    or (page != 1 and mime != "application/pdf")
                ):
                    raise AuthError(
                        404, "preview_page_unavailable"
                    )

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
                        415, "preview_unavailable"
                    ) from None

                self.finalize(
                    token,
                    password,
                    "view",
                    link_id,
                    version_id,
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
