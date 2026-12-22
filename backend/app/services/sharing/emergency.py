from .notifications import notify_sharing, notify_revocation
"""Owner-controlled emergency document access."""

from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select, func, update
from app.core.emergency_policy import MIN_WAIT_SECONDS, valid_window

from app.models.documents import Document, DocumentVersion
from app.models.identity import User
from app.models.operations import (
    EmergencyAccessGrant,
    EmergencyAccessRequest,
)
from app.services.auth.store import AuthError
from app.services.encryption.documents import (
    authenticate,
    utcnow,
)
from app.services.auth.store import audit
from app.services.sharing.documents import DocumentSharing

class EmergencyAccess(DocumentSharing):

    @staticmethod
    def serialize_grant(grant):
        timestamp = utcnow()

        if grant.revoked_at is not None:
            status = "revoked"

        elif (
            grant.expires_at is not None
            and grant.expires_at <= timestamp
        ):
            status = "expired"

        else:
            status = "active"

        return {
            "id": str(grant.id),
            "owner_id": str(grant.owner_id),
            "grantee_id": str(grant.grantee_id),
            "document_id": str(grant.document_id),
            "version_id": (
                str(grant.version_id)
                if grant.version_id else None
            ),
            "permission": grant.permission,
            "wait_seconds": grant.wait_seconds,
            "status": status,
            "authorized_at": grant.authorized_at.isoformat(),
            "expires_at": (
                grant.expires_at.isoformat()
                if grant.expires_at else None
            ),
            "revoked_at": (
                grant.revoked_at.isoformat()
                if grant.revoked_at else None
            ),
        }

    def create_grant(
        self,
        document_id,
        grantee_id,
        permission="view",
        wait_seconds=86400,
        expires_hours=720,
        *,
        version_id=None,
    ):
        if grantee_id == self.actor.user_id:
            raise AuthError(400, "cannot_grant_to_self")

        if permission not in {"view", "download"}:
            raise AuthError(422, "invalid_permission")

        if (
            type(wait_seconds) is not int
            or not MIN_WAIT_SECONDS <= wait_seconds <= 604800
        ):
            raise AuthError(422, "invalid_waiting_period")

        if (
            type(expires_hours) is not int
            or not 1 <= expires_hours <= 8760
        ):
            raise AuthError(422, "invalid_expiry")

        if expires_hours * 3600 <= wait_seconds:
            raise AuthError(422, "expiry_before_eligibility")

        with self.sessions.begin() as db:
            authenticate(db, self.actor)

            document = self.owned_document(
                db,
                document_id,
                lock=True,
            )

            grantee = db.scalar(
                select(User).where(
                    User.id == grantee_id,
                    User.status == "active",
                    User.email_verified_at.is_not(None),
                )
            )

            if grantee is None:
                raise AuthError(404, "recipient_unavailable")

            query = select(DocumentVersion).where(
                DocumentVersion.owner_id == self.actor.user_id,
                DocumentVersion.document_id == document.id,
                DocumentVersion.encryption_status == "available",
            )

            if version_id is not None:
                query = query.where(
                    DocumentVersion.id == version_id
                )

            version = db.scalar(
                query.order_by(
                    DocumentVersion.version_number.desc()
                ).limit(1)
            )

            if version is None or (self.require_clean and version.scan_status != "clean"):
                raise AuthError(
                    404, "document_version_unavailable"
                )

            timestamp = utcnow()

            active = (
                EmergencyAccessGrant.revoked_at.is_(None),
                (
                    EmergencyAccessGrant.expires_at.is_(None)
                    | (
                        EmergencyAccessGrant.expires_at
                        > timestamp
                    )
                ),
            )

            existing = db.scalar(
                select(EmergencyAccessGrant.id).where(
                    EmergencyAccessGrant.owner_id
                    == self.actor.user_id,
                    EmergencyAccessGrant.document_id
                    == document.id,
                    EmergencyAccessGrant.grantee_id
                    == grantee_id,
                    *active,
                ).limit(1)
            )

            if existing is not None:
                raise AuthError(
                    409, "active_emergency_grant_exists"
                )

            count = db.scalar(
                select(func.count())
                .select_from(EmergencyAccessGrant)
                .where(
                    EmergencyAccessGrant.owner_id
                    == self.actor.user_id,
                    EmergencyAccessGrant.document_id
                    == document.id,
                    *active,
                )
            )

            if count >= 10:
                raise AuthError(
                    409, "emergency_grant_limit"
                )

            grant = EmergencyAccessGrant(
                id=uuid4(),
                owner_id=self.actor.user_id,
                document_id=document.id,
                version_id=version.id,
                grantee_id=grantee_id,
                permission=permission,
                wait_seconds=wait_seconds,
                created_at=timestamp,
                authorized_at=timestamp,
                expires_at=(
                    timestamp
                    + timedelta(hours=expires_hours)
                ),
            )

            db.add(grant)

            audit(
                db,
                self.actor.user_id,
                "emergency_grant_created",
                "allowed",
            )

            db.flush()

            return self.serialize_grant(grant)


    def list_grants(
        self,
        direction="outgoing",
        offset=0,
        limit=50,
    ):
        if direction not in {"outgoing", "incoming"}:
            raise AuthError(422, "invalid_direction")

        if not 0 <= offset <= 10000:
            raise AuthError(422, "invalid_pagination")

        if not 1 <= limit <= 100:
            raise AuthError(422, "invalid_pagination")

        with self.sessions() as db:
            authenticate(db, self.actor)

            query = select(EmergencyAccessGrant)

            if direction == "outgoing":
                query = query.where(
                    EmergencyAccessGrant.owner_id
                    == self.actor.user_id
                )

            else:
                timestamp = utcnow()

                query = query.join(
                    Document,
                    (
                        Document.id
                        == EmergencyAccessGrant.document_id
                    )
                    & (
                        Document.owner_id
                        == EmergencyAccessGrant.owner_id
                    ),
                ).join(
                    User,
                    User.id == EmergencyAccessGrant.owner_id,
                ).where(
                    EmergencyAccessGrant.grantee_id
                    == self.actor.user_id,
                    EmergencyAccessGrant.revoked_at.is_(None),
                    EmergencyAccessGrant.version_id.is_not(None),
                    (
                        EmergencyAccessGrant.expires_at.is_(None)
                        | (
                            EmergencyAccessGrant.expires_at
                            > timestamp
                        )
                    ),
                    Document.deleted_at.is_(None),
                    Document.status == "available",
                    User.status == "active",
                    User.email_verified_at.is_not(None),
                )

            rows = db.scalars(
                query.order_by(
                    EmergencyAccessGrant.created_at.desc(),
                    EmergencyAccessGrant.id,
                )
                .offset(offset)
                .limit(limit)
            ).all()

            return [
                self.serialize_grant(row)
                for row in rows
            ]


    def revoke_grant(self, document_id, grant_id):
        with self.sessions.begin() as db:
            authenticate(db, self.actor)

            document = db.scalar(
                select(Document).where(
                    Document.id == document_id,
                    Document.owner_id == self.actor.user_id,
                ).with_for_update()
            )

            if document is None:
                raise AuthError(404, "document_unavailable")

            grant = db.scalar(
                select(EmergencyAccessGrant).where(
                    EmergencyAccessGrant.id == grant_id,
                    EmergencyAccessGrant.owner_id
                    == self.actor.user_id,
                    EmergencyAccessGrant.document_id
                    == document_id,
                ).with_for_update()
            )

            if grant is None:
                raise AuthError(
                    404, "emergency_grant_unavailable"
                )

            timestamp = utcnow()

            if grant.revoked_at is None:
                grant.revoked_at = timestamp


                notify_revocation(
                    db,
                    self.keys,
                    grant.grantee_id,
                    "emergency_grant_revoked",
                    grant.id,
                )

                audit(
                    db,
                    self.actor.user_id,
                    "emergency_grant_revoked",
                    "allowed",
                )

            db.execute(
                update(EmergencyAccessRequest).where(
                    EmergencyAccessRequest.owner_id
                    == self.actor.user_id,
                    EmergencyAccessRequest.grant_id
                    == grant.id,
                    EmergencyAccessRequest.status.in_(
                        ["pending", "approved"]
                    ),
                ).values(
                    status="revoked",
                    revoked_at=timestamp,
                )
            )

            db.flush()

            return {
                "id": str(grant.id),
                "revoked": True,
            }


    @staticmethod
    def serialize_request(row):
        status = row.status

        if (
            status in {"pending", "approved"}
            and row.expires_at <= utcnow()
        ):
            status = "expired"

        return {
            "id": str(row.id),
            "owner_id": str(row.owner_id),
            "grant_id": str(row.grant_id),
            "requester_id": str(row.requester_id),
            "status": status,
            "created_at": row.created_at.isoformat(),
            "eligible_at": row.eligible_at.isoformat(),
            "expires_at": row.expires_at.isoformat(),
            "reviewed_at": (
                row.reviewed_at.isoformat()
                if row.reviewed_at else None
            ),
            "reviewed_by_id": (
                str(row.reviewed_by_id)
                if row.reviewed_by_id else None
            ),
            "revoked_at": (
                row.revoked_at.isoformat()
                if row.revoked_at else None
            ),
        }

    def create_request(self, grant_id):
        with self.sessions.begin() as db:
            authenticate(db, self.actor)

            candidate = db.execute(
                select(
                    EmergencyAccessGrant.owner_id,
                    EmergencyAccessGrant.document_id,
                ).where(
                    EmergencyAccessGrant.id == grant_id,
                    EmergencyAccessGrant.grantee_id
                    == self.actor.user_id,
                )
            ).one_or_none()

            if candidate is None:
                raise AuthError(
                    404, "emergency_grant_unavailable"
                )

            owner_id, document_id = candidate

            document = db.scalar(
                select(Document).where(
                    Document.id == document_id,
                    Document.owner_id == owner_id,
                    Document.deleted_at.is_(None),
                    Document.status == "available",
                ).with_for_update()
            )

            if document is None:
                raise AuthError(
                    404, "emergency_grant_unavailable"
                )

            grant = db.scalar(
                select(EmergencyAccessGrant).where(
                    EmergencyAccessGrant.id == grant_id,
                    EmergencyAccessGrant.owner_id == owner_id,
                    EmergencyAccessGrant.document_id
                    == document_id,
                    EmergencyAccessGrant.grantee_id
                    == self.actor.user_id,
                    EmergencyAccessGrant.revoked_at.is_(None),
                ).with_for_update()
            )

            timestamp = utcnow()

            if (
                grant is None
                or grant.version_id is None
                or grant.authorized_at > timestamp
                or (
                    grant.expires_at is not None
                    and grant.expires_at <= timestamp
                )
            ):
                raise AuthError(
                    404, "emergency_grant_unavailable"
                )

            owner = db.scalar(
                select(User.id).where(
                    User.id == owner_id,
                    User.status == "active",
                    User.email_verified_at.is_not(None),
                )
            )

            if owner is None:
                raise AuthError(
                    404, "emergency_grant_unavailable"
                )

            version = db.scalar(
                select(DocumentVersion.id).where(
                    DocumentVersion.id == grant.version_id,
                    DocumentVersion.owner_id == owner_id,
                    DocumentVersion.document_id == document_id,
                    DocumentVersion.encryption_status
                    == "available",
                    DocumentVersion.scan_status == "clean" if self.require_clean else True,
                )
            )

            if version is None:
                raise AuthError(
                    404, "document_version_unavailable"
                )

            db.execute(
                update(EmergencyAccessRequest).where(
                    EmergencyAccessRequest.owner_id == owner_id,
                    EmergencyAccessRequest.grant_id == grant_id,
                    EmergencyAccessRequest.status.in_(
                        ["pending", "approved"]
                    ),
                    EmergencyAccessRequest.expires_at
                    <= timestamp,
                ).values(status="expired")
            )

            existing = db.scalar(
                select(EmergencyAccessRequest.id).where(
                    EmergencyAccessRequest.owner_id == owner_id,
                    EmergencyAccessRequest.grant_id == grant_id,
                    EmergencyAccessRequest.status.in_(
                        ["pending", "approved"]
                    ),
                    EmergencyAccessRequest.expires_at
                    > timestamp,
                ).limit(1)
            )

            if existing is not None:
                raise AuthError(
                    409, "active_emergency_request_exists"
                )

            if grant.wait_seconds < MIN_WAIT_SECONDS:
                raise AuthError(409, "emergency_grant_unavailable")

            eligible_at = timestamp + timedelta(
                seconds=grant.wait_seconds
            )

            expires_at = eligible_at + timedelta(hours=24)

            if grant.expires_at is not None:
                expires_at = min(
                    expires_at, grant.expires_at
                )

            if expires_at <= eligible_at:
                raise AuthError(
                    409, "insufficient_grant_validity"
                )

            row = EmergencyAccessRequest(
                id=uuid4(),
                owner_id=owner_id,
                grant_id=grant_id,
                requester_id=self.actor.user_id,
                status="pending",
                created_at=timestamp,
                eligible_at=eligible_at,
                expires_at=expires_at,
            )

            db.add(row)

            if self.keys is None:
                raise RuntimeError(
                    "Notification encryption unavailable"
                )

            notify_sharing(
                db,
                self.keys,
                row.owner_id,
                "emergency_request_created",
                row.id,
            )

            audit(
                db,
                self.actor.user_id,
                "emergency_request_created",
                "allowed",
            )

            db.flush()

            return self.serialize_request(row)


    def review_request(self, request_id, decision):
        if decision not in {"approve", "deny"}:
            raise AuthError(422, "invalid_decision")

        with self.sessions.begin() as db:
            authenticate(db, self.actor)

            candidate = db.execute(
                select(
                    EmergencyAccessGrant.document_id,
                    EmergencyAccessGrant.id,
                ).join(
                    EmergencyAccessRequest,
                    EmergencyAccessRequest.grant_id
                    == EmergencyAccessGrant.id,
                ).where(
                    EmergencyAccessRequest.id == request_id,
                    EmergencyAccessRequest.owner_id
                    == self.actor.user_id,
                    EmergencyAccessGrant.owner_id
                    == self.actor.user_id,
                )
            ).one_or_none()

            if candidate is None:
                raise AuthError(
                    404, "emergency_request_unavailable"
                )

            document_id, grant_id = candidate

            self.owned_document(
                db, document_id, lock=True
            )

            grant = db.scalar(
                select(EmergencyAccessGrant).where(
                    EmergencyAccessGrant.id == grant_id,
                    EmergencyAccessGrant.owner_id
                    == self.actor.user_id,
                    EmergencyAccessGrant.document_id
                    == document_id,
                    EmergencyAccessGrant.revoked_at.is_(None),
                ).with_for_update()
            )

            if grant is None:
                raise AuthError(
                    404, "emergency_grant_unavailable"
                )

            row = db.scalar(
                select(EmergencyAccessRequest).where(
                    EmergencyAccessRequest.id == request_id,
                    EmergencyAccessRequest.owner_id
                    == self.actor.user_id,
                    EmergencyAccessRequest.grant_id == grant.id,
                    EmergencyAccessRequest.requester_id
                    == grant.grantee_id,
                    EmergencyAccessRequest.revoked_at.is_(None),
                ).with_for_update()
            )

            if row is None:
                raise AuthError(
                    404, "emergency_request_unavailable"
                )

            timestamp = utcnow()

            if row.status != "pending":
                raise AuthError(
                    409, "request_already_reviewed"
                )

            if row.expires_at <= timestamp:
                raise AuthError(409, "request_expired")

            if (
                grant.expires_at is not None
                and grant.expires_at <= timestamp
            ):
                raise AuthError(409, "grant_expired")

            if row.requester_id == self.actor.user_id:
                raise AuthError(403, "self_approval_forbidden")

            if decision == "approve":

                if not valid_window(grant, row) or timestamp < row.eligible_at:
                    raise AuthError(
                        409, "waiting_period_not_complete"
                    )

                recipient = db.scalar(
                    select(User.id).where(
                        User.id == row.requester_id,
                        User.status == "active",
                        User.email_verified_at.is_not(None),
                    )
                )

                if recipient is None:
                    raise AuthError(
                        404, "recipient_unavailable"
                    )

                version = db.scalar(
                    select(DocumentVersion.id).where(
                        DocumentVersion.id == grant.version_id,
                        DocumentVersion.owner_id
                        == self.actor.user_id,
                        DocumentVersion.document_id
                        == document_id,
                        DocumentVersion.encryption_status
                        == "available",
                        DocumentVersion.scan_status == "clean" if self.require_clean else True,
                    )
                )

                if version is None:
                    raise AuthError(
                        404, "document_version_unavailable"
                    )

                row.status = "approved"

            else:
                row.status = "denied"

            row.reviewed_at = timestamp
            row.reviewed_by_id = self.actor.user_id

            if self.keys is None:
                raise RuntimeError(
                    "Notification encryption unavailable"
                )

            notify_sharing(
                db,
                self.keys,
                row.requester_id,
                (
                    "emergency_request_approved"
                    if decision == "approve"
                    else "emergency_request_denied"
                ),
                row.id,
            )

            audit(
                db,
                self.actor.user_id,
                (
                    "emergency_request_approved"
                    if decision == "approve"
                    else "emergency_request_denied"
                ),
                "allowed",
            )

            db.flush()

            return self.serialize_request(row)


    def list_requests(
        self,
        direction="received",
        offset=0,
        limit=50,
    ):
        if direction not in {"received", "submitted"}:
            raise AuthError(422, "invalid_direction")

        if not 0 <= offset <= 10000:
            raise AuthError(422, "invalid_pagination")

        if not 1 <= limit <= 100:
            raise AuthError(422, "invalid_pagination")

        with self.sessions() as db:
            authenticate(db, self.actor)

            query = select(EmergencyAccessRequest)

            if direction == "received":
                query = query.where(
                    EmergencyAccessRequest.owner_id
                    == self.actor.user_id
                )

            else:
                query = query.where(
                    EmergencyAccessRequest.requester_id
                    == self.actor.user_id
                )

            rows = db.scalars(
                query.order_by(
                    EmergencyAccessRequest.created_at.desc(),
                    EmergencyAccessRequest.id,
                )
                .offset(offset)
                .limit(limit)
            ).all()

            return [
                self.serialize_request(row)
                for row in rows
            ]


    def revoke_request(self, request_id):
        with self.sessions.begin() as db:
            authenticate(db, self.actor)

            candidate = db.execute(
                select(
                    EmergencyAccessGrant.owner_id,
                    EmergencyAccessGrant.document_id,
                    EmergencyAccessGrant.id,
                ).join(
                    EmergencyAccessRequest,
                    (
                        EmergencyAccessRequest.grant_id
                        == EmergencyAccessGrant.id
                    )
                    & (
                        EmergencyAccessRequest.owner_id
                        == EmergencyAccessGrant.owner_id
                    ),
                ).where(
                    EmergencyAccessRequest.id == request_id,
                    (
                        (
                            EmergencyAccessRequest.owner_id
                            == self.actor.user_id
                        )
                        | (
                            EmergencyAccessRequest.requester_id
                            == self.actor.user_id
                        )
                    ),
                )
            ).one_or_none()

            if candidate is None:
                raise AuthError(
                    404, "emergency_request_unavailable"
                )

            owner_id, document_id, grant_id = candidate

            document = db.scalar(
                select(Document.id).where(
                    Document.id == document_id,
                    Document.owner_id == owner_id,
                ).with_for_update()
            )

            if document is None:
                raise AuthError(
                    404, "emergency_request_unavailable"
                )

            grant = db.scalar(
                select(EmergencyAccessGrant).where(
                    EmergencyAccessGrant.id == grant_id,
                    EmergencyAccessGrant.owner_id == owner_id,
                    EmergencyAccessGrant.document_id
                    == document_id,
                ).with_for_update()
            )

            if grant is None:
                raise AuthError(
                    404, "emergency_request_unavailable"
                )

            row = db.scalar(
                select(EmergencyAccessRequest).where(
                    EmergencyAccessRequest.id == request_id,
                    EmergencyAccessRequest.owner_id == owner_id,
                    EmergencyAccessRequest.grant_id == grant_id,
                    EmergencyAccessRequest.requester_id
                    == grant.grantee_id,
                ).with_for_update()
            )

            if row is None:
                raise AuthError(
                    404, "emergency_request_unavailable"
                )

            if self.actor.user_id not in {
                row.owner_id, row.requester_id
            }:
                raise AuthError(
                    404, "emergency_request_unavailable"
                )

            if row.status in {"pending", "approved"}:
                row.status = "revoked"
                row.revoked_at = utcnow()


                recipient_id = (
                    row.requester_id
                    if self.actor.user_id == row.owner_id
                    else row.owner_id
                )

                notify_revocation(
                    db,
                    self.keys,
                    recipient_id,
                    "emergency_request_revoked",
                    row.id,
                )

                audit(
                    db,
                    self.actor.user_id,
                    "emergency_request_revoked",
                    "allowed",
                )

            db.flush()

            return self.serialize_request(row)
