"""Owner-scoped metadata, quotas and document lifecycle for the private vault."""
import hashlib
import json
from contextlib import contextmanager
from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError as DatabaseIntegrityError

from app.models.documents import Category, Document, DocumentFavorite, DocumentTag, DocumentVersion, Folder, Tag
from app.models.operations import AuditLog
from app.services.auth.store import AuthError, audit
from app.services.encryption.documents import authenticate, utcnow
from app.services.encryption.engine import EncryptionError, HEADER, TAG_SIZE
from .upload import Verdict, inspect_format
from .activation import upload_status
from .insights import category_hint, metadata_insights

MAX_SEARCH = 500
MAX_FOLDERS = 200


def _operation_key(owner):
    return int.from_bytes(hashlib.sha256(b"lifevault/vault/owner/" + owner.bytes).digest()[:8], "big", signed=True)


class Vault:
    def __init__(self, engine, sessions, encrypted, keys, settings):
        self.engine, self.sessions, self.encrypted, self.keys, self.settings = engine, sessions, encrypted, keys, settings

    @contextmanager
    def owner_operation(self, actor):
        with self.engine.begin() as connection:
            if not connection.scalar(text("SELECT pg_try_advisory_xact_lock(:lock)"), {"lock": _operation_key(actor.user_id)}):
                raise AuthError(409, "vault_change_in_progress", 2)
            yield

    def event(self, db, actor, document_id, event):
        db.add(AuditLog(actor_id=actor.user_id, subject_id=actor.user_id, resource_kind="document",
                        resource_id=document_id, event_code=event, outcome="allowed"))

    def ciphertext(self, actor, record, field, value):
        return self.keys.metadata(actor.user_id, record, field, value.encode("utf-8"))

    def decode(self, actor, record, field, value):
        return self.keys.metadata(actor.user_id, record, field, value, decrypt=True).decode("utf-8")

    def owned(self, db, model, actor, identifier, *, lock=False):
        query = select(model).where(model.id == identifier, model.owner_id == actor.user_id)
        row = db.scalar(query.with_for_update() if lock else query)
        if row is None:
            raise AuthError(404, "vault_item_unavailable")
        return row

    def document(self, db, actor, identifier, *, trash=False, lock=False):
        row = self.owned(db, Document, actor, identifier, lock=lock)
        if row.status != "available" or (row.deleted_at is not None) != trash:
            raise AuthError(404, "vault_item_unavailable")
        return row

    def refs(self, db, actor, details):
        if details.folder_id:
            folder = self.owned(db, Folder, actor, details.folder_id)
            if folder.deleted_at:
                raise AuthError(404, "vault_item_unavailable")
        if details.category_id and db.get(Category, details.category_id) is None:
            raise AuthError(422, "invalid_category")
        for tag in set(details.tags):
            self.owned(db, Tag, actor, tag)

    def set_details(self, db, actor, row, data):
        self.refs(db, actor, data)
        row.title_ciphertext = self.ciphertext(actor, row.id, "title", data.title)
        row.details_ciphertext = self.ciphertext(actor, row.id, "details", json.dumps(
            {"description": data.description, "issuer": data.issuer}, ensure_ascii=False))
        row.document_date, row.expires_on = data.document_date, data.expires_on
        row.category_id, row.folder_id = data.category_id, data.folder_id
        # Flush an empty/new document before assigning composite-owner tag links.
        db.flush()
        db.execute(delete(DocumentTag).where(DocumentTag.owner_id == actor.user_id, DocumentTag.document_id == row.id))
        for tag in set(data.tags):
            db.add(DocumentTag(owner_id=actor.user_id, document_id=row.id, tag_id=tag))

    def disk_usage(self, db, actor):
        return db.scalar(select(func.coalesce(func.sum(DocumentVersion.ciphertext_size), 0)).where(
            DocumentVersion.owner_id == actor.user_id)) or 0

    def accept(self, actor, uploaded, data, scanner, observe):
        observe("scanning")
        verdict = scanner.scan(uploaded.path)
        if verdict is Verdict.BUSY:
            raise AuthError(429, "scanner_busy", 5)
        if verdict is not Verdict.CLEAN:
            if verdict is Verdict.DETECTED:
                with self.sessions.begin() as db:
                    authenticate(db, actor)
                    audit(db, actor.user_id, "vault_malware_detected", "denied")
            raise AuthError(422 if verdict is Verdict.DETECTED else 503, "scanner_" + verdict.value)
        observe("validating")
        mime = inspect_format(uploaded.file, uploaded.filename, uploaded.size)
        return self.add_version(actor, uploaded.file, uploaded.size, uploaded.filename, mime, data,
                                scan_status="synthetic" if self.settings.vault_test_scanner else "clean", observe=observe)

    def add_version(self, actor, source, size, filename, mime, data, *, scan_status, verified_restore=False, observe=None):
        request_id = data.upload_id
        with self.owner_operation(actor):
            with self.sessions.begin() as db:
                authenticate(db, actor)
                prior = db.get(DocumentVersion, request_id)
                if prior:
                    if prior.owner_id != actor.user_id or prior.document_id != (data.target_document_id or request_id):
                        raise AuthError(409, "upload_id_conflict")
                    if prior.encryption_status != "available":
                        raise AuthError(409, "upload_pending")
                    self.document(db, actor, prior.document_id)
                    return {"id": prior.document_id, "version_id": prior.id, "replayed": True}
                fingerprint = self.keys.fingerprint(actor.user_id)
                while block := source.read(256 * 1024):
                    fingerprint.update(block)
                source.seek(0)
                if not verified_restore and data.duplicate == "reject":
                    duplicate = db.scalar(select(DocumentVersion.id).join(Document, Document.id == DocumentVersion.document_id).where(
                        DocumentVersion.owner_id == actor.user_id, DocumentVersion.encryption_status == "available",
                        Document.deleted_at.is_(None), DocumentVersion.content_lookup_digest == fingerprint.digest(),
                    ).limit(1))
                    if duplicate:
                        raise AuthError(409, "duplicate_document")
                if self.disk_usage(db, actor) + size + HEADER.size + TAG_SIZE > self.settings.vault_quota_bytes:
                    raise AuthError(413, "vault_quota_exceeded")
                if data.target_document_id:
                    row = self.document(db, actor, data.target_document_id, lock=True)
                else:
                    row = db.get(Document, request_id)
                    if row is not None and (row.owner_id != actor.user_id or row.status != "pending" or row.deleted_at is not None):
                        raise AuthError(409, "upload_id_conflict")
                    if row is None:
                        row = Document(id=request_id, owner_id=actor.user_id, status="pending",
                                       title_ciphertext=self.ciphertext(actor, request_id, "title", data.title))
                        db.add(row)
                    self.set_details(db, actor, row, data)
                identifier = row.id
            if observe is not None:
                observe("encrypting")
            version = self.encrypted.create_version(actor, identifier, source, size, filename=filename, mime=mime,
                                                    version_id=request_id, note=data.note, scan_status=scan_status)
            with self.sessions.begin() as db:
                row = self.owned(db, Document, actor, identifier, lock=True)
                row.updated_at = utcnow()
                self.event(db, actor, identifier, "document_version_created" if data.target_document_id else "document_uploaded")
            return {"id": identifier, "version_id": version, "replayed": False}

    def version_data(self, actor, version):
        return {
            "id": version.id, "number": version.version_number, "mime": version.mime_type,
            "size": version.size_bytes, "created_at": version.uploaded_at, "scan_status": version.scan_status,
            "filename": self.decode(actor, version.id, "original_filename", version.original_filename_ciphertext),
            "note": self.decode(actor, version.id, "version_note", version.note_ciphertext) if version.note_ciphertext else "",
        }

    def simple(self, actor, row, version, favourite):
        return {
            "id": row.id, "title": self.decode(actor, row.id, "title", row.title_ciphertext),
            "folder_id": row.folder_id, "category_id": row.category_id, "expires_on": row.expires_on,
            "document_date": row.document_date, "created_at": row.created_at, "updated_at": row.updated_at,
            "deleted_at": row.deleted_at, "favourite": favourite, "version": version.version_number,
            "version_id": version.id, "mime": version.mime_type, "size": version.size_bytes, "encrypted": True,
        }

    def library(self, actor, *, view, sort, search, folder, category, tag, mime, favourite,
                uploaded_from, uploaded_to, document_from, document_to, expiry_from, expiry_to, page):
        with self.sessions() as db:
            authenticate(db, actor)
            owner = actor.user_id
            favourites = select(DocumentFavorite.document_id).where(DocumentFavorite.owner_id == owner)
            is_favourite = Document.id.in_(favourites)
            latest = select(DocumentVersion.id).where(
                DocumentVersion.owner_id == owner, DocumentVersion.document_id == Document.id,
                DocumentVersion.encryption_status == "available",
            ).order_by(DocumentVersion.version_number.desc()).limit(1).correlate(Document).scalar_subquery()
            filters = [Document.owner_id == owner, Document.status == "available",
                       Document.deleted_at.is_not(None) if view == "trash" else Document.deleted_at.is_(None)]
            if folder:
                self.owned(db, Folder, actor, folder)
                filters.append(Document.folder_id == folder)
            if category:
                filters.append(Document.category_id == category)
            if tag:
                self.owned(db, Tag, actor, tag)
                filters.append(Document.id.in_(select(DocumentTag.document_id).where(DocumentTag.owner_id == owner, DocumentTag.tag_id == tag)))
            if mime:
                filters.append(DocumentVersion.mime_type == mime)
            if view == "favourites" or favourite:
                filters.append(is_favourite)
            for column, start, end in (
                (func.date(Document.created_at), uploaded_from, uploaded_to),
                (Document.document_date, document_from, document_to), (Document.expires_on, expiry_from, expiry_to),
            ):
                if start:
                    filters.append(column >= start)
                if end:
                    filters.append(column <= end)
            query = select(Document, DocumentVersion, is_favourite).join(DocumentVersion, DocumentVersion.id == latest).where(*filters)
            order = {
                "newest": Document.created_at.desc(), "oldest": Document.created_at.asc(),
                "size": DocumentVersion.size_bytes.desc(), "modified": Document.updated_at.desc(),
                "name": Document.created_at.desc(),
            }
            query = query.order_by(order["modified" if view == "recent" else sort], Document.id)
            start = (page-1) * 20
            if search or sort == "name":
                rows = db.execute(query.limit(MAX_SEARCH+1)).all()
                if len(rows) > MAX_SEARCH:
                    raise AuthError(422, "narrow_vault_search")
                items = [self.simple(actor, *entry) for entry in rows]
                needle = search.casefold()
                items = [item for item in items if needle in item["title"].casefold()]
                if sort == "name":
                    items.sort(key=lambda item: item["title"].casefold())
                return {"items": items[start:start+20], "more": len(items) > start+20}
            rows = db.execute(query.offset(start).limit(21)).all()
            return {"items": [self.simple(actor, *entry) for entry in rows[:20]], "more": len(rows) > 20}

    def detail(self, actor, identifier):
        with self.sessions.begin() as db:
            authenticate(db, actor)
            row = self.document(db, actor, identifier)
            versions = db.scalars(select(DocumentVersion).where(
                DocumentVersion.document_id == identifier, DocumentVersion.owner_id == actor.user_id,
                DocumentVersion.encryption_status == "available",
            ).order_by(DocumentVersion.version_number.desc()).limit(100)).all()
            if not versions:
                raise AuthError(404, "vault_item_unavailable")
            fav = db.scalar(select(DocumentFavorite.id).where(DocumentFavorite.owner_id == actor.user_id,
                 DocumentFavorite.document_id == identifier))
            result = self.simple(actor, row, versions[0], fav is not None)
            result.update({"description": "", "issuer": ""})
            if row.details_ciphertext:
                result.update(json.loads(self.decode(actor, identifier, "details", row.details_ciphertext)))
            result["tags"] = list(db.scalars(select(DocumentTag.tag_id).where(
                DocumentTag.owner_id == actor.user_id, DocumentTag.document_id == identifier)))
            result["versions"] = [self.version_data(actor, v) for v in versions]
            result["insights"] = metadata_insights(result, utcnow().date())
            result["activity"] = [{"event": entry.event_code, "at": entry.created_at} for entry in db.scalars(
                select(AuditLog).where(AuditLog.actor_id == actor.user_id, AuditLog.resource_kind == "document",
                AuditLog.resource_id == identifier).order_by(AuditLog.created_at.desc()).limit(30))]
            self.event(db, actor, identifier, "document_viewed")
            return result

    def apply_category(self, actor, identifier, code):
        with self.owner_operation(actor), self.sessions.begin() as db:
            authenticate(db, actor)
            row = self.document(db, actor, identifier, lock=True)
            title = self.decode(actor, row.id, "title", row.title_ciphertext)
            if row.category_id is not None or category_hint(title) != code:
                raise AuthError(409, "category_suggestion_changed")
            category = db.scalar(select(Category.id).where(Category.code == code))
            if category is None:
                raise AuthError(409, "category_unavailable")
            row.category_id = category
            row.updated_at = utcnow()
            self.event(db, actor, identifier, "document_category_applied")
            return {"category_id": category}

    def edit(self, actor, identifier, data):
        with self.owner_operation(actor), self.sessions.begin() as db:
            authenticate(db, actor)
            row = self.document(db, actor, identifier, lock=True)
            moved = row.folder_id != data.folder_id
            self.set_details(db, actor, row, data)
            row.updated_at = utcnow()
            self.event(db, actor, identifier, "document_moved" if moved else "document_metadata_updated")

    def get_version(self, actor, doc_id, version_id):
        with self.sessions() as db:
            authenticate(db, actor)
            self.document(db, actor, doc_id)
            version = self.owned(db, DocumentVersion, actor, version_id)
            if version.document_id != doc_id or version.encryption_status != "available":
                raise AuthError(404, "vault_item_unavailable")
            return self.version_data(actor, version)

    def catalog(self, actor):
        with self.sessions() as db:
            authenticate(db, actor)
            owner = actor.user_id
            folders = db.scalars(select(Folder).where(Folder.owner_id == owner, Folder.deleted_at.is_(None))
                                 .order_by(Folder.created_at).limit(MAX_FOLDERS)).all()
            counts = dict(db.execute(select(Document.folder_id, func.count()).where(Document.owner_id == owner,
                Document.deleted_at.is_(None), Document.status == "available").group_by(Document.folder_id)).all())
            tags = db.scalars(select(Tag).where(Tag.owner_id == owner).order_by(Tag.created_at).limit(200))
            categories = db.scalars(select(Category).order_by(Category.label))
            status = upload_status(self.settings, self.keys)
            return {
                "folders": [{"id": row.id, "parent_id": row.parent_id, "count": counts.get(row.id, 0),
                             "name": self.decode(actor, row.id, "folder_name", row.name_ciphertext)} for row in folders],
                "tags": [{"id": row.id, "name": self.decode(actor, row.id, "tag_name", row.name_ciphertext)} for row in tags],
                "categories": [{"id": row.id, "name": row.label, "code": row.code} for row in categories],
                "upload_status": status,
                "uploads_enabled": status in {"ready", "synthetic_ready"},
                "max_file_bytes": self.settings.vault_max_file_bytes,
            }

    def folder(self, actor, data=None, identifier=None):
        with self.owner_operation(actor), self.sessions.begin() as db:
            authenticate(db, actor)
            folders = {row.id: row for row in db.scalars(select(Folder).where(
                Folder.owner_id == actor.user_id, Folder.deleted_at.is_(None)).limit(MAX_FOLDERS+1))}
            if identifier and identifier not in folders:
                raise AuthError(404, "vault_item_unavailable")
            if data is None:
                row = folders[identifier]
                # Retain folder row so an archived document can restore to the vault root.
                if any(other.parent_id == identifier for other in folders.values()) or db.scalar(
                   select(Document.id).where(Document.owner_id == actor.user_id, Document.folder_id == identifier,
                                             Document.deleted_at.is_(None)).limit(1)):
                    raise AuthError(409, "folder_not_empty")
                row.deleted_at = utcnow()
                return row.id
            if identifier is None and len(folders) >= MAX_FOLDERS:
                raise AuthError(409, "folder_limit")
            row = folders.get(identifier) or Folder(id=uuid4(), owner_id=actor.user_id)
            if data.parent_id and data.parent_id not in folders:
                raise AuthError(404, "vault_item_unavailable")
            parents = {key: value.parent_id for key, value in folders.items()}
            parents[row.id] = data.parent_id
            for key in parents:
                seen = set()
                while key is not None:
                    if key in seen or len(seen) >= 8:
                        raise AuthError(422, "invalid_folder_nesting")
                    seen.add(key)
                    key = parents.get(key)
            row.parent_id = data.parent_id
            row.name_ciphertext = self.ciphertext(actor, row.id, "folder_name", data.name)
            db.add(row)
            return row.id

    def tag(self, actor, data=None, identifier=None):
        with self.owner_operation(actor), self.sessions.begin() as db:
            authenticate(db, actor)
            row = self.owned(db, Tag, actor, identifier) if identifier else Tag(id=uuid4(), owner_id=actor.user_id)
            if data is None:
                if db.scalar(select(DocumentTag.id).where(DocumentTag.owner_id == actor.user_id,
                                                             DocumentTag.tag_id == identifier).limit(1)):
                    raise AuthError(409, "tag_in_use")
                db.delete(row)
            else:
                digest = self.keys.tag_fingerprint(actor.user_id, data.name)
                if db.scalar(select(Tag.id).where(Tag.owner_id == actor.user_id, Tag.label_lookup_digest == digest,
                                                  Tag.id != row.id)):
                    raise AuthError(409, "duplicate_tag")
                if identifier is None and db.scalar(select(func.count()).select_from(Tag).where(Tag.owner_id == actor.user_id)) >= 200:
                    raise AuthError(409, "tag_limit")
                row.label_lookup_digest = digest
                row.name_ciphertext = self.ciphertext(actor, row.id, "tag_name", data.name)
                db.add(row)
            return row.id

    def step(self, actor, identifier, action, *, folder=None, confirmed=False):
        discarded = []
        try:
            with self.owner_operation(actor), self.sessions.begin() as db:
                authenticate(db, actor)
                row = self.document(db, actor, identifier, trash=action in {"restore", "purge"}, lock=True)
                if action == "trash":
                    from sqlalchemy import update
                    from app.models.sharing import (
                        DocumentAccessGrant,
                        SharedLink,
                    )

                    timestamp = utcnow()
                    row.deleted_at = timestamp

                    for model in (
                        DocumentAccessGrant,
                        SharedLink,
                    ):
                        db.execute(
                            update(model).where(
                                model.owner_id == actor.user_id,
                                model.document_id == identifier,
                                model.revoked_at.is_(None),
                            ).values(revoked_at=timestamp)
                        )

                    from app.models.operations import (
                        EmergencyAccessGrant,
                        EmergencyAccessRequest,
                    )

                    emergency_grant_ids = select(
                        EmergencyAccessGrant.id
                    ).where(
                        EmergencyAccessGrant.owner_id == actor.user_id,
                        EmergencyAccessGrant.document_id == identifier,
                    )

                    db.execute(
                        update(EmergencyAccessGrant).where(
                            EmergencyAccessGrant.owner_id == actor.user_id,
                            EmergencyAccessGrant.document_id == identifier,
                            EmergencyAccessGrant.revoked_at.is_(None),
                        ).values(revoked_at=timestamp)
                    )

                    db.execute(
                        update(EmergencyAccessRequest).where(
                            EmergencyAccessRequest.owner_id == actor.user_id,
                            EmergencyAccessRequest.grant_id.in_(
                                emergency_grant_ids
                            ),
                            EmergencyAccessRequest.status.in_(
                                ["pending", "approved"]
                            ),
                        ).values(
                            status="revoked",
                            revoked_at=timestamp,
                        )
                    )

                elif action == "restore":
                    row.deleted_at = None
                    if row.folder_id:
                        record = db.get(Folder, row.folder_id)
                        if record is None or record.deleted_at:
                            row.folder_id = None
                elif action == "purge":
                    if not confirmed:
                        raise AuthError(400, "confirm_purge")
                    discarded = db.scalars(select(DocumentVersion.storage_object_id).where(
                        DocumentVersion.owner_id == actor.user_id, DocumentVersion.document_id == identifier,
                        DocumentVersion.encryption_status.in_(["available", "pending"]))).all()
                    db.delete(row)
                elif action == "move":
                    if folder and self.owned(db, Folder, actor, folder).deleted_at:
                        raise AuthError(404, "vault_item_unavailable")
                    row.folder_id = folder
                elif action == "favourite":
                    db.execute(insert(DocumentFavorite).values(owner_id=actor.user_id, document_id=identifier)
                               .on_conflict_do_nothing(index_elements=["owner_id", "document_id"]))
                elif action == "unfavourite":
                    db.execute(delete(DocumentFavorite).where(DocumentFavorite.owner_id == actor.user_id,
                                                               DocumentFavorite.document_id == identifier))
                row.updated_at = utcnow()
                self.event(db, actor, identifier, "document_" + action)
        except DatabaseIntegrityError:
            raise AuthError(409, "vault_item_in_use") from None
        pending = 0
        for object_id in discarded:
            try:
                self.encrypted.store.objects.delete(object_id)
            except FileNotFoundError:
                continue
            except (ValueError, OSError):
                pending += 1
        return {"cleanup_pending": pending}

    def statistics(self, actor):
        with self.sessions() as db:
            authenticate(db, actor)
            owner = actor.user_id
            current = [Document.owner_id == owner, Document.deleted_at.is_(None), Document.status == "available"]
            used = self.disk_usage(db, actor)
            total = db.scalar(select(func.count()).select_from(Document).where(*current))
            versions = db.scalar(select(func.count()).select_from(DocumentVersion).where(
                DocumentVersion.owner_id == owner, DocumentVersion.encryption_status == "available"))
            folder_count = db.scalar(select(func.count()).select_from(Folder).where(Folder.owner_id == owner, Folder.deleted_at.is_(None)))
            fav = db.scalar(select(func.count()).select_from(DocumentFavorite).join(Document, Document.id == DocumentFavorite.document_id)
                            .where(*current, DocumentFavorite.owner_id == owner))
            trash = db.scalar(select(func.coalesce(func.sum(DocumentVersion.ciphertext_size), 0)).join(
                Document, Document.id == DocumentVersion.document_id).where(
                Document.owner_id == owner, DocumentVersion.owner_id == owner, Document.deleted_at.is_not(None)))
            distribution = db.execute(select(Category.label, func.count()).select_from(Document)
                .outerjoin(Category, Category.id == Document.category_id).where(*current).group_by(Category.label)).all()
            return {"documents": total, "versions": versions, "folders": folder_count, "favourites": fav,
                    "used": used, "quota": self.settings.vault_quota_bytes, "remaining": max(0, self.settings.vault_quota_bytes-used),
                    "trash_bytes": trash, "categories": [{"name": label or "Uncategorised", "count": n} for label,n in distribution]}
