from .notifications import notify_sharing, notify_revocation
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select, update

from app.models.family import (
    FamilyProfile,
    FamilyMember,
    FamilyPermission,
)

from app.services.auth.security import now
from app.services.auth.store import AuthError, audit

from app.services.sharing.permissions import (
    require_family,
    require_role,
)


class Profiles:

    def __init__(self, sessions, crypto, user_id, keys=None):
        self.sessions = sessions
        self.crypto = crypto
        self.user_id = user_id
        self.keys = keys

    def purpose(self, profile_id):
        return f"family/profile/name/{profile_id}"

    def active_member(self, db, group_id, user_id):
        member = db.scalar(
            select(FamilyMember).where(
                FamilyMember.family_group_id == group_id,
                FamilyMember.user_id == user_id,
                FamilyMember.revoked_at.is_(None),
            )
        )

        if member is None:
            raise AuthError(404, "family_member_unavailable")

        return member

    def get_profile(self, db, group, profile_id, lock=False):

        query = select(FamilyProfile).where(
            FamilyProfile.id == profile_id,
            FamilyProfile.family_group_id == group.id,
            FamilyProfile.owner_id == group.owner_id,
            FamilyProfile.archived_at.is_(None),
        )

        if lock:
            query = query.with_for_update()

        profile = db.scalar(query)

        if profile is None:
            raise AuthError(404, "family_profile_unavailable")

        return profile

    def controller(self, profile, group):

        if profile.linked_user_id is not None:
            return profile.linked_user_id == self.user_id

        return group.owner_id == self.user_id

    def access(self, db, group, profile, manage=False):

        if self.controller(profile, group):
            return True

        if profile.linked_user_id is not None:

            if profile.consent_recorded_at is None:
                return False

            linked_member = db.scalar(
                select(FamilyMember.id).where(
                    FamilyMember.family_group_id == group.id,
                    FamilyMember.user_id == profile.linked_user_id,
                    FamilyMember.revoked_at.is_(None),
                )
            )

            if linked_member is None:
                return False

        permissions = db.scalars(
            select(FamilyPermission).where(
                FamilyPermission.family_group_id == group.id,
                FamilyPermission.owner_id == group.owner_id,
                FamilyPermission.profile_id == profile.id,
                FamilyPermission.grantee_user_id == self.user_id,
                FamilyPermission.revoked_at.is_(None),
            )
        ).all()

        timestamp = now()

        for permission in permissions:

            if (
                permission.expires_at is not None
                and permission.expires_at <= timestamp
            ):
                continue

            if permission.scope == "manage_profile":
                return True

            if not manage and permission.scope == "view_profile":
                return True

        return False

    def serialize(self, profile, group):

        return {
            "id": profile.id,
            "family_group_id": profile.family_group_id,
            "display_name": self.crypto.open(
                profile.owner_id,
                self.purpose(profile.id),
                profile.display_name_ciphertext,
            ),
            "linked_user_id": profile.linked_user_id,
            "profile_type": (
                "linked"
                if profile.linked_user_id is not None
                else "managed"
            ),
            "consent_recorded_at": profile.consent_recorded_at,
            "is_controller": self.controller(profile, group),
            "created_at": profile.created_at,
        }

    def create(self, group_id, display_name):

        with self.sessions.begin() as db:

            group, role = require_family(
                db, group_id, self.user_id, lock=True
            )

            require_role(role, "owner")

            identifier = uuid4()

            profile = FamilyProfile(
                id=identifier,
                owner_id=group.owner_id,
                family_group_id=group.id,
                display_name_ciphertext=self.crypto.seal(
                    group.owner_id,
                    self.purpose(identifier),
                    display_name,
                ),
            )

            db.add(profile)

            audit(
                db,
                self.user_id,
                "family_profile_created",
            )

            db.flush()

            return self.serialize(profile, group)

    def detail(self, group_id, profile_id):

        with self.sessions() as db:

            group, _ = require_family(
                db, group_id, self.user_id
            )

            profile = self.get_profile(
                db, group, profile_id
            )

            if not self.access(db, group, profile):
                raise AuthError(404, "family_profile_unavailable")

            return self.serialize(profile, group)

    def list(self, group_id, offset=0, limit=50):

        with self.sessions() as db:

            group, _ = require_family(
                db, group_id, self.user_id
            )

            from sqlalchemy import or_, and_, exists

            timestamp = now()

            granted = exists(
                select(FamilyPermission.id).where(
                    FamilyPermission.family_group_id == group.id,
                    FamilyPermission.owner_id == group.owner_id,
                    FamilyPermission.profile_id == FamilyProfile.id,
                    FamilyPermission.grantee_user_id == self.user_id,
                    FamilyPermission.revoked_at.is_(None),
                    or_(
                        FamilyPermission.expires_at.is_(None),
                        FamilyPermission.expires_at > timestamp,
                    ),
                )
            )

            linked_active = exists(
                select(FamilyMember.id).where(
                    FamilyMember.family_group_id == group.id,
                    FamilyMember.user_id == FamilyProfile.linked_user_id,
                    FamilyMember.revoked_at.is_(None),
                )
            )

            rows = db.scalars(
                select(FamilyProfile).where(
                    FamilyProfile.family_group_id == group.id,
                    FamilyProfile.owner_id == group.owner_id,
                    FamilyProfile.archived_at.is_(None),
                    or_(
                        FamilyProfile.linked_user_id == self.user_id,
                        and_(
                            FamilyProfile.linked_user_id.is_(None),
                            or_(
                                FamilyProfile.owner_id == self.user_id,
                                granted,
                            ),
                        ),
                        and_(
                            FamilyProfile.linked_user_id.is_not(None),
                            FamilyProfile.consent_recorded_at.is_not(None),
                            linked_active,
                            granted,
                        ),
                    ),
                ).order_by(
                    FamilyProfile.created_at.desc(),
                    FamilyProfile.id,
                ).offset(offset).limit(limit)
            ).all()

            return [
                self.serialize(row, group)
                for row in rows
                if self.access(db, group, row)
            ]

    def rename(self, group_id, profile_id, display_name):

        with self.sessions.begin() as db:

            group, _ = require_family(
                db, group_id, self.user_id, lock=True
            )

            profile = self.get_profile(
                db, group, profile_id, lock=True
            )

            if not self.access(
                db, group, profile, manage=True
            ):
                raise AuthError(404, "family_profile_unavailable")

            profile.display_name_ciphertext = self.crypto.seal(
                group.owner_id,
                self.purpose(profile.id),
                display_name,
            )

            audit(
                db,
                self.user_id,
                "family_profile_renamed",
            )

            return self.serialize(profile, group)

    def revoke_all(self, db, profile):

        db.execute(
            update(FamilyPermission).where(
                FamilyPermission.owner_id == profile.owner_id,
                FamilyPermission.family_group_id == profile.family_group_id,
                FamilyPermission.profile_id == profile.id,
                FamilyPermission.revoked_at.is_(None),
            ).values(revoked_at=now())
        )

    def link(self, group_id, profile_id, linked_user_id):

        with self.sessions.begin() as db:

            group, role = require_family(
                db, group_id, self.user_id, lock=True
            )

            require_role(role, "owner")

            profile = self.get_profile(
                db, group, profile_id, lock=True
            )

            if profile.linked_user_id is not None:
                raise AuthError(409, "profile_already_linked")

            self.active_member(
                db, group.id, linked_user_id
            )

            existing = db.scalar(
                select(FamilyProfile.id).where(
                    FamilyProfile.family_group_id == group.id,
                    FamilyProfile.linked_user_id == linked_user_id,
                    FamilyProfile.archived_at.is_(None),
                )
            )

            if existing is not None:
                raise AuthError(409, "member_already_linked")

            self.revoke_all(db, profile)

            profile.linked_user_id = linked_user_id
            profile.consent_recorded_at = None

            audit(
                db,
                self.user_id,
                "family_profile_link_requested",
            )

            return {
                "id": profile.id,
                "consent_pending": True,
            }

    def consent(self, group_id, profile_id, consent):

        with self.sessions.begin() as db:

            group, _ = require_family(
                db, group_id, self.user_id, lock=True
            )

            profile = self.get_profile(
                db, group, profile_id, lock=True
            )

            if profile.linked_user_id != self.user_id:
                raise AuthError(403, "profile_consent_denied")

            if consent:

                if profile.consent_recorded_at is None:
                    profile.consent_recorded_at = now()

            else:

                profile.consent_recorded_at = None
                self.revoke_all(db, profile)

            audit(
                db,
                self.user_id,
                "family_profile_consent_granted"
                if consent
                else "family_profile_consent_withdrawn",
            )

            return {
                "id": profile.id,
                "consent": consent,
                "consent_recorded_at": profile.consent_recorded_at,
            }

    def archive(self, group_id, profile_id):

        with self.sessions.begin() as db:

            group, _ = require_family(
                db, group_id, self.user_id, lock=True
            )

            profile = self.get_profile(
                db, group, profile_id, lock=True
            )

            if not self.controller(profile, group):
                raise AuthError(403, "profile_archive_denied")

            self.revoke_all(db, profile)

            profile.archived_at = now()
            profile.consent_recorded_at = None

            audit(
                db,
                self.user_id,
                "family_profile_archived",
            )

            return {"archived": True}



    def grant_permission(
        self,
        group_id,
        profile_id,
        grantee_user_id,
        scope,
        expires_hours=None,
    ):

        if scope not in ("view_profile", "manage_profile"):
            raise AuthError(422, "invalid_profile_scope")

        if expires_hours is not None and not (
            1 <= expires_hours <= 8760
        ):
            raise AuthError(422, "invalid_permission_expiry")

        with self.sessions.begin() as db:

            group, _ = require_family(
                db, group_id, self.user_id, lock=True
            )

            profile = self.get_profile(
                db, group, profile_id, lock=True
            )

            if not self.controller(profile, group):
                raise AuthError(403, "permission_grant_denied")

            if (
                profile.linked_user_id is not None
                and profile.consent_recorded_at is None
            ):
                raise AuthError(409, "profile_consent_required")

            if grantee_user_id == self.user_id:
                raise AuthError(422, "self_permission_not_required")

            self.active_member(
                db, group.id, grantee_user_id
            )

            timestamp = now()

            existing = db.scalar(
                select(FamilyPermission).where(
                    FamilyPermission.owner_id == group.owner_id,
                    FamilyPermission.family_group_id == group.id,
                    FamilyPermission.profile_id == profile.id,
                    FamilyPermission.grantee_user_id == grantee_user_id,
                    FamilyPermission.scope == scope,
                    FamilyPermission.revoked_at.is_(None),
                ).with_for_update()
            )

            if existing is not None:

                if (
                    existing.expires_at is None
                    or existing.expires_at > timestamp
                ):
                    raise AuthError(409, "permission_already_granted")

                existing.revoked_at = timestamp
                db.flush()

            permission = FamilyPermission(
                id=uuid4(),
                owner_id=group.owner_id,
                family_group_id=group.id,
                profile_id=profile.id,
                grantee_user_id=grantee_user_id,
                scope=scope,
                expires_at=(
                    timestamp + timedelta(hours=expires_hours)
                    if expires_hours is not None
                    else None
                ),
            )

            db.add(permission)

            if self.keys is None:
                raise RuntimeError(
                    "Notification encryption unavailable"
                )

            notify_sharing(
                db,
                self.keys,
                permission.grantee_user_id,
                "family_permission_granted",
                permission.id,
            )

            audit(
                db,
                self.user_id,
                "family_profile_permission_granted",
            )

            db.flush()

            return self.serialize_permission(permission)

    def serialize_permission(self, permission):

        timestamp = now()

        if permission.revoked_at is not None:
            status = "revoked"

        elif (
            permission.expires_at is not None
            and permission.expires_at <= timestamp
        ):
            status = "expired"

        else:
            status = "active"

        return {
            "id": permission.id,
            "profile_id": permission.profile_id,
            "grantee_user_id": permission.grantee_user_id,
            "scope": permission.scope,
            "status": status,
            "created_at": permission.created_at,
            "expires_at": permission.expires_at,
            "revoked_at": permission.revoked_at,
        }

    def list_permissions(
        self, group_id, profile_id, offset=0, limit=50
    ):

        with self.sessions() as db:

            group, _ = require_family(
                db, group_id, self.user_id
            )

            profile = self.get_profile(
                db, group, profile_id
            )

            if not self.controller(profile, group):
                raise AuthError(403, "permission_list_denied")

            rows = db.scalars(
                select(FamilyPermission).where(
                    FamilyPermission.owner_id == group.owner_id,
                    FamilyPermission.family_group_id == group.id,
                    FamilyPermission.profile_id == profile.id,
                ).order_by(
                    FamilyPermission.created_at.desc(),
                    FamilyPermission.id,
                ).offset(offset).limit(limit)
            ).all()

            return [
                self.serialize_permission(row)
                for row in rows
            ]

    def revoke_permission(
        self, group_id, profile_id, permission_id
    ):

        with self.sessions.begin() as db:

            group, _ = require_family(
                db, group_id, self.user_id, lock=True
            )

            profile = self.get_profile(
                db, group, profile_id, lock=True
            )

            if not self.controller(profile, group):
                raise AuthError(403, "permission_revoke_denied")

            permission = db.scalar(
                select(FamilyPermission).where(
                    FamilyPermission.id == permission_id,
                    FamilyPermission.owner_id == group.owner_id,
                    FamilyPermission.family_group_id == group.id,
                    FamilyPermission.profile_id == profile.id,
                    FamilyPermission.revoked_at.is_(None),
                ).with_for_update()
            )

            if permission is None:
                raise AuthError(404, "permission_unavailable")

            permission.revoked_at = now()


            notify_revocation(
                db,
                self.keys,
                permission.grantee_user_id,
                "family_permission_revoked",
                permission.id,
            )

            audit(
                db,
                self.user_id,
                "family_profile_permission_revoked",
            )

            return {
                "id": permission.id,
                "revoked": True,
            }
