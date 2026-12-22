import os

import pytest
from sqlalchemy import create_engine, make_url, text


@pytest.fixture
def isolated_rotation_database():
    raw = os.environ.get("LIFEVAULT_ROTATION_DATABASE_URL")

    if not raw:
        pytest.fail(
            "Configure LIFEVAULT_ROTATION_DATABASE_URL "
            "with a fresh, migrated disposable rotation database."
        )

    url = make_url(raw)
    main = make_url(os.environ["DATABASE_URL"])

    assert url.host in {"127.0.0.1", "localhost", "::1"}
    assert url.database.startswith("lifevault_test_rotation_")
    assert url.username == "lifevault_app"
    assert url.database != main.database

    engine = create_engine(url)

    try:
        with engine.connect() as connection:
            assert connection.scalar(
                text("SELECT current_database()")
            ) == url.database

            assert connection.scalar(
                text("SELECT count(*) FROM lifevault.users")
            ) == 0, "Rotation database must be fresh."

            assert connection.scalar(
                text("SELECT count(*) FROM lifevault.document_version_keys")
            ) == 0, "Rotation database contains existing keys."

        yield url

    finally:
        engine.dispose()
