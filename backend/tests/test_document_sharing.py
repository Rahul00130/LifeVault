
import os
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from sqlalchemy import create_engine, make_url
from sqlalchemy.orm import Session

from app.api.v1.sharing import router
from app.models.sharing import DocumentAccessGrant
from app.services.encryption.documents import utcnow

from test_z_authentication import Browser, onboard, login
from test_zzzzz_finance import finance_app
from test_zzz_vault import (
    environment,
    call,
    upload,
    synthetic_png,
)


@pytest.fixture
def sharing_setup(finance_app):
    app, settings, auth = finance_app

    api = app.app.app

    assert isinstance(api, FastAPI)
    registered_paths = api.openapi()["paths"]
    for expected_route in router.routes:
        for method in expected_route.methods:
            assert method.lower() in registered_paths.get(
                expected_route.path, {}
            ), f"Missing route: {method} {expected_route.path}"

    def account():
        client = Browser(app)
        email = onboard(client, auth.mail_directory)
        assert login(client, email).status_code == 200
        return client, email

    owner, owner_email = account()
    recipient, recipient_email = account()
    stranger, stranger_email = account()

    url = make_url(os.environ["DATABASE_URL"])

    assert url.host == "127.0.0.1"
    assert url.port in (55432, 55433, 55434)
    assert str(url.port) == os.getenv("LIFEVAULT_FAMILY_TEST_PORT", "55433")
    assert url.username == "lifevault_app" and not url.query
    assert url.database == "lifevault_test_family_phase12"

    engine = create_engine(url)

    try:
        owner_response = owner.client.get("/api/v1/auth/me")
        recipient_response = recipient.client.get("/api/v1/auth/me")

        assert owner_response.status_code == 200
        assert recipient_response.status_code == 200

        owner_id = UUID(owner_response.json()["id"])
        recipient_id = UUID(recipient_response.json()["id"])

        assert owner_id != recipient_id
        assert owner_response.json()["email"] == owner_email
        assert recipient_response.json()["email"] == recipient_email

        assert owner_id is not None
        assert recipient_id is not None

        result = upload(owner, synthetic_png())

        assert result.status_code == 201, result.text

        yield {
            "owner": owner,
            "recipient": recipient,
            "stranger": stranger,
            "owner_id": str(owner_id),
            "recipient_id": str(recipient_id),
            "document_id": result.json()["id"],
            "version_id": result.json()["version_id"],
            "engine": engine,
        }

    finally:
        engine.dispose()


def request(browser, method, path, **kwargs):
    return browser.client.request(
        method,
        "/api/v1/sharing" + path,
        headers={
            "Origin": "https://testserver",
            "X-CSRF-Token": browser.csrf,
        },
        **kwargs,
    )


def create_grant(data, **extra):
    payload = {
        "recipient_id": data["recipient_id"],
        "permission": "view",
    }

    payload.update(extra)

    return request(
        data["owner"],
        "POST",
        "/documents/" + data["document_id"] + "/grants",
        json=payload,
    )


def grant_path(data, grant_id):
    return (
        "/documents/"
        + data["document_id"]
        + "/grants/"
        + grant_id
    )


def test_grant_creation_and_visibility(sharing_setup):
    data = sharing_setup

    response = create_grant(data)

    assert response.status_code == 201, response.text

    grant = response.json()

    assert grant["permission"] == "view"
    assert grant["status"] == "active"

    outgoing = request(data["owner"], "GET", "/outgoing")
    incoming = request(data["recipient"], "GET", "/incoming")
    stranger = request(data["stranger"], "GET", "/incoming")

    assert outgoing.status_code == 200
    assert incoming.status_code == 200
    assert stranger.status_code == 200

    assert grant["id"] in {
        item["id"] for item in outgoing.json()["items"]
    }

    assert grant["id"] in {
        item["id"] for item in incoming.json()["items"]
    }

    assert stranger.json()["items"] == []

    assert "no-store" in incoming.headers["cache-control"]


