from uuid import UUID, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.reminders import Notification

from test_document_sharing import (
    sharing_setup,
    create_grant,
    grant_path,
    request,
)
from test_zzzzz_finance import finance_app
from test_zzz_vault import environment

def notification_id(data, event, resource):
    return uuid5(
        UUID(data["recipient_id"]),
        f"sharing/{event}/{resource}",
    )

def inbox(browser, state="all"):
    response = browser.client.get(
        "/api/v1/notifications",
        params={"state": state},
    )
    assert response.status_code == 200, response.text
    return response.json()["items"]

def action(browser, identifier, operation):
    return browser.client.post(
        f"/api/v1/notifications/{identifier}/action",
        headers={
            "Origin": "https://testserver",
            "X-CSRF-Token": browser.csrf,
        },
        json={"action": operation},
    )

def test_encrypted_sharing_notification(sharing_setup):
    data = sharing_setup

    created = create_grant(data)
    assert created.status_code == 201

    grant_id = created.json()["id"]

    identifier = notification_id(
        data, "document_share_created", grant_id
    )

    with Session(data["engine"]) as db:
        row = db.get(Notification, identifier)

        assert row is not None
        assert row.owner_id == UUID(data["recipient_id"])
        assert row.notification_type == "sharing_event"
        assert row.delivered_at is not None
        assert row.occurrence_id is None
        assert row.payload_ciphertext

        ciphertext = bytes(row.payload_ciphertext)

        assert b"Document shared with you" not in ciphertext
        assert b"document_share_created" not in ciphertext
        assert b"/app/sharing/incoming" not in ciphertext

    notes = inbox(data["recipient"])

    matches = [
        item for item in notes
        if item["id"] == str(identifier)
    ]

    assert len(matches) == 1
    assert matches[0]["title"] == "Document shared with you"
    assert matches[0]["kind"] == "document_share_created"
    assert matches[0]["module"] == "sharing"
    assert matches[0]["link"] == "/app/sharing/incoming"

    for account in ("owner", "stranger"):
        assert str(identifier) not in {
            item["id"] for item in inbox(data[account])
        }

def test_notification_actions_and_isolation(sharing_setup):
    data = sharing_setup

    created = create_grant(data)
    assert created.status_code == 201

    identifier = notification_id(
        data,
        "document_share_created",
        created.json()["id"],
    )

    denied = action(data["stranger"], identifier, "read")
    assert denied.status_code == 404

    with Session(data["engine"]) as db:
        assert db.get(Notification, identifier).read_at is None

    result = action(data["recipient"], identifier, "read")
    assert result.status_code == 200, result.text

    with Session(data["engine"]) as db:
        assert db.get(Notification, identifier).read_at is not None

    result = action(data["recipient"], identifier, "unread")
    assert result.status_code == 200, result.text

    with Session(data["engine"]) as db:
        assert db.get(Notification, identifier).read_at is None

    result = action(data["recipient"], identifier, "archive")
    assert result.status_code == 200, result.text

    assert str(identifier) in {
        item["id"] for item in inbox(data["recipient"], "archived")
    }

    result = action(data["recipient"], identifier, "restore")
    assert result.status_code == 200, result.text

    with Session(data["engine"]) as db:
        assert db.get(Notification, identifier).archived_at is None

def test_revocation_notification_deduplication(sharing_setup):
    data = sharing_setup

    created = create_grant(data)
    assert created.status_code == 201

    grant_id = created.json()["id"]
    path = grant_path(data, grant_id)

    for _ in range(2):
        response = request(data["owner"], "DELETE", path)
        assert response.status_code == 200

    identifier = notification_id(
        data, "document_share_revoked", grant_id
    )

    with Session(data["engine"]) as db:
        rows = db.scalars(
            select(Notification).where(
                Notification.owner_id == UUID(data["recipient_id"]),
                Notification.dedupe_key == identifier,
            )
        ).all()

        assert len(rows) == 1
        assert rows[0].id == identifier

    matches = [
        item for item in inbox(data["recipient"])
        if item["id"] == str(identifier)
    ]

    assert len(matches) == 1
    assert matches[0]["kind"] == "document_share_revoked"
