"""Explicit setup and read-only preflight for isolated sharing tests."""

import os
import re

from sqlalchemy import make_url, select, text

from app.core.database import postgres_engine
from app.core.seed_reference import REFERENCE, seed


def browser_url(*, migrate=False):
    role = "lifevault_migrator" if migrate else "lifevault_app"
    url = make_url(os.environ["MIGRATION_DATABASE_URL" if migrate else "DATABASE_URL"])
    if not (
        os.environ.get("APP_ENV") == "test"
        and all(os.environ.get(flag) == "1" for flag in (
            "LIFEVAULT_SHARING_E2E", "LIFEVAULT_TEST_POSTGRES", "LIFEVAULT_SCHEMA_TEST"
        ))
        and url.drivername == "postgresql+psycopg"
        and url.username == role
        and url.host == "127.0.0.1"
        and url.port in (55432, 55433, 55434)
        and str(url.port) == os.environ.get("LIFEVAULT_BROWSER_PORT", "55433")
        and not url.query
        and re.fullmatch(r"lifevault_test_browser_[a-f0-9]{8}", url.database or "")
        and url.database == os.environ.get("LIFEVAULT_BROWSER_DATABASE")
    ):
        raise SystemExit("Unsafe sharing browser environment.")
    return url


def verify_identity(connection, url):
    identity = connection.execute(text(
        "SELECT current_database(), current_user, inet_server_port(), host(inet_server_addr())"
    )).one()
    if tuple(identity) != (url.database, url.username, url.port, url.host):
        raise SystemExit("Browser database identity mismatch.")


def preflight():
    url = browser_url()
    engine = postgres_engine(url)
    try:
        with engine.connect() as connection:
            verify_identity(connection, url)
            for model, entries in REFERENCE.items():
                if dict(entries).keys() - set(connection.scalars(select(model.code))):
                    raise SystemExit(
                        f"Missing browser reference data in {model.__tablename__}. "
                        "Run python -m app.core.browser_reference with both test URLs."
                    )
    finally:
        engine.dispose()


if __name__ == "__main__":
    browser_url()
    url = browser_url(migrate=True)
    seed(url, verify_identity)
    preflight()
