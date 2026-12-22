from .notifications import notify_sharing
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select, func

from app.models.family import (
    FamilyGroup,
    FamilyInvitation,
    FamilyMember,
)
from app.models.identity import User
from app.services.auth.security import now, random_token
from app.services.auth.store import AuthError, audit
from app.services.sharing.permissions import (
    require_family,
    require_role,
)

class Invitations:

    def __init__(self, sessions, crypto, user_id, keys=None):
        self.sessions = sessions
        self.crypto = crypto
        self.user_id = user_id
        self.keys = keys

    def purpose(self, invitation_id):
        return f"family/invitation/email/{invitation_id}"

    def create(self, group_id, email, expires_hours=48):
        email = email.strip().lower()

        if (
            email.count("@") != 1
            or not all(email.split("@"))
            or any(c.isspace() for c in email)
        ):
            raise AuthError(422, "invalid_invitation_email")

        token = random_token()
        identifier = uuid4()
        timestamp = now()

        with self.sessions.begin() as db:

            group, role = require_family(
                db, group_id, self.user_id, lock=True
            )

            require_role(role, "owner", "manager")

            active_count = db.scalar(
                select(func.count())
                .select_from(FamilyInvitation)
                .where(
                    FamilyInvitation.family_group_id == group_id,
                    FamilyInvitation.accepted_at.is_(None),
                    FamilyInvitation.revoked_at.is_(None),
                    FamilyInvitation.expires_at > timestamp,
                )
            )

            if active_count >= 25:
                raise AuthError(409, "family_invitation_limit")

            invitation = FamilyInvitation(
                id=identifier,
                owner_id=group.owner_id,
                family_group_id=group_id,
                invitee_ciphertext=self.crypto.seal(
                    group.owner_id,
                    self.purpose(identifier),
                    email,
                ),
                token_digest=self.crypto.digest(
                    "family_invitation", token
                ),
                expires_at=timestamp + timedelta(
                    hours=expires_hours
                ),
            )

            db.add(invitation)

            audit(
                db,
                self.user_id,
                "family_invitation_created",
            )

            db.flush()

            return {
                "id": invitation.id,
                "family_group_id": group_id,
                "expires_at": invitation.expires_at,
                "token": token,
                "delivery": "manual",
            }

    def accept(self, token):

        digest = self.crypto.digest(
            "family_invitation", token
        )

        with self.sessions.begin() as db:

            group_id = db.scalar(
                select(FamilyInvitation.family_group_id)
                .where(
                    FamilyInvitation.token_digest == digest
                )
            )

            if group_id is None:
                raise AuthError(404, "invitation_unavailable")

            group = db.scalar(
                select(FamilyGroup).where(
                    FamilyGroup.id == group_id,
                    FamilyGroup.archived_at.is_(None),
                ).with_for_update()
            )

            if group is None:
                raise AuthError(404, "invitation_unavailable")

            invitation = db.scalar(
                select(FamilyInvitation).where(
                    FamilyInvitation.token_digest == digest,
                    FamilyInvitation.family_group_id == group_id,
                    FamilyInvitation.owner_id == group.owner_id,
                ).with_for_update()
            )

            timestamp = now()

            if (
                invitation is None
                or invitation.revoked_at is not None
                or invitation.accepted_at is not None
                or invitation.expires_at <= timestamp
            ):
                raise AuthError(404, "invitation_unavailable")

            user = db.get(User, self.user_id)

            expected_email = self.crypto.open(
                invitation.owner_id,
                self.purpose(invitation.id),
                invitation.invitee_ciphertext,
            )

            if (
                user is None
                or user.email_verified_at is None
                or user.deleted_at is not None
                or user.email_normalized.lower() != expected_email
            ):
                raise AuthError(404, "invitation_unavailable")

            member = db.scalar(
                select(FamilyMember).where(
                    FamilyMember.family_group_id == group_id,
                    FamilyMember.user_id == self.user_id,
                ).with_for_update()
            )

            if self.user_id == group.owner_id:
                raise AuthError(409, "already_family_member")

            if member is not None:
                if member.revoked_at is None:
                    raise AuthError(409, "already_family_member")

                member.revoked_at = None
                member.joined_at = timestamp
                member.member_role = "member"

            else:
                db.add(FamilyMember(
                    family_group_id=group_id,
                    user_id=self.user_id,
                    member_role="member",
                ))

            invitation.accepted_at = timestamp

            if self.keys is None:
                raise RuntimeError(
                    "Notification encryption unavailable"
                )

            notify_sharing(
                db,
                self.keys,
                group.owner_id,
                "family_invitation_accepted",
                invitation.id,
            )

            audit(
                db,
                self.user_id,
                "family_invitation_accepted",
            )

            return {
                "accepted": True,
                "family_group_id": group_id,
                "role": "member",
            }

    def revoke(self, group_id, invitation_id):

        with self.sessions.begin() as db:

            group, role = require_family(
                db, group_id, self.user_id, lock=True
            )

            require_role(role, "owner", "manager")

            invitation = db.scalar(
                select(FamilyInvitation).where(
                    FamilyInvitation.id == invitation_id,
                    FamilyInvitation.family_group_id == group_id,
                    FamilyInvitation.owner_id == group.owner_id,
                    FamilyInvitation.accepted_at.is_(None),
                    FamilyInvitation.revoked_at.is_(None),
                ).with_for_update()
            )

            if invitation is None:
                raise AuthError(404, "invitation_unavailable")

            invitation.revoked_at = now()

            audit(
                db,
                self.user_id,
                "family_invitation_revoked",
            )

            return {"revoked": True}

    def list(self, group_id, offset=0, limit=50):

        with self.sessions() as db:

            group, role = require_family(
                db, group_id, self.user_id
            )

            require_role(role, "owner", "manager")

            rows = db.scalars(
                select(FamilyInvitation).where(
                    FamilyInvitation.family_group_id == group_id,
                    FamilyInvitation.owner_id == group.owner_id,
                ).order_by(
                    FamilyInvitation.created_at.desc(),
                    FamilyInvitation.id,
                ).offset(offset).limit(limit)
            ).all()

            timestamp = now()
            items = []

            for row in rows:

                if row.revoked_at is not None:
                    status = "revoked"
                elif row.accepted_at is not None:
                    status = "accepted"
                elif row.expires_at <= timestamp:
                    status = "expired"
                else:
                    status = "pending"

                items.append({
                    "id": row.id,
                    "email": self.crypto.open(
                        row.owner_id,
                        self.purpose(row.id),
                        row.invitee_ciphertext,
                    ),
                    "status": status,
                    "created_at": row.created_at,
                    "expires_at": row.expires_at,
                    "accepted_at": row.accepted_at,
                    "revoked_at": row.revoked_at,
                })

            return items
