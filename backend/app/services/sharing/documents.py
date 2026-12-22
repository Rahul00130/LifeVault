
from datetime import timedelta
from .notifications import notify_sharing, notify_revocation
from uuid import uuid4

from sqlalchemy import func, select

from app.models.documents import Document, DocumentVersion
from app.models.identity import User
from app.models.sharing import DocumentAccessGrant
from app.services.auth.store import AuthError, audit
from app.services.encryption.documents import (
    authenticate,
    utcnow,
)

class DocumentSharing:

    def __init__(self, sessions, actor, keys=None, *, require_clean=False):
        self.sessions = sessions
        self.actor = actor
        self.keys = keys
        self.require_clean = require_clean

    @staticmethod
    def serialize(row):
        timestamp = utcnow()

        if row.revoked_at is not None:
            status = "revoked"
        elif (
            row.expires_at is not None
            and row.expires_at <= timestamp
        ):
            status = "expired"
        else:
            status = "active"

        return {
            "id": str(row.id),
            "document_id": str(row.document_id),
            "version_id": (
                str(row.version_id)
                if row.version_id is not None
                else None
            ),
            "owner_id": str(row.owner_id),
            "recipient_id": str(row.recipient_id),
            "permission": row.permission,
            "status": status,
            "created_at": row.created_at,
            "expires_at": row.expires_at,
            "revoked_at": row.revoked_at,
        }

    def owned_document(self, db, document_id, lock=False):
        query = select(Document).where(
            Document.id == document_id,
            Document.owner_id == self.actor.user_id,
            Document.deleted_at.is_(None),
            Document.status == "available",
        )

        if lock:
            query = query.with_for_update()

        document = db.scalar(query)

        if document is None:
            raise AuthError(404, "document_unavailable")

        return document

    def create(
        self,
        document_id,
        recipient_id,
        permission="view",
        expires_hours=None,
        version_id=None,
    ):
        if permission not in {"view", "download"}:
            raise AuthError(422, "invalid_share_permission")

        if expires_hours is not None and (
            type(expires_hours) is not int
            or not 1 <= expires_hours <= 8760
        ):
            raise AuthError(422, "invalid_share_expiry")

        if recipient_id == self.actor.user_id:
            raise AuthError(422, "cannot_share_with_self")

        with self.sessions.begin() as db:
            authenticate(db, self.actor)

            document = self.owned_document(
                db, document_id, lock=True
            )

            version_query = select(DocumentVersion).where(
                DocumentVersion.owner_id == self.actor.user_id,
                DocumentVersion.document_id == document.id,
                DocumentVersion.encryption_status == "available",
            )

            if version_id is not None:
                version_query = version_query.where(
                    DocumentVersion.id == version_id
                )

            version = db.scalar(
                version_query.order_by(
                    DocumentVersion.version_number.desc()
                ).limit(1)
            )

            if version is None or (self.require_clean and version.scan_status != "clean"):
                raise AuthError(404, "document_version_unavailable")

            timestamp = utcnow()

            recipient = db.scalar(
                select(User).where(
                    User.id == recipient_id,
                    User.status == "active",
                    User.email_verified_at.is_not(None),
                )
            )

            if recipient is None:
                raise AuthError(404, "recipient_unavailable")

            existing = db.scalar(
                select(DocumentAccessGrant).where(
                    DocumentAccessGrant.owner_id
                    == self.actor.user_id,
                    DocumentAccessGrant.document_id
                    == document.id,
                    DocumentAccessGrant.recipient_id
                    == recipient_id,
                    DocumentAccessGrant.revoked_at.is_(None),
                ).with_for_update()
            )

            if existing is not None:
                if (
                    existing.expires_at is None
                    or existing.expires_at > timestamp
                ):
                    raise AuthError(409, "active_share_exists")

                existing.revoked_at = timestamp
                db.flush()

            active_count = db.scalar(
                select(func.count())
                .select_from(DocumentAccessGrant)
                .where(
                    DocumentAccessGrant.owner_id
                    == self.actor.user_id,
                    DocumentAccessGrant.document_id
                    == document.id,
                    DocumentAccessGrant.revoked_at.is_(None),
                    (
                        DocumentAccessGrant.expires_at.is_(None)
                        | (
                            DocumentAccessGrant.expires_at
                            > timestamp
                        )
                    ),
                )
            )

            if active_count >= 100:
                raise AuthError(409, "document_share_limit")

            grant = DocumentAccessGrant(
                id=uuid4(),
                owner_id=self.actor.user_id,
                document_id=document.id,
                version_id=version.id,
                recipient_id=recipient_id,
                permission=permission,
                created_at=timestamp,
                expires_at=(
                    timestamp + timedelta(hours=expires_hours)
                    if expires_hours is not None
                    else None
                ),
            )

            db.add(grant)

            if self.keys is None:
                raise RuntimeError(
                    "Notification encryption unavailable"
                )

            notify_sharing(
                db,
                self.keys,
                grant.recipient_id,
                "document_share_created",
                grant.id,
            )

            audit(
                db,
                self.actor.user_id,
                "document_share_created",
                "allowed",
            )

            db.flush()

            return self.serialize(grant)

    def outgoing(self, offset=0, limit=50):
        if not 0 <= offset <= 10000 or not 1 <= limit <= 100:
            raise AuthError(422, "invalid_pagination")

        with self.sessions() as db:
            authenticate(db, self.actor)

            rows = db.scalars(
                select(DocumentAccessGrant).where(
                    DocumentAccessGrant.owner_id
                    == self.actor.user_id,
                )
                .order_by(
                    DocumentAccessGrant.created_at.desc(),
                    DocumentAccessGrant.id,
                )
                .offset(offset)
                .limit(limit)
            ).all()

            return [self.serialize(row) for row in rows]

    def incoming(self, offset=0, limit=50):
        if not 0 <= offset <= 10000 or not 1 <= limit <= 100:
            raise AuthError(422, "invalid_pagination")

        timestamp = utcnow()

        with self.sessions() as db:
            authenticate(db, self.actor)

            rows = db.scalars(
                select(DocumentAccessGrant)
                .join(
                    Document,
                    (
                        Document.id
                        == DocumentAccessGrant.document_id
                    )
                    & (
                        Document.owner_id
                        == DocumentAccessGrant.owner_id
                    ),
                )
                .join(
                    User,
                    User.id == DocumentAccessGrant.owner_id,
                )
                .where(
                    DocumentAccessGrant.recipient_id
                    == self.actor.user_id,
                    DocumentAccessGrant.revoked_at.is_(None),
                    (
                        DocumentAccessGrant.expires_at.is_(None)
                        | (
                            DocumentAccessGrant.expires_at
                            > timestamp
                        )
                    ),
                    Document.deleted_at.is_(None),
                    Document.status == "available",
                    User.status == "active",
                    User.email_verified_at.is_not(None),
                )
                .order_by(
                    DocumentAccessGrant.created_at.desc(),
                    DocumentAccessGrant.id,
                )
                .offset(offset)
                .limit(limit)
            ).all()

            return [self.serialize(row) for row in rows]

    def revoke(self, document_id, grant_id):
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
                select(DocumentAccessGrant).where(
                    DocumentAccessGrant.id == grant_id,
                    DocumentAccessGrant.document_id
                    == document_id,
                    DocumentAccessGrant.owner_id
                    == self.actor.user_id,
                ).with_for_update()
            )

            if grant is None:
                raise AuthError(404, "share_unavailable")

            if grant.revoked_at is None:
                grant.revoked_at = utcnow()


                notify_revocation(
                    db,
                    self.keys,
                    grant.recipient_id,
                    "document_share_revoked",
                    grant.id,
                )

                audit(
                    db,
                    self.actor.user_id,
                    "document_share_revoked",
                    "allowed",
                )

            db.flush()

            return {
                "id": str(grant.id),
                "revoked": True,
            }
