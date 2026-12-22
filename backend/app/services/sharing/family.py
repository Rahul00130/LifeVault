from uuid import uuid4

from sqlalchemy import select, or_

from app.models.family import FamilyGroup, FamilyMember
from app.services.auth.security import now
from app.services.auth.store import audit
from app.services.sharing.permissions import (
    require_family,
    require_role,
)


class Families:

    def __init__(self, sessions, crypto, user_id, keys=None):
        self.sessions = sessions
        self.crypto = crypto
        self.user_id = user_id
        self.keys = keys

    def purpose(self, group_id):
        return f"family/group/name/{group_id}"

    def serialize(self, group, role):
        return {
            "id": group.id,
            "name": self.crypto.open(
                group.owner_id,
                self.purpose(group.id),
                group.name_ciphertext,
            ),
            "role": role,
            "created_at": group.created_at,
            "archived_at": group.archived_at,
        }

    def create(self, name):
        identifier = uuid4()

        with self.sessions.begin() as db:
            group = FamilyGroup(
                id=identifier,
                owner_id=self.user_id,
                name_ciphertext=self.crypto.seal(
                    self.user_id,
                    self.purpose(identifier),
                    name,
                ),
            )

            db.add(group)
            db.flush()

            db.add(FamilyMember(
                family_group_id=identifier,
                user_id=self.user_id,
                member_role="manager",
            ))

            audit(db, self.user_id, "family_created")
            db.flush()

            return self.serialize(group, "owner")

    def list(self, offset=0, limit=50):
        with self.sessions() as db:

            memberships = select(
                FamilyMember.family_group_id
            ).where(
                FamilyMember.user_id == self.user_id,
                FamilyMember.revoked_at.is_(None),
            )

            groups = db.scalars(
                select(FamilyGroup).where(
                    FamilyGroup.archived_at.is_(None),
                    or_(
                        FamilyGroup.owner_id == self.user_id,
                        FamilyGroup.id.in_(memberships),
                    ),
                ).order_by(
                    FamilyGroup.created_at.desc(),
                    FamilyGroup.id,
                ).offset(offset).limit(limit)
            ).all()

            items = []

            for group in groups:
                authorized, role = require_family(
                    db, group.id, self.user_id
                )

                items.append(
                    self.serialize(authorized, role)
                )

            return items

    def detail(self, group_id):
        with self.sessions() as db:
            group, role = require_family(
                db, group_id, self.user_id
            )

            return self.serialize(group, role)

    def rename(self, group_id, name):
        with self.sessions.begin() as db:
            group, role = require_family(
                db, group_id, self.user_id, lock=True
            )

            require_role(role, "owner", "manager")

            group.name_ciphertext = self.crypto.seal(
                group.owner_id,
                self.purpose(group.id),
                name,
            )

            audit(db, self.user_id, "family_renamed")

            return self.serialize(group, role)

    def archive(self, group_id):
        with self.sessions.begin() as db:
            group, role = require_family(
                db, group_id, self.user_id, lock=True
            )

            require_role(role, "owner")

            group.archived_at = now()

            audit(db, self.user_id, "family_archived")

            return {"archived": True}
