"""Owner-scoped OCR queue and encrypted review records."""
from dataclasses import asdict
from datetime import timedelta
import json
import logging
from uuid import uuid4

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.models.documents import Document, DocumentVersion, OCRCorrection, OCRJob, OCRResult
from app.models.reminders import BackgroundJob, JobExecution
from app.services.auth.store import AuthError, audit
from app.services.documents.activation import upload_status
from app.services.documents.insights import sensitive_counts
from app.services.encryption.documents import Actor, authenticate, utcnow
from app.services.encryption.engine import AccessDenied, EncryptionError, IntegrityError

from .contracts import ConfirmedField, VerifiedHandoff
from .extraction import RULES, extract, normalized
from .tables import validate_item
from .provider import OCRFailure, Tesseract, pages

ENGINE = "local"
RECIPE = "1"
LOGGER = logging.getLogger("lifevault.ocr")
TERMINAL = {"completed", "failed", "cancelled"}


class Jobs:
    def __init__(self, vault):
        self.db = vault.sessions
        self.engine = vault.engine
        self.keys = vault.keys
        self.encryption = vault.encrypted
        self.settings = vault.settings
        self.provider = Tesseract(self.settings.ocr_tesseract_executable, self.settings.ocr_tessdata_directory)

    def version(self, db, actor, version_id):
        return db.scalar(select(DocumentVersion).join(
            Document, and_(Document.id == DocumentVersion.document_id, Document.owner_id == DocumentVersion.owner_id),
        ).where(DocumentVersion.owner_id == actor.user_id, DocumentVersion.id == version_id,
                Document.deleted_at.is_(None)))

    def eligible(self, version):
        if not version or version.encryption_status != "available":
            return False
        if version.scan_status == "synthetic":
            return self.settings.vault_test_scanner
        return (self.settings.ocr_live_processing and version.scan_status == "clean"
                and upload_status(self.settings, self.keys) == "ready")

    def job(self, db, actor, job_id, *, lock=False):
        query = select(OCRJob).join(DocumentVersion, and_(
            DocumentVersion.id == OCRJob.version_id, DocumentVersion.owner_id == OCRJob.owner_id,
        )).join(Document, and_(Document.id == DocumentVersion.document_id, Document.owner_id == OCRJob.owner_id))
        query = query.where(OCRJob.id == job_id, OCRJob.owner_id == actor.user_id, Document.deleted_at.is_(None))
        row = db.scalar(query.with_for_update(of=OCRJob) if lock else query)
        if row is None:
            raise AuthError(404, "ocr_job_unavailable")
        return row

    def create(self, actor, version_id, language, *, previous=None):
        with self.db.begin() as db:
            recipe = RECIPE
            if previous:
                parent = self.job(db, actor, previous)
                if parent.status not in TERMINAL:
                    raise AuthError(409, "ocr_action_unavailable")
                version_id = parent.version_id
                recipe = f"{RECIPE}:{previous.hex}"
            version = self.version(db, actor, version_id)
            if not version:
                raise AuthError(404, "ocr_version_unavailable")
            if not self.eligible(version):
                raise AuthError(409, "ocr_scan_required")
            if version.mime_type not in {"application/pdf", "image/png", "image/jpeg", "image/webp"}:
                raise AuthError(422, "format_unsupported")
            if version.mime_type != "application/pdf":
                try:
                    installed = self.provider.languages()
                except OCRFailure:
                    raise AuthError(503, "tesseract_unavailable") from None
                if not set(language.split("+")) <= set(installed):
                    raise AuthError(503, "language_unavailable")
            # Serialize admission per user without blocking unrelated owners.
            db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 604))"), {"key": str(actor.user_id)})
            existing = db.scalar(select(OCRJob).where(OCRJob.owner_id == actor.user_id,
                OCRJob.version_id == version_id, OCRJob.engine_code == ENGINE, OCRJob.processing_version == recipe))
            if existing:
                if existing.language != language:
                    raise AuthError(409, "ocr_language_fixed")
                return self.summary(existing)
            queued = db.scalar(select(func.count()).select_from(OCRJob).where(
                OCRJob.owner_id == actor.user_id, OCRJob.status.in_(("queued", "running", "retry"))))
            if queued >= 10:
                raise AuthError(429, "ocr_queue_limit")
            job_id = db.scalar(insert(OCRJob).values(
                id=uuid4(), owner_id=actor.user_id, version_id=version_id, engine_code=ENGINE,
                processing_version=recipe, request_session_id=actor.session_id, language=language,
            ).returning(OCRJob.id))
            audit(db, actor.user_id, "ocr_queued", "allowed")
            return self.summary(self.job(db, actor, job_id))

    def summary(self, row, result=None):
        return {
            "id": row.id, "version_id": row.version_id, "language": row.language,
            "status": "awaiting_review" if result and result.review_status == "pending" else row.status,
            "stage": row.stage, "pages_done": row.pages_done, "pages_total": row.pages_total,
            "attempts": row.attempts, "error": row.error_code, "queued_at": row.queued_at,
            "started_at": row.started_at, "completed_at": row.completed_at, "retry_at": row.retry_at,
            "review_status": result.review_status if result else None,
        }

    def list(self, actor, version_id=None, offset=0):
        with self.db() as db:
            query = select(OCRJob, OCRResult).outerjoin(OCRResult, and_(
                OCRResult.job_id == OCRJob.id, OCRResult.owner_id == OCRJob.owner_id)).join(
                DocumentVersion, and_(DocumentVersion.id == OCRJob.version_id, DocumentVersion.owner_id == OCRJob.owner_id),
            ).join(Document, and_(Document.id == DocumentVersion.document_id, Document.owner_id == OCRJob.owner_id))
            query = query.where(OCRJob.owner_id == actor.user_id, Document.deleted_at.is_(None))
            if version_id:
                query = query.where(OCRJob.version_id == version_id)
            return [self.summary(job, result) for job, result in db.execute(
                query.order_by(OCRJob.queued_at.desc(), OCRJob.id.desc()).offset(offset).limit(40))]

    def payload(self, party, record, purpose, value, *, decrypt=False):
        if decrypt:
            return json.loads(self.keys.metadata(party, record, purpose, value, decrypt=True))
        return self.keys.metadata(party, record, purpose, json.dumps(value, ensure_ascii=False).encode())

    def statistics(self, actor):
        with self.db() as db:
            query = select(OCRJob.status, func.count()).join(DocumentVersion, and_(
                DocumentVersion.id == OCRJob.version_id, DocumentVersion.owner_id == OCRJob.owner_id,
            )).join(Document, and_(Document.id == DocumentVersion.document_id,
                                   Document.owner_id == OCRJob.owner_id)).where(
                OCRJob.owner_id == actor.user_id, Document.deleted_at.is_(None),
            ).group_by(OCRJob.status)
            return dict(db.execute(query).all())

    def result(self, db, row):
        return db.scalar(select(OCRResult).where(OCRResult.owner_id == row.owner_id, OCRResult.job_id == row.id))

    def get(self, actor, job_id):
        with self.db() as db:
            row = self.job(db, actor, job_id)
            version = self.version(db, actor, row.version_id)
            result = self.result(db, row)
            response = self.summary(row, result)
            response["document_id"] = version.document_id if version else None
            response["mime"] = version.mime_type if version else None
            if result:
                response["pages"] = self.payload(row.owner_id, result.id, "ocr_pages", result.extracted_text_ciphertext, decrypt=True)
                for page in response["pages"]:
                    page["sensitive"] = sensitive_counts(page["text"])
                response["extraction"] = self.payload(row.owner_id, result.id, "ocr_fields", result.structured_data_ciphertext, decrypt=True)
                correction = db.scalar(select(OCRCorrection).where(
                    OCRCorrection.owner_id == row.owner_id, OCRCorrection.result_id == result.id,
                ).order_by(OCRCorrection.created_at.desc(), OCRCorrection.id.desc()).limit(1))
                if correction:
                    response["review"] = self.payload(row.owner_id, correction.id, "ocr_correction", correction.revised_data_ciphertext, decrypt=True)
            return response

    def history(self, actor, job_id):
        with self.db() as db:
            row = self.job(db, actor, job_id)
            result = self.result(db, row)
            if not result:
                return []
            entries = db.scalars(select(OCRCorrection).where(
                OCRCorrection.owner_id == row.owner_id, OCRCorrection.result_id == result.id,
            ).order_by(OCRCorrection.created_at.desc(), OCRCorrection.id.desc()).limit(40))
            return [{"at": entry.created_at, **self.payload(
                row.owner_id, entry.id, "ocr_correction", entry.revised_data_ciphertext, decrypt=True,
            )} for entry in entries]

    def change(self, actor, job_id, action):
        with self.db.begin() as db:
            row = self.job(db, actor, job_id, lock=True)
            if action == "cancel" and row.status not in TERMINAL:
                row.status = "cancelled"
                row.stage = None
                row.completed_at = utcnow()
                self.end_attempt(db, row, "expired", "job_cancelled")
            elif action == "retry" and row.status == "retry":
                row.retry_at = utcnow()
                row.request_session_id = actor.session_id
            elif action == "retry" and row.status in {"failed", "cancelled"} and row.attempts < row.max_attempts:
                row.status = "queued"
                row.error_code = None
                row.retry_at = None
                row.completed_at = None
                row.request_session_id = actor.session_id
            else:
                raise AuthError(409, "ocr_action_unavailable")
            audit(db, actor.user_id, "ocr_" + action, "allowed")
            return self.summary(row)

    def review(self, actor, job_id, review):
        with self.db.begin() as db:
            row = self.job(db, actor, job_id, lock=True)
            result = self.result(db, row)
            if not result or result.review_status != "pending":
                raise AuthError(409, "ocr_review_unavailable")
            existing = self.payload(row.owner_id, result.id, "ocr_fields", result.structured_data_ciphertext, decrypt=True)
            if not review.fields.keys() <= existing["fields"].keys() or (
                review.classification and review.classification not in RULES.keys() | {"unknown"}
            ):
                raise AuthError(422, "ocr_review_invalid")
            changes = {}
            items = existing.get("line_items", [])
            edited_items = {}
            for index, edits in review.line_items.items():
                if index >= len(items) or not edits.keys() <= items[index]["values"].keys():
                    raise AuthError(422, "ocr_review_invalid")
                values = items[index]["values"] | edits
                edited_items[index] = {"values": values, "warnings": validate_item(values, normalized)}
            for key, value in review.fields.items():
                standard, status = normalized(value, existing["fields"][key]["type"])
                changes[key] = {"corrected": value, "normalized": standard, "validation": status, "confirmed": True}
            data = {"classification": review.classification or existing["classification"],
                    "fields": changes, "line_items": edited_items, "decision": review.decision}
            if review.decision == "verified":
                version = self.version(db, actor, row.version_id)
                if not version:
                    raise AuthError(404, "ocr_version_unavailable")
                handoff = VerifiedHandoff(document_id=version.document_id, version_id=row.version_id,
                    job_id=row.id, result_id=result.id, classification=data["classification"], fields=[
                        ConfirmedField(name=name, value=change["normalized"], page=original["page"],
                                       evidence=original["evidence"], method=original["method"])
                        for name, change in changes.items()
                        if change["validation"] == "valid" and (original := existing["fields"][name])
                    ])
                data["handoff"] = handoff.model_dump(mode="json")
            entry = uuid4()
            db.add(OCRCorrection(id=entry, owner_id=actor.user_id, editor_id=actor.user_id,
                                 result_id=result.id, revised_data_ciphertext=self.payload(
                                     actor.user_id, entry, "ocr_correction", data)))
            result.review_status = review.decision
            result.verified_at = utcnow() if review.decision == "verified" else None
            audit(db, actor.user_id, "ocr_reviewed", "allowed")
            return self.summary(row, result)

    def tick(self):
        # Session advisory lock limits all worker processes to one active document.
        # Explicit unlock matters if the engine returns this connection to a pool.
        with self.engine.connect() as lock:
            if not lock.scalar(text("SELECT pg_try_advisory_lock(607126)")):
                return
            lock.commit()
            try:
                self.run_one()
            finally:
                lock.execute(text("SELECT pg_advisory_unlock(607126)"))
                lock.commit()

    def run_one(self):
        with self.db.begin() as db:
            row = db.scalar(select(OCRJob).where(
                or_(OCRJob.status.in_(("queued", "running")), and_(OCRJob.status == "retry", OCRJob.retry_at <= utcnow())),
                OCRJob.engine_code == ENGINE,
                or_(OCRJob.processing_version == RECIPE, OCRJob.processing_version.startswith(RECIPE + ":")),
            ).order_by(OCRJob.queued_at, OCRJob.id).limit(1).with_for_update(skip_locked=True))
            if not row:
                return
            if row.attempts >= row.max_attempts:
                row.status, row.stage, row.error_code = "failed", None, "attempt_limit"
                row.completed_at = utcnow()
                self.end_attempt(db, row, "expired", "attempt_limit")
                return
            if row.status == "running":
                self.end_attempt(db, row, "expired", "worker_interrupted")
            row.status, row.stage, row.error_code = "running", "preparing", None
            row.started_at, row.completed_at, row.retry_at = utcnow(), None, None
            row.attempts += 1
            row.pages_done, row.pages_total = 0, None
            job_id, version_id, language = row.id, row.version_id, row.language
            actor = Actor(row.owner_id, row.request_session_id)
            attempt = row.attempts
            ledger = db.scalar(select(BackgroundJob).where(
                BackgroundJob.owner_id == row.owner_id, BackgroundJob.idempotency_key == row.id))
            if ledger is None:
                ledger = BackgroundJob(id=uuid4(), owner_id=row.owner_id, ocr_job_id=row.id, kind="ocr",
                                       idempotency_key=row.id, due_at=row.queued_at)
                db.add(ledger)
                db.flush()
            ledger.status, ledger.attempt_count = "running", attempt
            db.add(JobExecution(owner_id=row.owner_id, job_id=ledger.id, execution_key=uuid4(),
                                attempt_number=attempt, status="running", started_at=row.started_at))

        def state(db):
            active = db.get(OCRJob, job_id, with_for_update=True)
            if not active or active.status != "running" or active.attempts != attempt:
                raise OCRFailure("job_interrupted")
            return active

        def progress(done, total, stage="processing"):
            with self.db.begin() as db:
                active = state(db)
                active.stage, active.pages_done, active.pages_total = stage, done, total

        failure = None
        try:
            with self.db() as db:
                authenticate(db, actor)
                version = self.version(db, actor, version_id)
                if not self.eligible(version):
                    raise OCRFailure("ocr_scan_required")
            with self.encryption.open(actor, version.document_id, version_id) as source:
                recognized = pages(source, version.mime_type, self.provider, language, self.settings.ocr_max_pages, progress)
            progress(len(recognized), len(recognized), "extracting")
            understanding = extract(recognized)
            progress(len(recognized), len(recognized), "validating")
            result_id = uuid4()
            page_records = [asdict(page) for page in recognized]
            for record in page_records:
                record.pop("layout")
            stored_pages = self.payload(actor.user_id, result_id, "ocr_pages", page_records)
            stored_fields = self.payload(actor.user_id, result_id, "ocr_fields", understanding)
            with self.db.begin() as db:
                authenticate(db, actor)
                active = state(db)
                if not self.eligible(self.version(db, actor, version_id)):
                    raise OCRFailure("ocr_scan_required")
                db.add(OCRResult(id=result_id, owner_id=actor.user_id, job_id=job_id, extraction_schema_version=1,
                                 extracted_text_ciphertext=stored_pages, structured_data_ciphertext=stored_fields))
                active.status, active.stage, active.completed_at = "completed", None, utcnow()
                self.end_attempt(db, active, "completed", None)
                audit(db, actor.user_id, "ocr_processed", "allowed")
        except OCRFailure as exc:
            failure = exc
        except AccessDenied:
            failure = OCRFailure("ocr_session_unavailable")
        except IntegrityError:
            failure = OCRFailure("ocr_integrity_failed")
        except (EncryptionError, OSError, SQLAlchemyError, ValueError) as exc:
            LOGGER.warning("ocr_processing_error", extra={"error_type": type(exc).__name__})
            failure = OCRFailure("ocr_processing_failed", retryable=True)
        if failure:
            with self.db.begin() as db:
                try:
                    active = state(db)
                except OCRFailure:
                    return
                active.error_code, active.stage = failure.code, None
                if failure.retryable and active.attempts < active.max_attempts:
                    active.status = "retry"
                    active.retry_at = utcnow() + timedelta(seconds=15 * 2 ** (attempt - 1))
                else:
                    active.status, active.completed_at = "failed", utcnow()
                self.end_attempt(db, active, "failed", failure.code)
                audit(db, actor.user_id, "ocr_failed", "denied")

    def end_attempt(self, db, row, outcome, code):
        ledger = db.scalar(select(BackgroundJob).where(
            BackgroundJob.owner_id == row.owner_id, BackgroundJob.idempotency_key == row.id))
        if not ledger:
            return
        ledger.status, ledger.last_failure_code = row.status, code
        execution = db.scalar(select(JobExecution).where(
            JobExecution.owner_id == row.owner_id, JobExecution.job_id == ledger.id,
            JobExecution.attempt_number == row.attempts, JobExecution.status == "running",
        ))
        if execution:
            execution.status, execution.failure_code, execution.ended_at = outcome, code, utcnow()
