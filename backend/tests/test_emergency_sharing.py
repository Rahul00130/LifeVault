from uuid import uuid4

import pytest

from app.api.v1.emergency import router

from test_document_sharing import (
    sharing_setup,
    request,
)

from test_zzzzz_finance import finance_app

from test_zzz_vault import (
    environment,
    synthetic_png,
)

@pytest.fixture
def emergency_setup(sharing_setup):
    data = sharing_setup

    app = data["owner"].client.app
    api = app.app.app

    registered_paths = api.openapi()["paths"]
    for expected_route in router.routes:
        for method in expected_route.methods:
            assert method.lower() in registered_paths.get(
                expected_route.path, {}
            ), f"Missing route: {method} {expected_route.path}"

    return data

def emergency_request(browser, method, path, **kwargs):
    return request(
        browser,
        method,
        "/emergency" + path,
        **kwargs,
    )

def create_grant(data, **extra):
    payload = {
        "grantee_id": data["recipient_id"],
        "permission": "view",
        "wait_seconds": 3600,
        "expires_hours": 24,
        "version_id": data["version_id"],
    }

    payload.update(extra)

    return emergency_request(
        data["owner"],
        "POST",
        "/documents/" + data["document_id"] + "/grants",
        json=payload,
    )

def create_access_request(data, grant_id):
    return emergency_request(
        data["recipient"],
        "POST",
        "/requests",
        json={"grant_id": grant_id},
    )

def review(data, request_id, decision="approve"):
    return emergency_request(
        data["owner"],
        "POST",
        "/requests/" + request_id + "/review",
        json={"decision": decision},
    )

def access_path(data, request_id, action):
    return (
        "/requests/" + request_id
        + "/documents/" + data["document_id"]
        + "/versions/" + data["version_id"]
        + "/" + action
    )

def approved_request(data, permission="view"):
    from unittest.mock import patch
    from app.services.sharing import emergency

    # Create a historical pending request. Review and delivery use the real clock.
    clock = emergency.utcnow
    with patch.object(emergency, "utcnow", side_effect=lambda: clock() - timedelta(hours=2)):
        grant, result = historical_request(data, permission)
    request_id = result.json()["id"]
    approval = review(data, request_id)
    assert approval.status_code == 200, approval.text
    assert approval.json()["status"] == "approved"
    return grant.json()["id"], request_id


def historical_request(data, permission):
    grant = create_grant(
        data, permission=permission
    )

    assert grant.status_code == 201, grant.text

    result = create_access_request(
        data, grant.json()["id"]
    )

    assert result.status_code == 201, result.text

    return grant, result



def test_emergency_grant_creation(emergency_setup):
    data = emergency_setup

    result = create_grant(data)

    assert result.status_code == 201, result.text

    grant = result.json()

    assert grant["status"] == "active"
    assert grant["permission"] == "view"
    assert grant["owner_id"] == data["owner_id"]
    assert grant["grantee_id"] == data["recipient_id"]
    assert grant["version_id"] == data["version_id"]

def test_emergency_duplicate_grant(emergency_setup):
    data = emergency_setup

    assert create_grant(data).status_code == 201

    assert create_grant(data).status_code == 409

def test_emergency_self_grant_denied(emergency_setup):
    data = emergency_setup

    response = create_grant(
        data,
        grantee_id=data["owner_id"],
    )

    assert response.status_code in {400, 422}

def test_emergency_unknown_contact_denied(emergency_setup):
    data = emergency_setup

    response = create_grant(
        data,
        grantee_id=str(uuid4()),
    )

    assert response.status_code == 404

def test_emergency_grant_visibility(emergency_setup):
    data = emergency_setup

    result = create_grant(data)

    assert result.status_code == 201, result.text

    grant_id = result.json()["id"]

    outgoing = emergency_request(
        data["owner"],
        "GET",
        "/grants?direction=outgoing",
    )

    incoming = emergency_request(
        data["recipient"],
        "GET",
        "/grants?direction=incoming",
    )

    stranger = emergency_request(
        data["stranger"],
        "GET",
        "/grants?direction=incoming",
    )

    assert outgoing.status_code == 200
    assert incoming.status_code == 200
    assert stranger.status_code == 200

    assert grant_id in {
        item["id"]
        for item in outgoing.json()["items"]
    }

    assert grant_id in {
        item["id"]
        for item in incoming.json()["items"]
    }

    assert stranger.json()["items"] == []

    assert "no-store" in incoming.headers["cache-control"]

