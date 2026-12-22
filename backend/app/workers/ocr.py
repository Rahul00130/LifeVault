"""Dedicated native OCR scheduler. PostgreSQL owns job durability and locking."""
import logging
import signal

from apscheduler.schedulers.blocking import BlockingScheduler
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.database import postgres_engine, runtime_sessions
from app.core.settings import Settings
from app.services.documents.vault import Vault
from app.services.encryption.documents import EncryptedDocuments
from app.services.encryption.keys import WindowsKeys
from app.services.encryption.storage import EncryptedStore
from app.services.ocr.jobs import Jobs
from app.services.ocr.provider import OCRFailure

logger = logging.getLogger("lifevault.ocr")


def build(settings):
    if settings.local_mode != "off":
        settings = settings.model_copy(update={"ocr_tesseract_executable": None, "ocr_tessdata_directory": None})
    if not settings.database_url or not settings.document_key_root:
        raise ValueError("OCR worker requires a runtime database URL and document keys")
    engine = postgres_engine(settings.database_url.get_secret_value())
    db = runtime_sessions(engine)
    keys = WindowsKeys(settings.document_key_root)
    encrypted = EncryptedDocuments(db, keys, EncryptedStore(settings.local_storage_root))
    return Jobs(Vault(engine, db, encrypted, keys, settings))


def main():
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, signal.default_int_handler)
    try:
        jobs = build(Settings())
    except (ValueError, OSError):
        raise SystemExit("OCR worker configuration unavailable") from None

    def poll():
        try:
            jobs.tick()
        except Exception as exc:
            logger.error("ocr_tick_failed [%s]", type(exc).__name__)

    scheduler = BlockingScheduler(timezone="UTC")
    scheduler.add_job(poll, "interval", seconds=3, max_instances=1, coalesce=True, misfire_grace_time=10)
    try:
        # Keep this connection for the process lifetime. The per-job lock remains
        # a second boundary if the connection disappears during processing.
        with jobs.engine.connect() as coordinator:
            coordinator.execute(text("SELECT request_session_id FROM lifevault.ocr_jobs LIMIT 0"))
            if not coordinator.scalar(text("SELECT pg_try_advisory_lock(607127)")):
                raise SystemExit("An OCR worker is already running for this database.")
            coordinator.commit()
            try:
                languages = ", ".join(jobs.provider.languages())
            except OCRFailure:
                languages = ""
            print("OCR worker ready. Raster languages: " + (languages or "unavailable"), flush=True)
            try:
                scheduler.start()
            except KeyboardInterrupt:
                if scheduler.running:
                    scheduler.shutdown(wait=True)
    except SQLAlchemyError as exc:
        if getattr(exc.orig, "sqlstate", None) == "42703":
            raise SystemExit("OCR migration 20261212_05 is required.") from None
        raise SystemExit("OCR worker could not access PostgreSQL.") from None
    finally:
        jobs.engine.dispose()


if __name__ == "__main__":
    main()
