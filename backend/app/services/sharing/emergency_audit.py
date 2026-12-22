"""Final emergency access authorization and auditing."""

from app.services.auth.store import audit

from app.services.encryption.engine import AccessDenied

from app.services.sharing.emergency_authorization import (
    require_emergency_access,
)


def finalize_emergency_access(
    sessions,
    actor,
    request_id,
    document_id,
    version_id,
    action,
    expected_metadata,
    *,
    allow_synthetic=False,
):
    with sessions.begin() as db:
        grant, request, document, version = (
            require_emergency_access(
                db,
                actor,
                request_id,
                document_id,
                action,
                version_id=version_id,
                allow_synthetic=allow_synthetic,
                lock=True,
            )
        )

        actual_metadata = (
            version.storage_object_id,
            version.encryption_nonce,
            version.size_bytes,
            version.mime_type,
        )

        if actual_metadata != expected_metadata:
            raise AccessDenied(
                "Emergency document unavailable"
            )

        audit(
            db,
            actor.user_id,
            (
                "emergency_document_download"
                if action == "download"
                else "emergency_document_preview"
            ),
            "allowed",
        )

        db.flush()

        return version.size_bytes
