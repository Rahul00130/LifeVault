"""Browser setup must reject unsafe targets before any seed write."""

from unittest.mock import Mock

import pytest

from app.core.browser_reference import browser_url, verify_identity


@pytest.fixture
def target(monkeypatch):
    database = "lifevault_test_browser_0123abcd"
    monkeypatch.setenv("APP_ENV", "test")
    for flag in ("LIFEVAULT_SHARING_E2E", "LIFEVAULT_TEST_POSTGRES", "LIFEVAULT_SCHEMA_TEST"):
        monkeypatch.setenv(flag, "1")
    monkeypatch.setenv("LIFEVAULT_BROWSER_DATABASE", database)
    monkeypatch.delenv("LIFEVAULT_BROWSER_PORT", raising=False)
    url = f"postgresql+psycopg://lifevault_app@127.0.0.1:55433/{database}"
    monkeypatch.setenv("DATABASE_URL", url)
    return url


@pytest.mark.parametrize("old,new", [
    ("55433", "5432"), ("55433", "55432"), ("127.0.0.1", "localhost"),
    ("lifevault_app", "lifevault_migrator"), ("lifevault_test_browser_0123abcd", "lifevault"),
    ("0123abcd", "fedcba98"), ("0123abcd", "0123abcd?port=5432"),
])
def test_reject_unsafe_browser_url(target, monkeypatch, old, new):
    monkeypatch.setenv("DATABASE_URL", target.replace(old, new))
    with pytest.raises(SystemExit):
        browser_url()


def test_verify_connected_identity(target):
    url = browser_url()
    connection = Mock()
    result = connection.execute.return_value.one
    result.return_value = (url.database, url.username, url.port, url.host)
    verify_identity(connection, url)
    result.return_value = ("lifevault", url.username, url.port, url.host)
    with pytest.raises(SystemExit):
        verify_identity(connection, url)
