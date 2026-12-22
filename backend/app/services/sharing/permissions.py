from sqlalchemy import select

from app.models.family import FamilyGroup, FamilyMember
from app.services.auth.store import AuthError


def require_family(db, group_id, user_id, *, lock=False):
    query = select(FamilyGroup).where(
        FamilyGroup.id == group_id,
        FamilyGroup.archived_at.is_(None),
    )

    if lock:
        query = query.with_for_update()

    group = db.scalar(query)

    if group is None:
        raise AuthError(404, "family_unavailable")

    if group.owner_id == user_id:
        return group, "owner"

    member = db.scalar(
        select(FamilyMember).where(
            FamilyMember.family_group_id == group_id,
            FamilyMember.user_id == user_id,
            FamilyMember.revoked_at.is_(None),
        )
    )

    if member is None:
        raise AuthError(404, "family_unavailable")

    return group, member.member_role


def require_role(role, *allowed):
    if role not in allowed:
        raise AuthError(403, "family_permission_denied")
