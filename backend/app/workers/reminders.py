"""Dedicated scheduler and outbox worker entry points for native LifeVault."""
from argparse import ArgumentParser
import logging
import signal
from uuid import UUID

from sqlalchemy import select, text

from app.core.auth_settings import AuthSettings
from app.core.database import postgres_engine, runtime_sessions
from app.core.settings import Settings
from app.models.identity import User
from app.services.documents.vault import Vault
from app.services.encryption.documents import Actor, EncryptedDocuments
from app.services.encryption.keys import WindowsKeys
from app.services.encryption.storage import EncryptedStore
from app.services.reminders.delivery import CaptureProvider, Delivery, SMTPProvider
from app.services.reminders.store import now_utc
from .scheduler import create_scheduler

logger=logging.getLogger("lifevault.reminders")


class Automation:
    def __init__(self,engine,settings,mail):
        self.db=runtime_sessions(engine)
        keys=WindowsKeys(settings.document_key_root)
        store=EncryptedStore(settings.local_storage_root)
        self.vault=Vault(engine,self.db,EncryptedDocuments(self.db,keys,store),keys,settings)
        self.provider=SMTPProvider(mail) if settings.reminder_smtp_enabled and settings.app_env!="test" else CaptureProvider(mail)
        self.cursor=None

    def tick(self,mode):
        with self.db() as db:
            query=select(User.id).where(User.status=="active",User.email_verified_at.is_not(None)).order_by(User.id).limit(12)
            if self.cursor:
                query=query.where(User.id>self.cursor)
            owners=db.scalars(query).all()
        self.cursor=owners[-1] if len(owners)==12 else None
        for owner in owners:
            service=Delivery(Actor(owner,UUID(int=0)),self.vault)
            try:
                if mode=="schedule":
                    service.reconcile()
                    service.publish()
                    service.digest()
                else:
                    for _ in range(4):
                        if not service.email(self.provider):
                            break
            except Exception as error:
                logger.warning("reminder_iteration_failed [%s]",type(error).__name__)


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=("schedule","delivery"))
    args=parser.parse_args()
    settings=Settings()
    if not settings.database_url or not settings.document_key_root:
        raise SystemExit("Set the LifeVault database URL and document key registry before starting reminders.")
    engine=postgres_engine(settings.database_url.get_secret_value(),pooled=True,statement_timeout_ms=15000)
    lock_id=9 if args.mode=="schedule" else 10
    try:
        with engine.connect() as lock:
            if not lock.scalar(text("SELECT pg_try_advisory_lock(202609,:worker)"),{"worker":lock_id}):
                raise SystemExit("Another LifeVault reminder process holds this worker lock.")
            lock.commit()
            lock.execute(text("SELECT archived_at FROM lifevault.notifications LIMIT 0"))
            lock.execute(text("SELECT settings_ciphertext FROM lifevault.notification_preferences LIMIT 0"))
            lock.commit()
            worker=Automation(engine,settings,AuthSettings())
            scheduler=create_scheduler(engine,persistent_triggers=False)
            def run():
                # Check the lock session before any new work. A dropped session stops scheduling.
                try:
                    lock.exec_driver_sql("SELECT 1")
                    lock.commit()
                except Exception:
                    scheduler.shutdown(wait=False)
                    return
                try:
                    worker.tick(args.mode)
                except Exception as error:
                    logger.warning("reminder_tick_failed [%s]",type(error).__name__)
            def terminate(*_):
                if scheduler.running:
                    scheduler.shutdown(wait=True)
            for event in (signal.SIGINT,signal.SIGTERM):
                signal.signal(event,terminate)
            if hasattr(signal,"SIGBREAK"):
                signal.signal(signal.SIGBREAK,terminate)
            scheduler.add_job(run,"interval",id="lifevault.reminders."+args.mode,
                              seconds=20 if args.mode=="schedule" else 12,next_run_time=now_utc())
            print("LifeVault reminder "+args.mode+" worker ready.",flush=True)
            scheduler.start()
    finally:
        engine.dispose()


if __name__=="__main__":
    main()
