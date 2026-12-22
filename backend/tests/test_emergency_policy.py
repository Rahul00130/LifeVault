from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.core.emergency_policy import valid_window
from app.schemas.sharing import EmergencyGrantInput


@pytest.mark.parametrize("wait", [0, 1, 3599, False, 604801])
def test_reject_invalid_wait(wait):
    with pytest.raises(ValidationError, match="wait_seconds"):
        EmergencyGrantInput(grantee_id=uuid4(), wait_seconds=wait)


def test_review_window_enforces_full_grant_delay():
    created = datetime.now(UTC)
    request = SimpleNamespace(created_at=created, eligible_at=created + timedelta(hours=1))
    grant = EmergencyGrantInput(grantee_id=uuid4(), wait_seconds=3600)
    assert valid_window(grant, request)
    assert not valid_window(SimpleNamespace(wait_seconds=0), request)
    assert not valid_window(SimpleNamespace(wait_seconds=3601), request)