def test_duplicate_and_invalid_grants(sharing_setup):
    data = sharing_setup

    assert create_grant(data).status_code == 201
    assert create_grant(data).status_code == 409

    assert create_grant(
        data, recipient_id=data["owner_id"]
    ).status_code == 422

    assert create_grant(
        data, recipient_id=str(uuid4())
    ).status_code == 404

    assert create_grant(
        data, permission="admin"
    ).status_code == 422

    assert create_grant(
        data, expires_hours=-1
    ).status_code == 422


def test_unauthorized_creation_and_revocation(sharing_setup):
    data = sharing_setup

    endpoint = (
        "/documents/" + data["document_id"] + "/grants"
    )

    result = request(
        data["stranger"],
        "POST",
        endpoint,
        json={"recipient_id": data["recipient_id"]},
    )

    assert result.status_code == 404

    response = create_grant(data)

    assert response.status_code == 201

    path = grant_path(data, response.json()["id"])

    assert request(
        data["recipient"], "DELETE", path
    ).status_code == 404

    assert request(
        data["stranger"], "DELETE", path
    ).status_code == 404

    assert request(
        data["owner"], "DELETE", path
    ).status_code == 200

    assert request(
        data["recipient"], "GET", "/incoming"
    ).json()["items"] == []


def test_csrf_protection(sharing_setup):
    data = sharing_setup

    response = data["owner"].client.post(
        "/api/v1/sharing/documents/"
        + data["document_id"]
        + "/grants",
        json={"recipient_id": data["recipient_id"]},
    )

    assert response.status_code == 403


def test_expired_grant_renewal(sharing_setup):
    data = sharing_setup

    response = create_grant(data, expires_hours=1)

    assert response.status_code == 201

    identifier = UUID(response.json()["id"])

    with Session(data["engine"]) as db:
        row = db.get(DocumentAccessGrant, identifier)

        row.created_at = utcnow() - timedelta(hours=3)
        row.expires_at = utcnow() - timedelta(hours=1)

        db.commit()

    incoming = request(
        data["recipient"], "GET", "/incoming"
    )

    assert incoming.json()["items"] == []

    renewed = create_grant(data, expires_hours=24)

    assert renewed.status_code == 201, renewed.text
    assert renewed.json()["id"] != str(identifier)

    with Session(data["engine"]) as db:
        old = db.get(DocumentAccessGrant, identifier)
        assert old.revoked_at is not None


def test_trash_restore_revokes_sharing(sharing_setup):
    data = sharing_setup

    response = create_grant(data)

    assert response.status_code == 201

    identifier = UUID(response.json()["id"])

    trashed = call(
        data["owner"],
        "POST",
        "/bulk",
        json={
            "ids": [data["document_id"]],
            "action": "trash",
        },
    )

    assert trashed.status_code == 200
    assert trashed.json()["results"][0]["ok"]

    with Session(data["engine"]) as db:
        row = db.get(DocumentAccessGrant, identifier)
        assert row.revoked_at is not None

    restored = call(
        data["owner"],
        "POST",
        "/bulk",
        json={
            "ids": [data["document_id"]],
            "action": "restore",
        },
    )

    assert restored.status_code == 200
    assert restored.json()["results"][0]["ok"]

    incoming = request(
        data["recipient"], "GET", "/incoming"
    )

    assert incoming.json()["items"] == []

    fresh = create_grant(data)

    assert fresh.status_code == 201


def test_grant_does_not_bypass_owner_vault(sharing_setup):
    data = sharing_setup

    assert create_grant(
        data, permission="download"
    ).status_code == 201

    endpoint = "/documents/" + data["document_id"]

    assert call(
        data["recipient"], "GET", endpoint
    ).status_code == 404

    version = endpoint + "/versions/" + data["version_id"]

    assert call(
        data["recipient"], "GET", version + "/download"
    ).status_code == 404

    assert call(
        data["recipient"], "GET", version + "/preview"
    ).status_code == 404


def test_default_grant_binds_document_version(sharing_setup):
    data = sharing_setup

    response = create_grant(data)

    assert response.status_code == 201, response.text
    assert response.json()["version_id"] == data["version_id"]


