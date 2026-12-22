from contextlib import contextmanager
from unittest.mock import Mock
from uuid import uuid4

import pytest

from app.services.sharing import notifications

class FakeSession:

    def __init__(self):
        self.flushed = False
        self.rolled_back = False

    def flush(self):
        self.flushed = True

    @contextmanager
    def begin_nested(self):
        try:
            yield
        except Exception:
            self.rolled_back = True
            raise

def test_revocation_notification_success(monkeypatch):

    db = FakeSession()

    sender = Mock(return_value=True)

    monkeypatch.setattr(
        notifications,
        "notify_sharing",
        sender,
    )

    result = notifications.notify_revocation(
        db,
        object(),
        uuid4(),
        "document_share_revoked",
        uuid4(),
    )

    assert result is True
    assert db.flushed
    assert not db.rolled_back

    sender.assert_called_once()

def test_revocation_survives_notification_failure(
    monkeypatch,
):

    db = FakeSession()

    monkeypatch.setattr(
        notifications,
        "notify_sharing",
        Mock(
            side_effect=RuntimeError(
                "Synthetic encryption failure"
            )
        ),
    )

    result = notifications.notify_revocation(
        db,
        object(),
        uuid4(),
        "document_share_revoked",
        uuid4(),
    )

    assert result is False
    assert db.flushed
    assert db.rolled_back

def test_revocation_survives_missing_keys():

    db = FakeSession()

    result = notifications.notify_revocation(
        db,
        None,
        uuid4(),
        "emergency_grant_revoked",
        uuid4(),
    )

    assert result is False
    assert db.flushed
    assert db.rolled_back

def test_creation_event_not_allowed_in_revocation():

    db = FakeSession()

    with pytest.raises(ValueError):

        notifications.notify_revocation(
            db,
            object(),
            uuid4(),
            "document_share_created",
            uuid4(),
        )

    assert not db.flushed

def test_primary_database_failure_not_hidden():

    db = FakeSession()

    db.flush = Mock(
        side_effect=RuntimeError(
            "Synthetic database failure"
        )
    )

    with pytest.raises(RuntimeError):

        notifications.notify_revocation(
            db,
            object(),
            uuid4(),
            "document_share_revoked",
            uuid4(),
        )
