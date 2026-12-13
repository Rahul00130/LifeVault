"""Configuration for a future dedicated scheduler process, never an API startup hook."""

from datetime import timezone

from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.schedulers.blocking import BlockingScheduler
from sqlalchemy.engine import Engine


def create_scheduler(engine: Engine, *, persistent_triggers: bool = True) -> BlockingScheduler:
    if engine.dialect.name != "postgresql":
        raise ValueError("Persistent LifeVault scheduling requires PostgreSQL")
    return BlockingScheduler(
        timezone=timezone.utc,
        jobstores={"default": SQLAlchemyJobStore(
            engine=engine, tableschema="lifevault", tablename="scheduler_jobs",
        )} if persistent_triggers else {},
        job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 300},
    )
