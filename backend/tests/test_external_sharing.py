from test_zzz_vault import environment
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.public_sharing import router
from app.models.sharing import SharedLink
from app.services.sharing.links import token_digest

from test_document_sharing import sharing_setup, request
from test_zzzzz_finance import finance_app
from test_zzz_vault import synthetic_png

def create_link(data, **extra):
    payload = {
        "permission": "view",
        "expires_hours": 24,
    }

    payload.update(extra)

    return request(
        data["owner"],
        "POST",
        "/documents/" + data["document_id"] + "/links",
        json=payload,
    )

def public_request(data, action, token, password=None):
    app = data["owner"].client.app

    api = app.app.app

    registered_paths = api.openapi()["paths"]
    for expected_route in router.routes:
        for method in expected_route.methods:
            assert method.lower() in registered_paths.get(
                expected_route.path, {}
            ), f"Missing route: {method} {expected_route.path}"

    client = TestClient(
        app,
        base_url="https://testserver",
    )

    try:
        return client.post(
            "/api/v1/public/sharing/" + action,
            headers={"Origin": "https://testserver"},
            json={
                "token": token,
                "password": password,
                "page": 1,
            },
        )
    finally:
        client.close()

def test_external_link_creation(sharing_setup):
    data = sharing_setup

    result = create_link(data)

    assert result.status_code == 201, result.text

    link = result.json()

    assert len(link["token"]) == 43

    assert link["version_id"] == data["version_id"]

    assert link["status"] == "active"

    with Session(data["engine"]) as db:
        row = db.scalar(
            select(SharedLink).where(
                SharedLink.token_digest ==
                token_digest(link["token"])
            )
        )

        assert row is not None

        assert row.access_count == 0

    listing = request(
        data["owner"],
        "GET",
        "/links",
    )

    assert listing.status_code == 200

    for item in listing.json()["items"]:
        assert "token" not in item
        assert "token_digest" not in item
        assert "access_password_hash" not in item

def test_external_preview_without_login(sharing_setup):
    data = sharing_setup

    result = create_link(data)

    assert result.status_code == 201

    token = result.json()["token"]

    response = public_request(
        data,
        "preview",
        token,
    )

    assert response.status_code == 200

    assert response.headers["content-type"] == "image/png"

    assert response.content.startswith(
        bytes.fromhex("89504e470d0a1a0a")
    )

    assert "no-store" in response.headers["cache-control"]

def test_external_view_cannot_download(sharing_setup):
    data = sharing_setup

    result = create_link(data)

    assert result.status_code == 201

    response = public_request(
        data,
        "download",
        result.json()["token"],
    )

    assert response.status_code == 404

def test_external_password_protection(sharing_setup):
    data = sharing_setup

    password = "Synthetic-Share-Password-2026"

    result = create_link(
        data,
        password=password,
    )

    assert result.status_code == 201

    token = result.json()["token"]

    assert public_request(
        data, "preview", token
    ).status_code == 404

    assert public_request(
        data, "preview", token, "incorrect-password"
    ).status_code == 404

    assert public_request(
        data, "preview", token, password
    ).status_code == 200

def test_external_single_access_limit(sharing_setup):
    data = sharing_setup

    result = create_link(
        data,
        max_access_count=1,
    )

    assert result.status_code == 201

    token = result.json()["token"]

    assert public_request(
        data, "preview", token
    ).status_code == 200

    assert public_request(
        data, "preview", token
    ).status_code == 404

def test_external_revocation(sharing_setup):
    data = sharing_setup

    result = create_link(data)

    assert result.status_code == 201

    link = result.json()

    endpoint = (
        "/documents/"
        + data["document_id"]
        + "/links/"
        + link["id"]
    )

    assert request(
        data["stranger"],
        "DELETE",
        endpoint,
    ).status_code == 404

    assert request(
        data["owner"],
        "DELETE",
        endpoint,
    ).status_code == 200

    assert public_request(
        data,
        "preview",
        link["token"],
    ).status_code == 404
