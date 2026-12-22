from sqlalchemy import select, update

from app.models.family import (
    FamilyMember,
    FamilyPermission,
    FamilyInvitation,
    FamilyProfile,
)
from app.services.auth.security import now
from app.services.auth.store import AuthError, audit
from app.services.sharing.permissions import (
    require_family,
    require_role,
)


class Members:

    def __init__(self, sessions, crypto, user_id):
        self.sessions = sessions
        self.crypto = crypto
        self.user_id = user_id

    def serialize(self, member, group):
        return {
            "id": member.id,
            "user_id": member.user_id,
            "role": (
                "owner"
                if member.user_id == group.owner_id
                else member.member_role
            ),
            "joined_at": member.joined_at,
            "is_current_user": member.user_id == self.user_id,
        }

    def list(self, group_id, offset=0, limit=50):

        with self.sessions() as db:

            group, _ = require_family(
                db, group_id, self.user_id
            )

            members = db.scalars(
                select(FamilyMember).where(
                    FamilyMember.family_group_id == group_id,
                    FamilyMember.revoked_at.is_(None),
                ).order_by(
                    FamilyMember.joined_at,
                    FamilyMember.id,
                ).offset(offset).limit(limit)
            ).all()

            return [
                self.serialize(member, group)
                for member in members
            ]

    def get_member(self, db, group_id, member_id):

        member = db.scalar(
            select(FamilyMember).where(
                FamilyMember.id == member_id,
                FamilyMember.family_group_id == group_id,
                FamilyMember.revoked_at.is_(None),
            ).with_for_update()
        )

        if member is None:
            raise AuthError(404, "family_member_unavailable")

        return member

    def change_role(self, group_id, member_id, new_role):

        if new_role not in ("manager", "member"):
            raise AuthError(422, "invalid_family_role")

        with self.sessions.begin() as db:

            group, role = require_family(
                db, group_id, self.user_id, lock=True
            )

            require_role(role, "owner")

            member = self.get_member(
                db, group_id, member_id
            )

            if member.user_id == group.owner_id:
                raise AuthError(403, "owner_role_protected")

            member.member_role = new_role

            audit(
                db,
                self.user_id,
                "family_member_role_changed",
            )

            return self.serialize(member, group)

    def revoke_membership(self, db, group, member):

        timestamp = now()

        member.revoked_at = timestamp
        member.member_role = "member"

        db.execute(
            update(FamilyPermission).where(
                FamilyPermission.family_group_id == group.id,
                FamilyPermission.grantee_user_id == member.user_id,
                FamilyPermission.revoked_at.is_(None),
            ).values(revoked_at=timestamp)
        )


        linked_profiles = select(FamilyProfile.id).where(
            FamilyProfile.owner_id == group.owner_id,
            FamilyProfile.family_group_id == group.id,
            FamilyProfile.linked_user_id == member.user_id,
        )

        db.execute(
            update(FamilyPermission).where(
                FamilyPermission.owner_id == group.owner_id,
                FamilyPermission.family_group_id == group.id,
                FamilyPermission.profile_id.in_(linked_profiles),
                FamilyPermission.revoked_at.is_(None),
            ).values(revoked_at=timestamp)
        )

        db.execute(
            update(FamilyProfile).where(
                FamilyProfile.owner_id == group.owner_id,
                FamilyProfile.family_group_id == group.id,
                FamilyProfile.linked_user_id == member.user_id,
            ).values(consent_recorded_at=None)
        )

        # Conservatively revoke pending group invitations
        # so previously issued tokens cannot restore access.
        db.execute(
            update(FamilyInvitation).where(
                FamilyInvitation.family_group_id == group.id,
                FamilyInvitation.accepted_at.is_(None),
                FamilyInvitation.revoked_at.is_(None),
            ).values(revoked_at=timestamp)
        )

    def remove(self, group_id, member_id):

        with self.sessions.begin() as db:

            group, role = require_family(
                db, group_id, self.user_id, lock=True
            )

            require_role(role, "owner", "manager")

            member = self.get_member(
                db, group_id, member_id
            )

            if member.user_id == group.owner_id:
                raise AuthError(403, "owner_removal_forbidden")

            if role == "manager" and member.member_role == "manager":
                raise AuthError(403, "family_permission_denied")

            self.revoke_membership(db, group, member)

            audit(
                db,
                self.user_id,
                "family_member_removed",
            )

            return {"removed": True}

    def leave(self, group_id):

        with self.sessions.begin() as db:

            group, role = require_family(
                db, group_id, self.user_id, lock=True
            )

            if role == "owner":
                raise AuthError(403, "owner_cannot_leave")

            member = db.scalar(
                select(FamilyMember).where(
                    FamilyMember.family_group_id == group_id,
                    FamilyMember.user_id == self.user_id,
                    FamilyMember.revoked_at.is_(None),
                ).with_for_update()
            )

            if member is None:
                raise AuthError(404, "family_member_unavailable")

            self.revoke_membership(db, group, member)

            audit(
                db,
                self.user_id,
                "family_member_left",
            )

            return {"left": True}
