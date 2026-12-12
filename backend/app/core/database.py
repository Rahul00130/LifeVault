from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import URL, create_engine, make_url, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool


def postgres_engine(
    url: str | URL, *, pooled: bool = False, statement_timeout_ms: int = 3000,
) -> Engine:
    parsed = make_url(url)
    if parsed.drivername != "postgresql+psycopg" or not parsed.host or not parsed.database:
        raise ValueError("Expected a PostgreSQL psycopg URL with a host and database")
    if not isinstance(statement_timeout_ms, int) or statement_timeout_ms < 1:
        raise ValueError("Statement timeout must be a positive number of milliseconds")
    pool_options = (
        dict(pool_size=3, max_overflow=1, pool_timeout=4, pool_pre_ping=True, pool_recycle=900)
        if pooled else dict(poolclass=NullPool)
    )
    return create_engine(
        parsed, hide_parameters=True, **pool_options,
        connect_args={
            "connect_timeout": 10 if pooled else 3,
            "options": f"-c timezone=UTC -c statement_timeout={statement_timeout_ms}",
        },
    )


def runtime_sessions(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


@contextmanager
def transaction(sessions: sessionmaker[Session]) -> Iterator[Session]:
    with sessions.begin() as session:
        yield session


def check_database(url: str, *, verify_native_role: bool = False) -> None:
    target = make_url(url)
    engine = postgres_engine(target)
    try:
        with engine.connect() as connection:
            if connection.scalar(text("SELECT 1")) != 1:
                raise RuntimeError("Unexpected database probe result")
            if verify_native_role:
                database, role = connection.execute(
                    text("SELECT current_database(), current_user")
                ).one()
                if (database, role) != (target.database, target.username):
                    raise PermissionError("Unexpected database or application login")
                restricted = connection.scalar(text("""
                    SELECT NOT (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication
                                OR rolbypassrls
                                OR pg_has_role((SELECT datdba FROM pg_database
                                                 WHERE datname = current_database()), 'MEMBER')
                                OR has_database_privilege(current_database(), 'CREATE')
                                OR EXISTS (SELECT 1 FROM pg_roles owner
                                           WHERE owner.rolname = 'lifevault_migrator'
                                             AND pg_has_role(owner.oid, 'MEMBER'))
                                OR has_schema_privilege('lifevault', 'CREATE'))
                           AND has_schema_privilege('lifevault', 'USAGE')
                    FROM pg_roles WHERE rolname = current_user
                """))
                if restricted is not True:
                    raise PermissionError("Application role or schema permissions are incorrect")
    finally:
        engine.dispose()