def test_emergency_unauthorized_grant_creation(emergency_setup):
    data = emergency_setup

    response = emergency_request(
        data["stranger"],
        "POST",
        "/documents/" + data["document_id"] + "/grants",
        json={
            "grantee_id": data["recipient_id"],
            "wait_seconds": 3600,
        },
    )

    assert response.status_code == 404



def test_emergency_request_creation(emergency_setup):
    data = emergency_setup

    grant = create_grant(data)

    assert grant.status_code == 201, grant.text

    grant_id = grant.json()["id"]

    result = create_access_request(data, grant_id)

    assert result.status_code == 201, result.text

    row = result.json()

    assert row["status"] == "pending"
    assert row["grant_id"] == grant_id
    assert row["requester_id"] == data["recipient_id"]
    assert row["reviewed_at"] is None

def test_emergency_duplicate_request(emergency_setup):
    data = emergency_setup

    grant = create_grant(data)

    assert grant.status_code == 201

    grant_id = grant.json()["id"]

    assert create_access_request(
        data, grant_id
    ).status_code == 201

    assert create_access_request(
        data, grant_id
    ).status_code == 409

def test_emergency_early_approval_denied(emergency_setup):
    data = emergency_setup

    grant = create_grant(
        data,
        wait_seconds=3600,
    )

    assert grant.status_code == 201, grant.text

    result = create_access_request(
        data, grant.json()["id"]
    )

    assert result.status_code == 201, result.text

    approval = review(
        data, result.json()["id"]
    )

    assert approval.status_code == 409

def test_emergency_requester_cannot_approve(emergency_setup):
    data = emergency_setup

    grant = create_grant(data)

    assert grant.status_code == 201

    result = create_access_request(
        data, grant.json()["id"]
    )

    assert result.status_code == 201

    request_id = result.json()["id"]

    approval = emergency_request(
        data["recipient"],
        "POST",
        "/requests/" + request_id + "/review",
        json={"decision": "approve"},
    )

    assert approval.status_code == 404

def test_emergency_owner_approval(emergency_setup):
    data = emergency_setup

    grant_id, request_id = approved_request(data)

    result = emergency_request(
        data["recipient"],
        "GET",
        "/requests?direction=submitted",
    )

    assert result.status_code == 200

    row = next(
        item for item in result.json()["items"]
        if item["id"] == request_id
    )

    assert row["status"] == "approved"
    assert row["grant_id"] == grant_id
    assert row["reviewed_by_id"] == data["owner_id"]

def test_emergency_owner_rejection(emergency_setup):
    data = emergency_setup

    grant = create_grant(data)

    assert grant.status_code == 201

    result = create_access_request(
        data, grant.json()["id"]
    )

    assert result.status_code == 201

    request_id = result.json()["id"]

    denial = review(
        data, request_id, "deny"
    )

    assert denial.status_code == 200, denial.text
    assert denial.json()["status"] == "denied"

    assert review(
        data, request_id
    ).status_code == 409

def test_emergency_stranger_request_denied(emergency_setup):
    data = emergency_setup

    grant = create_grant(data)

    assert grant.status_code == 201

    response = emergency_request(
        data["stranger"],
        "POST",
        "/requests",
        json={"grant_id": grant.json()["id"]},
    )

    assert response.status_code == 404



def test_emergency_pending_preview_denied(emergency_setup):
    data = emergency_setup

    grant = create_grant(data)

    assert grant.status_code == 201

    result = create_access_request(
        data, grant.json()["id"]
    )

    assert result.status_code == 201

    response = emergency_request(
        data["recipient"],
        "GET",
        access_path(
            data, result.json()["id"], "preview"
        ),
    )

    assert response.status_code == 404

def test_emergency_approved_preview(emergency_setup):
    data = emergency_setup

    _, request_id = approved_request(data)

    response = emergency_request(
        data["recipient"],
        "GET",
        access_path(data, request_id, "preview"),
    )

    assert response.status_code == 200, response.text

    assert response.headers["content-type"] == "image/png"

    assert response.content.startswith(
        bytes.fromhex("89504e470d0a1a0a")
    )

    assert "no-store" in response.headers["cache-control"]