def test_explicit_version_binding(sharing_setup):
    data = sharing_setup

    response = create_grant(
        data,
        version_id=data["version_id"],
    )

    assert response.status_code == 201, response.text
    assert response.json()["version_id"] == data["version_id"]


def test_unknown_version_rejected(sharing_setup):
    data = sharing_setup

    response = create_grant(
        data,
        version_id=str(uuid4()),
    )

    assert response.status_code == 404

    outgoing = request(data["owner"], "GET", "/outgoing")

    assert outgoing.status_code == 200
    assert outgoing.json()["items"] == []


def test_cross_document_version_rejected(sharing_setup):
    data = sharing_setup

    second = upload(
        data["stranger"],
        synthetic_png(),
        title="Separate synthetic document",
    )

    assert second.status_code == 201, second.text

    response = create_grant(
        data,
        version_id=second.json()["version_id"],
    )

    assert response.status_code == 404

    valid = create_grant(
        data,
        version_id=data["version_id"],
    )

    assert valid.status_code == 201, valid.text


def shared_delivery_path(data, grant_id, action, version_id=None):
    return (
        "/grants/" + grant_id
        + "/documents/" + data["document_id"]
        + "/versions/" + (version_id or data["version_id"])
        + "/" + action
    )

def test_shared_preview_delivery(sharing_setup):
    data = sharing_setup

    created = create_grant(data)
    assert created.status_code == 201, created.text

    grant_id = created.json()["id"]

    response = request(
        data["recipient"],
        "GET",
        shared_delivery_path(data, grant_id, "preview"),
    )

    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "image/png"
    assert response.content.startswith(bytes.fromhex("89504e470d0a1a0a"))
    assert "no-store" in response.headers["cache-control"]

def test_view_grant_cannot_download(sharing_setup):
    data = sharing_setup

    created = create_grant(data)
    assert created.status_code == 201, created.text

    response = request(
        data["recipient"],
        "GET",
        shared_delivery_path(
            data,
            created.json()["id"],
            "download",
        ),
    )

    assert response.status_code == 404

def test_shared_download_delivery(sharing_setup):
    data = sharing_setup

    created = create_grant(data, permission="download")
    assert created.status_code == 201, created.text

    response = request(
        data["recipient"],
        "GET",
        shared_delivery_path(
            data,
            created.json()["id"],
            "download",
        ),
    )

    assert response.status_code == 200, response.text
    assert response.content == synthetic_png()
    assert "attachment" in response.headers["content-disposition"]
    assert "no-store" in response.headers["cache-control"]

def test_stranger_cannot_access_shared_version(sharing_setup):
    data = sharing_setup

    created = create_grant(data, permission="download")
    assert created.status_code == 201, created.text

    for action in ("preview", "download"):
        response = request(
            data["stranger"],
            "GET",
            shared_delivery_path(
                data,
                created.json()["id"],
                action,
            ),
        )

        assert response.status_code == 404

def test_revoked_grant_cannot_deliver(sharing_setup):
    data = sharing_setup

    created = create_grant(data, permission="download")
    assert created.status_code == 201, created.text

    grant_id = created.json()["id"]

    revoked = request(
        data["owner"],
        "DELETE",
        grant_path(data, grant_id),
    )

    assert revoked.status_code in (200, 204)

    for action in ("preview", "download"):
        response = request(
            data["recipient"],
            "GET",
            shared_delivery_path(data, grant_id, action),
        )

        assert response.status_code == 404

def test_shared_wrong_version_denied(sharing_setup):
    data = sharing_setup

    created = create_grant(data, permission="download")
    assert created.status_code == 201, created.text

    response = request(
        data["recipient"],
        "GET",
        shared_delivery_path(
            data,
            created.json()["id"],
            "download",
            version_id=str(uuid4()),
        ),
    )

    assert response.status_code == 404


