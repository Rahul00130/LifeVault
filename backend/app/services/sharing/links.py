import hashlib
import secrets

from datetime import timedelta
from uuid import uuid4

from argon2 import PasswordHasher
from sqlalchemy import func, select

from app.models.documents import Document, DocumentVersion
from app.models.sharing import SharedLink
from app.services.auth.store import AuthError, audit
from app.services.encryption.documents import authenticate, utcnow
from app.services.sharing.documents import DocumentSharing

PASSWORDS = PasswordHasher(
    time_cost=2,
    memory_cost=32768,
    parallelism=1,
)

def token_digest(token):
    return hashlib.sha256(token.encode("ascii")).digest()

class ExternalLinks(DocumentSharing):

    @staticmethod
    def serialize(row):
        if row.revoked_at is not None:
            status = "revoked"
        elif row.expires_at <= utcnow():
            status = "expired"
        elif (
            row.max_access_count is not None
            and row.access_count >= row.max_access_count
        ):
            status = "exhausted"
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
            "permission": row.permission,
            "password_protected": row.access_password_hash is not None,
            "status": status,
            "access_count": row.access_count,
            "max_access_count": row.max_access_count,
            "created_at": row.created_at,
            "expires_at": row.expires_at,
            "last_access_at": row.last_access_at,
            "revoked_at": row.revoked_at,
        }

    def create(
        self,
        document_id,
        permission="view",
        expires_hours=24,
        password=None,
        max_access_count=None,
        version_id=None,
    ):
        if permission not in {"view", "download"}:
            raise AuthError(422, "invalid_share_permission")

        if (
            type(expires_hours) is not int
            or not 1 <= expires_hours <= 720
        ):
            raise AuthError(422, "invalid_share_expiry")

        if password is not None and (
            not isinstance(password, str)
            or not 12 <= len(password) <= 128
        ):
            raise AuthError(422, "invalid_link_password")

        if max_access_count is not None and (
            type(max_access_count) is not int
            or not 1 <= max_access_count <= 1000
        ):
            raise AuthError(422, "invalid_access_limit")

        with self.sessions.begin() as db:
            authenticate(db, self.actor)

            document = self.owned_document(
                db, document_id, lock=True
            )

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

            active_count = db.scalar(
                select(func.count())
                .select_from(SharedLink)
                .where(
                    SharedLink.owner_id == self.actor.user_id,
                    SharedLink.document_id == document.id,
                    SharedLink.revoked_at.is_(None),
                    SharedLink.expires_at > timestamp,
                )
            )

            if active_count >= 25:
                raise AuthError(409, "external_link_limit")

            token = secrets.token_urlsafe(32)

            link = SharedLink(
                id=uuid4(),
                owner_id=self.actor.user_id,
                document_id=document.id,
                version_id=version.id,
                token_digest=token_digest(token),
                access_password_hash=(
                    PASSWORDS.hash(password)
                    if password is not None
                    else None
                ),
                permission=permission,
                created_at=timestamp,
                expires_at=timestamp + timedelta(
                    hours=expires_hours
                ),
                access_count=0,
                max_access_count=max_access_count,
            )

            db.add(link)

            audit(
                db,
                self.actor.user_id,
                "external_link_created",
                "allowed",
            )

            db.flush()

            result = self.serialize(link)

            # The raw token is returned only at creation.
            result["token"] = token

            return result

    def list_links(self, offset=0, limit=50):
        if not 0 <= offset <= 10000 or not 1 <= limit <= 100:
            raise AuthError(422, "invalid_pagination")

        with self.sessions() as db:
            authenticate(db, self.actor)

            rows = db.scalars(
                select(SharedLink)
                .where(
                    SharedLink.owner_id == self.actor.user_id
                )
                .order_by(
                    SharedLink.created_at.desc(),
                    SharedLink.id,
                )
                .offset(offset)
                .limit(limit)
            ).all()

            return [self.serialize(row) for row in rows]

    def revoke(self, document_id, link_id):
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

            link = db.scalar(
                select(SharedLink).where(
                    SharedLink.id == link_id,
                    SharedLink.owner_id == self.actor.user_id,
                    SharedLink.document_id == document_id,
                ).with_for_update()
            )

            if link is None:
                raise AuthError(404, "link_unavailable")

            if link.revoked_at is None:
                link.revoked_at = utcnow()

                audit(
                    db,
                    self.actor.user_id,
                    "external_link_revoked",
                    "allowed",
                )

            db.flush()

            return {
                "id": str(link.id),
                "revoked": True,
            }
