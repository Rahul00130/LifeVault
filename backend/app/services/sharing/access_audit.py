
"""Audit records for direct document sharing."""

from app.models.sharing import ShareAccessEvent


def record_grant_access(
    db,
    actor,
    grant,
    action,
    outcome,
):
    if action not in {"view", "download"}:
        raise ValueError("Invalid sharing action")

    if outcome not in {"granted", "denied"}:
        raise ValueError("Invalid sharing outcome")

    if grant.recipient_id != actor.user_id:
        raise ValueError("Invalid sharing audit actor")

    event = ShareAccessEvent(
        owner_id=grant.owner_id,
        shared_link_id=None,
        grant_id=grant.id,
        actor_id=actor.user_id,
        action=action,
        outcome=outcome,
    )

    db.add(event)