def test_future_private_version_isolation(sharing_setup):
    from io import BytesIO
    from PIL import Image

    data = sharing_setup

    created = create_grant(data, permission="download")
    assert created.status_code == 201, created.text

    grant_id = created.json()["id"]
    original_version = data["version_id"]

    buffer = BytesIO()
    Image.new("RGB", (40, 30), (10, 20, 30)).save(
        buffer, "PNG"
    )

    second = upload(
        data["owner"],
        buffer.getvalue(),
        title="Private updated document",
        target_document_id=data["document_id"],
        duplicate="copy",
    )

    assert second.status_code == 201, second.text

    new_version = second.json()["version_id"]

    assert new_version != original_version

    for action in ("preview", "download"):
        denied = request(
            data["recipient"],
            "GET",
            shared_delivery_path(
                data,
                grant_id,
                action,
                version_id=new_version,
            ),
        )

        assert denied.status_code == 404

    original = request(
        data["recipient"],
        "GET",
        shared_delivery_path(
            data,
            grant_id,
            "download",
            version_id=original_version,
        ),
    )

    assert original.status_code == 200
    assert original.content == synthetic_png()


def test_expired_grant_cannot_deliver(sharing_setup):
    from datetime import timedelta

    data = sharing_setup

    created = create_grant(
        data,
        permission="download",
        expires_hours=1,
    )

    assert created.status_code == 201, created.text

    grant_id = created.json()["id"]

    with Session(data["engine"]) as db:
        grant = db.get(
            DocumentAccessGrant,
            UUID(grant_id),
        )

        assert grant is not None

        now = utcnow()

        grant.created_at = now - timedelta(hours=3)
        grant.expires_at = now - timedelta(hours=1)

        db.commit()

    for action in ("preview", "download"):
        response = request(
            data["recipient"],
            "GET",
            shared_delivery_path(
                data,
                grant_id,
                action,
            ),
        )

        assert response.status_code == 404


def test_unverified_scan_blocks_shared_delivery(sharing_setup):
    from app.models.documents import DocumentVersion

    data = sharing_setup

    created = create_grant(
        data,
        permission="download",
    )

    assert created.status_code == 201, created.text

    grant_id = created.json()["id"]

    with Session(data["engine"]) as db:
        version = db.get(
            DocumentVersion,
            UUID(data["version_id"]),
        )

        assert version is not None
        version.scan_status = "unverified"

        db.commit()

    for action in ("preview", "download"):
        response = request(
            data["recipient"],
            "GET",
            shared_delivery_path(
                data,
                grant_id,
                action,
            ),
        )

        assert response.status_code == 404


def test_shared_delivery_access_audit(sharing_setup):
    from sqlalchemy import select
    from app.models.sharing import ShareAccessEvent

    data = sharing_setup

    created = create_grant(
        data,
        permission="download",
    )

    assert created.status_code == 201, created.text

    grant_id = created.json()["id"]

    for action in ("preview", "download"):
        response = request(
            data["recipient"],
            "GET",
            shared_delivery_path(
                data,
                grant_id,
                action,
            ),
        )

        assert response.status_code == 200

    with Session(data["engine"]) as db:
        events = db.scalars(
            select(ShareAccessEvent).where(
                ShareAccessEvent.grant_id == UUID(grant_id),
                ShareAccessEvent.outcome == "granted",
            )
        ).all()

        assert len(events) == 2

        assert {event.action for event in events} == {
            "view",
            "download",
        }

        for event in events:
            assert event.owner_id == UUID(data["owner_id"])
            assert event.actor_id == UUID(data["recipient_id"])
            assert event.shared_link_id is None


def test_trash_blocks_shared_delivery(sharing_setup):
    data = sharing_setup

    created = create_grant(
        data,
        permission="download",
    )

    assert created.status_code == 201, created.text

    grant_id = created.json()["id"]

    trashed = call(
        data["owner"],
        "POST",
        "/bulk",
        json={
            "ids": [data["document_id"]],
            "action": "trash",
        },
    )

    assert trashed.status_code == 200
    assert trashed.json()["results"][0]["ok"] is True

    for action in ("preview", "download"):
        response = request(
            data["recipient"],
            "GET",
            shared_delivery_path(
                data,
                grant_id,
                action,
            ),
        )

        assert response.status_code == 404
