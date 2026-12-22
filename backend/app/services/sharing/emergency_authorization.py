"""Authorization primitives for emergency document access."""

from sqlalchemy import select
from app.core.emergency_policy import valid_window

from app.models.documents import Document, DocumentVersion
from app.models.identity import User
from app.models.operations import (
    EmergencyAccessGrant,
    EmergencyAccessRequest,
)
from app.services.encryption.documents import (
    authenticate,
    utcnow,
)
from app.services.encryption.engine import AccessDenied

def deny():
    raise AccessDenied("Emergency document unavailable")

def require_emergency_access(
    db,
    actor,
    request_id,
    document_id,
    action,
    *,
    version_id,
    allow_synthetic=False,
    lock=False,
):
    if action not in {"view", "download"}:
        deny()

    authenticate(db, actor)

    candidate = db.execute(
        select(
            EmergencyAccessGrant.owner_id,
            EmergencyAccessGrant.id,
        )
        .join(
            EmergencyAccessRequest,
            EmergencyAccessRequest.grant_id ==
            EmergencyAccessGrant.id,
        )
        .where(
            EmergencyAccessRequest.id == request_id,
            EmergencyAccessRequest.requester_id == actor.user_id,
            EmergencyAccessRequest.owner_id ==
            EmergencyAccessGrant.owner_id,
            EmergencyAccessGrant.grantee_id == actor.user_id,
            EmergencyAccessGrant.document_id == document_id,
        )
    ).one_or_none()

    if candidate is None:
        deny()

    owner_id, grant_id = candidate

    document_query = select(Document).where(
        Document.id == document_id,
        Document.owner_id == owner_id,
        Document.status == "available",
        Document.deleted_at.is_(None),
    )

    if lock:
        document_query = document_query.with_for_update()

    document = db.scalar(document_query)

    if document is None:
        deny()

    grant_query = select(EmergencyAccessGrant).where(
        EmergencyAccessGrant.id == grant_id,
        EmergencyAccessGrant.owner_id == owner_id,
        EmergencyAccessGrant.grantee_id == actor.user_id,
        EmergencyAccessGrant.document_id == document_id,
        EmergencyAccessGrant.revoked_at.is_(None),
    )

    if lock:
        grant_query = grant_query.with_for_update()

    grant = db.scalar(grant_query)

    if grant is None:
        deny()

    timestamp = utcnow()

    if grant.expires_at is not None:
        if grant.expires_at <= timestamp:
            deny()

    if grant.authorized_at > timestamp:
        deny()

    if grant.version_id is None:
        deny()

    if grant.version_id != version_id:
        deny()

    if grant.permission not in {"view", "download"}:
        deny()

    if action == "download" and grant.permission != "download":
        deny()

    request_query = select(EmergencyAccessRequest).where(
        EmergencyAccessRequest.id == request_id,
        EmergencyAccessRequest.owner_id == owner_id,
        EmergencyAccessRequest.grant_id == grant_id,
        EmergencyAccessRequest.requester_id == actor.user_id,
        EmergencyAccessRequest.status == "approved",
        EmergencyAccessRequest.revoked_at.is_(None),
    )

    if lock:
        request_query = request_query.with_for_update()

    access_request = db.scalar(request_query)

    if access_request is None:
        deny()

    if not valid_window(grant, access_request):
        deny()

    if access_request.reviewed_by_id != owner_id:
        deny()

    if access_request.reviewed_at is None:
        deny()

    if access_request.reviewed_at < access_request.eligible_at:
        deny()

    if access_request.reviewed_at > timestamp:
        deny()

    if access_request.eligible_at > timestamp:
        deny()

    if access_request.expires_at <= timestamp:
        deny()

    owner = db.scalar(
        select(User.id).where(
            User.id == owner_id,
            User.status == "active",
            User.email_verified_at.is_not(None),
        )
    )

    if owner is None:
        deny()

    version_query = select(DocumentVersion).where(
        DocumentVersion.id == version_id,
        DocumentVersion.owner_id == owner_id,
        DocumentVersion.document_id == document_id,
        DocumentVersion.encryption_status == "available",
    )

    if lock:
        version_query = version_query.with_for_update()

    version = db.scalar(version_query)

    if version is None:
        deny()

    if version.scan_status != "clean":
        if not (
            allow_synthetic
            and version.scan_status == "synthetic"
        ):
            deny()

    return grant, access_request, document, version
