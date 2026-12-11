from datetime import timezone

import pytest
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.schedulers.blocking import BlockingScheduler
from sqlalchemy import create_engine

from app.core.database import postgres_engine
from app.workers.scheduler import create_scheduler


def test_scheduler_uses_persistent_postgresql_store_without_starting():
    engine = postgres_engine("postgresql+psycopg://synthetic@127.0.0.1/lifevault")
    try:
        scheduler = create_scheduler(engine)
        assert isinstance(scheduler, BlockingScheduler)
        assert scheduler.timezone == timezone.utc
        assert not scheduler.running
        store = scheduler._jobstores["default"]
        assert isinstance(store, SQLAlchemyJobStore)
        assert store.jobs_t.fullname == "lifevault.scheduler_jobs"
    finally:
        engine.dispose()


def test_scheduler_rejects_non_postgres_engine():
    with pytest.raises(ValueError):
        create_scheduler(create_engine("sqlite://"))
