"""Operational projections only. Never select user content or authentication secrets."""
from sqlalchemy import func, select, update

from app.models.documents import DocumentVersion, OCRJob
from app.models.identity import Role, User, UserRole
from app.models.operations import AuditLog, BackupMetadata, SecurityEvent
from app.models.reminders import BackgroundJob


def administrator(user_id):
    return select(UserRole.id).join(Role, Role.id == UserRole.role_id).where(
        UserRole.user_id == user_id, UserRole.revoked_at.is_(None),
        Role.code == "administrator",
    )


def overview(db, offset, limit, target):
    def counts(model):
        return dict(db.execute(select(model.status, func.count()).group_by(model.status)).all())

    def events(model, *extra):
        query = select(model.event_code, model.outcome, model.created_at, *extra).order_by(
            model.created_at.desc(), model.id.desc()).limit(15)
        return db.execute(query).mappings().all()

    manageable = (User.status.in_(("active", "suspended")) & User.email_verified_at.is_not(None)
                  & User.deleted_at.is_(None) & ~administrator(User.id).exists())
    query = select(User.id, User.status, User.created_at, manageable.label("manageable"))
    if target is not None:
        query = query.where(User.id == target)
    rows = db.execute(query.order_by(User.created_at.desc(), User.id.desc())
                      .offset(offset).limit(limit + 1)).mappings().all()
    versions, size = db.execute(select(func.count(), func.coalesce(func.sum(
        DocumentVersion.ciphertext_size), 0)).select_from(DocumentVersion)).one()
    verified = db.scalar(select(func.max(BackupMetadata.verified_at)).where(
        BackupMetadata.deleted_at.is_(None),
        BackupMetadata.expires_at.is_(None) | (BackupMetadata.expires_at > func.now())))
    return dict(accounts=rows[:limit], more=len(rows) > limit, totals=counts(User),
                versions=versions, storage_bytes=int(size), jobs=counts(BackgroundJob),
                ocr=counts(OCRJob), backup_verified_at=verified,
                security=events(SecurityEvent, SecurityEvent.severity), audit=events(AuditLog))


def transition(db, actor, target, old, new):
    return db.scalar(update(User).where(
        administrator(actor).exists(), User.id == target, User.status == old, User.deleted_at.is_(None),
        User.email_verified_at.is_not(None), ~administrator(User.id).exists(),
    ).values(status=new).returning(User.id))