def test_emergency_view_only_download_denied(emergency_setup):
    data = emergency_setup

    _, request_id = approved_request(
        data, permission="view"
    )

    response = emergency_request(
        data["recipient"],
        "GET",
        access_path(data, request_id, "download"),
    )

    assert response.status_code == 404

def test_emergency_approved_download(emergency_setup):
    data = emergency_setup

    _, request_id = approved_request(
        data, permission="download"
    )

    response = emergency_request(
        data["recipient"],
        "GET",
        access_path(data, request_id, "download"),
    )

    assert response.status_code == 200, response.text

    assert response.content == synthetic_png()

    assert response.headers["content-type"] == (
        "application/octet-stream"
    )

    assert "attachment" in (
        response.headers["content-disposition"]
    )

    assert "no-store" in response.headers["cache-control"]

def test_emergency_stranger_preview_denied(emergency_setup):
    data = emergency_setup

    _, request_id = approved_request(data)

    response = emergency_request(
        data["stranger"],
        "GET",
        access_path(data, request_id, "preview"),
    )

    assert response.status_code == 404

def test_emergency_wrong_version_denied(emergency_setup):
    data = emergency_setup

    _, request_id = approved_request(data)

    wrong = dict(data)
    wrong["version_id"] = str(uuid4())

    response = emergency_request(
        data["recipient"],
        "GET",
        access_path(wrong, request_id, "preview"),
    )

    assert response.status_code == 404

def test_emergency_revoked_request_denied(emergency_setup):
    data = emergency_setup

    _, request_id = approved_request(data)

    result = emergency_request(
        data["owner"],
        "DELETE",
        "/requests/" + request_id,
    )

    assert result.status_code == 200, result.text

    assert result.json()["status"] == "revoked"

    response = emergency_request(
        data["recipient"],
        "GET",
        access_path(data, request_id, "preview"),
    )

    assert response.status_code == 404

def test_emergency_revoked_grant_denied(emergency_setup):
    data = emergency_setup

    grant_id, request_id = approved_request(data)

    result = emergency_request(
        data["owner"],
        "DELETE",
        "/documents/" + data["document_id"]
        + "/grants/" + grant_id,
    )

    assert result.status_code == 200, result.text

    response = emergency_request(
        data["recipient"],
        "GET",
        access_path(data, request_id, "preview"),
    )

    assert response.status_code == 404



from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.operations import EmergencyAccessRequest
from app.models.documents import DocumentVersion

def test_emergency_expired_request_denied(emergency_setup):
    data = emergency_setup

    _, request_id = approved_request(data)

    with Session(data["engine"]) as db:
        row = db.get(
            EmergencyAccessRequest,
            UUID(request_id),
        )

        assert row is not None

        now = datetime.now(timezone.utc)

        row.created_at = now - timedelta(hours=3)
        row.eligible_at = now - timedelta(hours=2)
        row.reviewed_at = now - timedelta(hours=1)
        row.expires_at = now - timedelta(minutes=1)

        db.commit()

    response = emergency_request(
        data["recipient"],
        "GET",
        access_path(data, request_id, "preview"),
    )

    assert response.status_code == 404

def test_emergency_unverified_scan_denied(emergency_setup):
    data = emergency_setup

    _, request_id = approved_request(data)

    with Session(data["engine"]) as db:
        row = db.get(
            DocumentVersion,
            UUID(data["version_id"]),
        )

        assert row is not None

        row.scan_status = "unverified"

        db.commit()

    response = emergency_request(
        data["recipient"],
        "GET",
        access_path(data, request_id, "preview"),
    )

    assert response.status_code == 404

def test_emergency_stranger_revocation_denied(emergency_setup):
    data = emergency_setup

    grant_id, request_id = approved_request(data)

    response = emergency_request(
        data["stranger"],
        "DELETE",
        "/documents/" + data["document_id"]
        + "/grants/" + grant_id,
    )

    assert response.status_code == 404

    response = emergency_request(
        data["stranger"],
        "DELETE",
        "/requests/" + request_id,
    )

    assert response.status_code == 404

    response = emergency_request(
        data["recipient"],
        "GET",
        access_path(data, request_id, "preview"),
    )

    assert response.status_code == 200
