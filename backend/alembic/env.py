"""Apply versioned DDL using the dedicated migration role and schema."""

from alembic import context
from sqlalchemy import make_url, text

from app.core.database import postgres_engine
from app.core.settings import Settings
from app.core.migration_settings import MigrationSettings
from app.models import Base
from app.models.base import SCHEMA

settings = Settings()
migration_url = MigrationSettings().migration_database_url
if migration_url is None:
    raise RuntimeError("Set MIGRATION_DATABASE_URL in the ignored .env.migration file.")
url = make_url(migration_url.get_secret_value())
if (
    url.drivername != "postgresql+psycopg"
    or url.username != "lifevault_migrator"
    or not url.database
    or not (url.database == "lifevault" or url.database.startswith("lifevault_test_"))
):
    raise RuntimeError("Expected the LifeVault migration role and a dedicated LifeVault database.")
if settings.database_url is not None:
    runtime_url = make_url(settings.database_url.get_secret_value())
    if (url.host, url.port or 5432, url.database) != (
        runtime_url.host, runtime_url.port or 5432, runtime_url.database,
    ):
        raise RuntimeError("Runtime and migration URLs must address the same PostgreSQL database.")
command = getattr(context.config.cmd_opts, "cmd", ())
name = command[0].__name__ if command else ""
if name == "downgrade" and (context.is_offline_mode() or not url.database.startswith("lifevault_test_")):
    raise RuntimeError("Downgrade is restricted to live disposable lifevault_test_ databases.")

def include_name(name, type_, parent_names):
    return name == SCHEMA if type_ == "schema" else True

options = dict(
    target_metadata=Base.metadata,
    version_table_schema=SCHEMA,
    include_schemas=True,
    include_name=include_name,
    compare_type=True,
    compare_server_default=True,
)

if context.is_offline_mode():
    context.configure(dialect_name="postgresql", literal_binds=True, **options)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = postgres_engine(url, statement_timeout_ms=60000)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, **options)
            with context.begin_transaction():
                allowed = connection.scalar(text("""
                    SELECT current_user = 'lifevault_migrator'
                        AND current_database() = :database
                        AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole
                                 OR r.rolreplication OR r.rolbypassrls)
                        AND n.nspowner = r.oid
                    FROM pg_roles r CROSS JOIN pg_namespace n
                    WHERE r.rolname = current_user AND n.nspname = 'lifevault'
                """), {"database": url.database})
                if allowed is not True:
                    raise RuntimeError("Migration login must own the lifevault schema and have restricted cluster privileges.")
                connection.execute(text("SET LOCAL lock_timeout = '5s'"))
                connection.execute(text("SELECT pg_advisory_xact_lock(202602, 1)"))
                preflight = context.config.attributes.get("preflight")
                if preflight is not None:
                    preflight(connection)
                context.run_migrations()
    finally:
        engine.dispose()
