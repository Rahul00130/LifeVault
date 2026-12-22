"""Internal document encryption boundary. There are no public file routes."""
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import os
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.exc import SQLAlchemyError

from app.models.documents import Document, DocumentVersion, DocumentVersionKey
from app.models.identity import User, UserSession
from app.repositories.owned import OwnedRepository
from app.services.auth.store import audit

from .engine import AccessDenied, Context, EncryptionError, HEADER, IntegrityError, TAG_SIZE, encrypt, open_verified

logger = logging.getLogger("lifevault.encryption")


@dataclass(frozen=True)
class Actor:
    user_id: UUID
    session_id: UUID


def utcnow():
    return datetime.now(timezone.utc)


def authenticate(db, actor):
    valid = db.scalar(select(UserSession.id).join(User, User.id == UserSession.user_id).where(
        User.id == actor.user_id, User.status == "active", User.email_verified_at.is_not(None),
        UserSession.id == actor.session_id, UserSession.revoked_at.is_(None), UserSession.expires_at > utcnow(),
    ))
    if valid is None:
        raise AccessDenied("Document access unavailable")


class EncryptedDocuments:
    def __init__(self, sessions, keys, store):
        self.sessions = sessions
        self.keys = keys
        self.store = store

    def create_version(self, actor: Actor, document_id: UUID, source, size: int, *, filename: str, mime: str, version_id: UUID | None = None, note: str = "", scan_status: str = "unverified"):
        try:
            version = self._create(actor, document_id, source, size, filename, mime, version_id, note, scan_status)
        except (EncryptionError, OSError, SQLAlchemyError):
            logger.warning("document_encryption_failed")
            raise
        logger.info("document_encryption_completed")
        return version

    def _create(self, actor, document_id, source, size, filename, mime, version_id, note, scan_status):
        if size <= 0 or not 1 <= len(filename) <= 1024 or not 1 <= len(mime) <= 160:
            raise IntegrityError("Invalid document version parameters")
        with self.sessions() as db:
            authenticate(db, actor)
            doc = OwnedRepository(db, Document, actor.user_id).get(document_id)
            if doc is None or doc.status not in {"pending", "available"}:
                raise AccessDenied("Document access unavailable")
        context = Context(actor.user_id, document_id, version_id or uuid4())
        object_id = uuid4()
        digest = self.keys.fingerprint(actor.user_id)
        filename_ciphertext = self.keys.metadata(actor.user_id, context.version, "original_filename", filename.encode("utf-8"))
        with self.store.create(object_id) as (target, staged):
            dek, nonce = encrypt(source, target, size, context, observe=digest.update)
            target.flush()
            os.fsync(target.fileno())
            with self.sessions.begin() as db:
                authenticate(db, actor)
                doc = db.scalar(select(Document).where(Document.id == document_id,
                    Document.owner_id == actor.user_id, Document.deleted_at.is_(None)).with_for_update())
                if doc is None or doc.status not in {"pending", "available"}:
                    raise AccessDenied("Document access unavailable")
                number = db.scalar(select(func.max(DocumentVersion.version_number)).where(
                    DocumentVersion.document_id == doc.id)) or 0
                key_version = self.keys.active()
                db.add(DocumentVersion(id=context.version, owner_id=actor.user_id, document_id=doc.id,
                    version_number=number+1, storage_object_id=object_id, original_filename_ciphertext=filename_ciphertext,
                    mime_type=mime, size_bytes=size, scan_status=scan_status, note_ciphertext=(self.keys.metadata(actor.user_id, context.version, "version_note", note.encode()) if note else None), ciphertext_size=size+HEADER.size+TAG_SIZE,
                    content_lookup_digest=digest.digest(), encryption_nonce=nonce, encryption_status="pending"))
                db.flush()
                db.add(DocumentVersionKey(owner_id=actor.user_id, version_id=context.version,
                    key_provider_ref=self.keys.reference, key_version=key_version.hex,
                    wrapped_data_key=self.keys.wrap(dek, context, key_version)))
            target.close()
            self.store.publish(object_id, staged)
            with self.sessions.begin() as db:
                row = db.get(DocumentVersion, context.version, with_for_update=True)
                if row is None or row.storage_object_id != object_id or row.encryption_status != "pending":
                    raise IntegrityError("Encrypted document publication state changed")
                self._complete(db, row)
                audit(db, actor.user_id, "document_encrypted", "allowed")
        return context.version

    @staticmethod
    def _complete(db, row):
        row.encryption_status = "available"
        db.execute(update(Document).where(Document.id == row.document_id, Document.owner_id == row.owner_id,
            Document.status == "pending", Document.deleted_at.is_(None)).values(status="available"))

    def _read_metadata(self, db, actor, context):
        authenticate(db, actor)
        doc = OwnedRepository(db, Document, actor.user_id).get(context.document)
        row = OwnedRepository(db, DocumentVersion, actor.user_id).get(context.version)
        if (doc is None or doc.status != "available" or row is None or row.document_id != doc.id
                or row.encryption_status != "available"):
            raise AccessDenied("Document access unavailable")
        return row

    def _unwrap(self, db, row, context):
        key = db.scalar(select(DocumentVersionKey).where(
            DocumentVersionKey.version_id == row.id, DocumentVersionKey.owner_id == row.owner_id,
            DocumentVersionKey.retired_at.is_(None),
        ))
        if key is None or key.key_provider_ref != self.keys.reference or key.format_version != 1 or key.algorithm != "AES-256-GCM":
            raise IntegrityError("Invalid document key metadata")
        try:
            version = UUID(hex=key.key_version)
        except ValueError:
            raise IntegrityError("Invalid document key version") from None
        return self.keys.unwrap(key.wrapped_data_key, context, version)

    @contextmanager
    def open(self, actor: Actor, document_id: UUID, version_id: UUID):
        context = Context(actor.user_id, document_id, version_id)
        try:
            with self.sessions() as db:
                row = self._read_metadata(db, actor, context)
                dek = self._unwrap(db, row, context)
            with self.store.open(row.storage_object_id) as ciphertext, open_verified(
                ciphertext, self.store.stage_plaintext, dek, context,
                expected_nonce=row.encryption_nonce, expected_size=row.size_bytes,
            ) as plaintext:
                with self.sessions.begin() as db:
                    self._read_metadata(db, actor, context)
                    audit(db, actor.user_id, "document_decrypted", "allowed")
                yield plaintext
        except AccessDenied:
            logger.warning("document_decryption_denied")
            raise
        except (EncryptionError, OSError, SQLAlchemyError) as exc:
            logger.warning("document_decryption_failed", extra={"error_type": type(exc).__name__})
            raise


    @contextmanager
    def open_shared(
        self,
        actor: Actor,
        grant_id: UUID,
        document_id: UUID,
        version_id: UUID,
        *,
        action: str,
        allow_synthetic: bool = False,
    ):
        """Decrypt only an explicitly authorized shared version."""

        from app.services.sharing.authorization import require_grant

        try:
            with self.sessions() as db:
                grant, document, row = require_grant(
                    db,
                    actor,
                    grant_id,
                    document_id,
                    action,
                    version_id=version_id,
                    allow_synthetic=allow_synthetic,
                )

                context = Context(
                    row.owner_id,
                    row.document_id,
                    row.id,
                )

                dek = self._unwrap(db, row, context)

                storage_id = row.storage_object_id
                nonce = row.encryption_nonce
                size = row.size_bytes

            with self.store.open(storage_id) as ciphertext, open_verified(
                ciphertext,
                self.store.stage_plaintext,
                dek,
                context,
                expected_nonce=nonce,
                expected_size=size,
            ) as plaintext:

                # Recheck authorization after authenticated decryption.
                with self.sessions.begin() as db:
                    grant, document, version = require_grant(
                        db,
                        actor,
                        grant_id,
                        document_id,
                        action,
                        version_id=version_id,
                        allow_synthetic=allow_synthetic,
                        lock=True,
                    )

                    if (
                        version.storage_object_id != storage_id
                        or version.encryption_nonce != nonce
                        or version.size_bytes != size
                    ):
                        raise AccessDenied(
                            "Shared document unavailable"
                        )

                yield plaintext

        except AccessDenied:
            logger.warning("shared_document_decryption_denied")
            raise

        except (EncryptionError, OSError, SQLAlchemyError) as exc:
            logger.warning(
                "shared_document_decryption_failed",
                extra={"error_type": type(exc).__name__},
            )
            raise


    @contextmanager
    def open_external(
        self,
        token,
        password,
        *,
        action,
        allow_synthetic=False,
    ):
        """Decrypt a version authorized by an external link."""

        from app.services.sharing.link_authorization import require_link

        try:
            with self.sessions() as db:
                link, document, row = require_link(
                    db,
                    token,
                    password,
                    action,
                    allow_synthetic=allow_synthetic,
                )

                context = Context(
                    row.owner_id,
                    row.document_id,
                    row.id,
                )

                dek = self._unwrap(db, row, context)

                link_id = link.id
                version_id = row.id
                storage_id = row.storage_object_id
                nonce = row.encryption_nonce
                size = row.size_bytes
                mime = row.mime_type

            with self.store.open(storage_id) as ciphertext, open_verified(
                ciphertext,
                self.store.stage_plaintext,
                dek,
                context,
                expected_nonce=nonce,
                expected_size=size,
            ) as plaintext:

                with self.sessions.begin() as db:
                    link, document, version = require_link(
                        db,
                        token,
                        password,
                        action,
                        allow_synthetic=allow_synthetic,
                        lock=True,
                    )

                    if (
                        link.id != link_id
                        or version.id != version_id
                        or version.storage_object_id != storage_id
                        or version.encryption_nonce != nonce
                        or version.size_bytes != size
                        or version.mime_type != mime
                    ):
                        raise AccessDenied(
                            "Shared document unavailable"
                        )

                yield plaintext, link_id, version_id, mime

        except AccessDenied:
            logger.warning("external_document_access_denied")
            raise

        except (EncryptionError, OSError, SQLAlchemyError) as exc:
            logger.warning(
                "external_document_decryption_failed",
                extra={"error_type": type(exc).__name__},
            )
            raise


    @contextmanager
    def open_emergency(
        self,
        actor,
        request_id,
        document_id,
        version_id,
        *,
        action,
        allow_synthetic=False,
    ):
        from app.services.sharing.emergency_authorization import (
            require_emergency_access,
        )

        try:
            with self.sessions() as db:
                grant, request, document, row = (
                    require_emergency_access(
                        db,
                        actor,
                        request_id,
                        document_id,
                        action,
                        version_id=version_id,
                        allow_synthetic=allow_synthetic,
                    )
                )

                context = Context(
                    row.owner_id,
                    row.document_id,
                    row.id,
                )

                dek = self._unwrap(db, row, context)

                storage_id = row.storage_object_id
                nonce = row.encryption_nonce
                size = row.size_bytes
                mime = row.mime_type
                grant_id = grant.id

            with self.store.open(storage_id) as ciphertext:
                with open_verified(
                    ciphertext,
                    self.store.stage_plaintext,
                    dek,
                    context,
                    expected_nonce=nonce,
                    expected_size=size,
                ) as plaintext:

                    with self.sessions.begin() as db:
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

                        if (
                            grant.id != grant_id
                            or version.storage_object_id != storage_id
                            or version.encryption_nonce != nonce
                            or version.size_bytes != size
                            or version.mime_type != mime
                        ):
                            raise AccessDenied(
                                "Emergency document unavailable"
                            )

                    yield plaintext, (
                        storage_id,
                        nonce,
                        size,
                        mime,
                    )

        except AccessDenied:
            logger.warning(
                "emergency_document_access_denied"
            )
            raise

        except (
            EncryptionError,
            OSError,
            SQLAlchemyError,
        ) as exc:
            logger.warning(
                "emergency_document_decryption_failed",
                extra={
                    "error_type": type(exc).__name__
                },
            )
            raise

    def reconcile(self, *, apply=False, limit=100):
        if not 1 <= limit <= 1000:
            raise ValueError("Invalid reconciliation limit")
        report = dict(pending=0, missing=0, invalid=0, verified=0, unreferenced=0)
        with self.sessions.begin() as db:
            query = select(DocumentVersion).where(DocumentVersion.encryption_status == "pending").order_by(DocumentVersion.created_at, DocumentVersion.id).limit(limit)
            if apply:
                query = query.with_for_update(skip_locked=True)
            for row in db.scalars(query):
                report["pending"] += 1
                context = Context(row.owner_id, row.document_id, row.id)
                try:
                    key = self._unwrap(db, row, context)
                    with self.store.open(row.storage_object_id) as stream, open_verified(
                        stream, self.store.stage_plaintext, key, context,
                        expected_size=row.size_bytes, expected_nonce=row.encryption_nonce,
                    ):
                        report["verified"] += 1
                        if apply:
                            self._complete(db, row)
                except FileNotFoundError:
                    report["missing"] += 1
                except (EncryptionError, OSError, ValueError):
                    report["invalid"] += 1
            from itertools import islice
            for path in islice(self.store.objects.root.iterdir(), limit):
                try:
                    object_id = UUID(hex=path.name)
                except ValueError:
                    continue
                if object_id.version == 4 and db.scalar(select(DocumentVersion.id).where(DocumentVersion.storage_object_id == object_id)) is None:
                    report["unreferenced"] += 1
        logger.info("document_storage_reconciled")
        return report

    def key_usage(self):
        with self.sessions() as db:
            return [
                {"version": version, "live": live, "historical": historical}
                for version, live, historical in db.execute(select(
                    DocumentVersionKey.key_version,
                    func.count().filter(DocumentVersionKey.retired_at.is_(None)),
                    func.count().filter(DocumentVersionKey.retired_at.is_not(None)),
                ).where(DocumentVersionKey.key_provider_ref == self.keys.reference)
                  .group_by(DocumentVersionKey.key_version).order_by(DocumentVersionKey.key_version))
            ]

    def rewrap(self, *, apply=False, limit=100):
        if not 1 <= limit <= 1000:
            raise ValueError("Invalid rotation batch limit")
        version = self.keys.active()
        count = 0
        with self.sessions.begin() as db:
            query = select(DocumentVersionKey, DocumentVersion).join(
                DocumentVersion, (DocumentVersion.id == DocumentVersionKey.version_id)
                & (DocumentVersion.owner_id == DocumentVersionKey.owner_id),
            ).where(DocumentVersionKey.key_provider_ref == self.keys.reference,
                DocumentVersionKey.retired_at.is_(None), DocumentVersionKey.key_version != version.hex,
            ).order_by(DocumentVersionKey.id).limit(limit)
            if apply:
                query = query.with_for_update(of=DocumentVersionKey, skip_locked=True)
            for old, row in db.execute(query):
                count += 1
                if not apply:
                    continue
                context = Context(row.owner_id, row.document_id, row.id)
                key = self._unwrap(db, row, context)
                wrapped = self.keys.wrap(key, context, version)
                if self.keys.unwrap(wrapped, context, version) != key:
                    raise IntegrityError("Document key rotation verification failed")
                old.retired_at = utcnow()
                db.flush()
                db.add(DocumentVersionKey(owner_id=row.owner_id, version_id=row.id,
                    key_provider_ref=self.keys.reference, key_version=version.hex, wrapped_data_key=wrapped))
        return count
