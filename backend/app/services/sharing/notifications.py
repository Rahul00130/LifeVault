import json
from datetime import UTC, datetime
from uuid import uuid5

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.models.identity import User
from app.models.reminders import (
    Notification,
    NotificationChannel,
)

EVENTS = {
    "document_share_created": (
        "Document shared with you",
        "/app/sharing/incoming",
    ),
    "document_share_revoked": (
        "Document access revoked",
        "/app/sharing/incoming",
    ),
    "emergency_request_created": (
        "New emergency access request",
        "/app/sharing/emergency",
    ),
    "emergency_request_approved": (
        "Emergency access approved",
        "/app/sharing/emergency",
    ),
    "emergency_request_denied": (
        "Emergency access denied",
        "/app/sharing/emergency",
    ),
    "emergency_request_revoked": (
        "Emergency access request revoked",
        "/app/sharing/emergency",
    ),
    "emergency_grant_revoked": (
        "Emergency authorization revoked",
        "/app/sharing/emergency",
    ),
    "family_invitation_accepted": (
        "Family invitation accepted",
        "/app/sharing/family",
    ),
    "family_permission_granted": (
        "Family profile permission granted",
        "/app/sharing/profiles",
    ),
    "family_permission_revoked": (
        "Family profile permission revoked",
        "/app/sharing/profiles",
    ),
}

def notify_sharing(
    db,
    keys,
    recipient_id,
    event,
    resource_id,
):
    if event not in EVENTS:
        raise ValueError("Unsupported sharing event")

    recipient = db.scalar(
        select(User.id).where(
            User.id == recipient_id,
            User.status == "active",
            User.email_verified_at.is_not(None),
        )
    )

    if recipient is None:
        return False

    channel_id = db.scalar(
        select(NotificationChannel.id).where(
            NotificationChannel.code == "in_app"
        )
    )

    if channel_id is None:
        raise RuntimeError(
            "In-app notification channel unavailable"
        )

    identifier = uuid5(
        recipient_id,
        f"sharing/{event}/{resource_id}",
    )

    title, link = EVENTS[event]

    payload = {
        "title": title,
        "module": "sharing",
        "priority": (
            "high"
            if event.startswith("emergency_")
            else "normal"
        ),
        "kind": event,
        "link": link,
    }

    ciphertext = keys.metadata(
        recipient_id,
        identifier,
        "reminder_notification",
        json.dumps(
            payload,
            ensure_ascii=False,
        ).encode("utf-8"),
    )

    timestamp = datetime.now(UTC)

    statement = (
        insert(Notification)
        .values(
            id=identifier,
            owner_id=recipient_id,
            occurrence_id=None,
            channel_id=channel_id,
            notification_type="sharing_event",
            payload_ciphertext=ciphertext,
            dedupe_key=identifier,
            created_at=timestamp,
            delivered_at=timestamp,
        )
        .on_conflict_do_nothing(
            index_elements=[
                "owner_id",
                "dedupe_key",
            ]
        )
    )

    db.execute(statement)

    return True


def notify_revocation(
    db,
    keys,
    recipient_id,
    event,
    resource_id,
):
    import logging

    allowed = {
        "document_share_revoked",
        "emergency_request_revoked",
        "emergency_grant_revoked",
        "family_permission_revoked",
        "emergency_request_denied",
    }

    if event not in allowed:
        raise ValueError("Unsupported revocation event")

    # Flush the primary operation outside the savepoint.
    db.flush()

    try:
        with db.begin_nested():
            if keys is None:
                raise RuntimeError(
                    "Notification encryption unavailable"
                )

            return notify_sharing(
                db,
                keys,
                recipient_id,
                event,
                resource_id,
            )

    except Exception:
        logging.getLogger(__name__).warning(
            "Sharing revocation notification unavailable"
        )

        return False
