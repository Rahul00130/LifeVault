"""Persistence and owner authorization for reminders and notifications."""
from datetime import UTC, datetime, timedelta
import json
from uuid import uuid5

from sqlalchemy import select, text, update

from app.models.assets import Asset
from app.models.operations import AuditLog
from app.models.reminders import NotificationChannel, NotificationPreference, Reminder, ReminderOccurrence, ReminderRule
from app.schemas.reminders import Preferences
from app.services.auth.store import AuthError
from app.services.finance.base import MODELS
from .time_rules import civil_time

PERSONAL = "personal:"
AUTOMATED = "automatic:"
PREFERENCES = "reminder_settings"
ACTIVE_OCCURRENCES = ("pending","snoozed")


def now_utc():
    return datetime.now(UTC)


class ReminderStore:
    def __init__(self, actor, vault):
        self.owner, self.session_id = actor.user_id, actor.session_id
        self.vault, self.db, self.keys = vault, vault.sessions, vault.keys

    def lock(self, db):
        db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:owner, 909))"), {"owner":str(self.owner)})

    def seal(self, identifier, field, payload):
        return self.keys.metadata(self.owner, identifier, field, json.dumps(payload, ensure_ascii=False).encode())

    def audit(self,db,identifier,event):
        db.add(AuditLog(actor_id=self.owner,subject_id=self.owner,resource_id=identifier,
                        resource_kind="reminder",event_code=event,outcome="allowed"))

    def unseal(self, row, field, value):
        return json.loads(self.keys.metadata(self.owner, row.id, field, value, decrypt=True))

    def own(self, db, model, identifier, *, lock=False):
        query = select(model).where(model.id==identifier, model.owner_id==self.owner)
        result = db.scalar(query.with_for_update() if lock else query)
        if result is None:
            raise AuthError(404,"reminder_record_unavailable")
        return result

    def channel_id(self, db, code):
        return db.scalar(select(NotificationChannel.id).where(NotificationChannel.code==code))

    def preferences(self, db):
        row = db.scalar(select(NotificationPreference).where(NotificationPreference.owner_id==self.owner,
            NotificationPreference.notification_type==PREFERENCES))
        return Preferences.model_validate(self.unseal(row,"reminder_preferences",row.settings_ciphertext)) if row else Preferences()

    def get_preferences(self):
        with self.db() as db:
            return self.preferences(db)

    def save_preferences(self, data):
        with self.db.begin() as db:
            self.lock(db)
            row = db.scalar(select(NotificationPreference).where(NotificationPreference.owner_id==self.owner,
                NotificationPreference.notification_type==PREFERENCES))
            if row is None:
                row = NotificationPreference(id=uuid5(self.owner,PREFERENCES),owner_id=self.owner,
                    channel_id=self.channel_id(db,"in_app"),enabled=True,notification_type=PREFERENCES)
                db.add(row)
            row.settings_ciphertext = self.seal(row.id,"reminder_preferences",data.model_dump(mode="json"))
            self.audit(db,row.id,"reminder_preferences_updated")
        return data

    def manual_rules(self):
        return select(ReminderRule).where(ReminderRule.owner_id==self.owner,ReminderRule.recurrence_rule.startswith(PERSONAL))

    def manual(self, db, reminder):
        if not db.scalar(self.manual_rules().where(ReminderRule.reminder_id==reminder.id).limit(1)):
            raise AuthError(404,"reminder_record_unavailable")
        data = self.unseal(reminder,"manual_reminder",reminder.label_ciphertext)
        return {**data,"id":reminder.id,"status":reminder.status}

    def get(self, identifier):
        with self.db() as db:
            return self.manual(db,self.own(db,Reminder,identifier))

    def save(self, data, identifier=None):
        creating = identifier is None
        identifier = identifier or uuid5(self.owner,"manual-reminder/"+str(data.request_id))
        with self.db.begin() as db:
            self.lock(db)
            row = db.scalar(select(Reminder).where(Reminder.owner_id==self.owner,Reminder.id==identifier).with_for_update())
            previous = self.manual(db,row) if row else None
            if previous and creating:
                return previous
            if not creating and (not previous or previous["revision"]!=data.revision or row.status=="cancelled"):
                raise AuthError(409,"reminder_revision_conflict")
            if data.asset_id:
                self.own(db,Asset,data.asset_id)
            if data.finance_id:
                self.own(db,MODELS[data.finance_kind],data.finance_id)
            if data.document:
                from app.services.assets import Assets
                Assets(self.vault_actor(),self.vault).validate_document(db,data.document.document_id,data.document.version_id)
            revision = previous["revision"]+1 if previous else 1
            payload = {**data.model_dump(mode="json",exclude={"revision","request_id"}),"revision":revision}
            if not row:
                row = Reminder(id=identifier,owner_id=self.owner,status="active")
                db.add(row)
            row.document_id = data.document.document_id if data.document else None
            row.label_ciphertext = self.seal(identifier,"manual_reminder",payload)
            db.flush()
            self.disable_rules(db,identifier)
            for offset in data.offsets:
                db.add(ReminderRule(id=uuid5(identifier,f"{revision}/{offset}"),owner_id=self.owner,reminder_id=identifier,
                    timezone=data.timezone,recurrence_rule=f"{PERSONAL}{offset}",anchor_at=civil_time(data.day,data.clock,data.timezone),
                    enabled=row.status=="active",lead_minutes=max(0,offset*1440)))
            self.audit(db,identifier,"reminder_saved")
            return {**payload,"id":identifier,"status":row.status}

    def vault_actor(self):
        from app.services.encryption.documents import Actor
        return Actor(self.owner, self.session_id)

    def disable_rules(self, db, identifier):
        rules = select(ReminderRule.id).where(ReminderRule.owner_id==self.owner,ReminderRule.reminder_id==identifier)
        db.execute(update(ReminderOccurrence).where(ReminderOccurrence.owner_id==self.owner,
            ReminderOccurrence.rule_id.in_(rules),ReminderOccurrence.status.in_(ACTIVE_OCCURRENCES)).values(status="cancelled"))
        db.execute(update(ReminderRule).where(ReminderRule.owner_id==self.owner,
            ReminderRule.reminder_id==identifier).values(enabled=False))

    def reminder_action(self, identifier, action):
        with self.db.begin() as db:
            self.lock(db)
            row = self.own(db,Reminder,identifier,lock=True)
            data = self.manual(db,row)
            if action in ("pause","cancel") and row.status in ("active","paused"):
                row.status = "paused" if action=="pause" else "cancelled"
                row.cancelled_at = now_utc() if action=="cancel" else None
                self.disable_rules(db,identifier)
            elif action=="resume" and row.status=="paused":
                row.status = "active"
                enabled_ids = [uuid5(identifier,f"{data['revision']}/{offset}") for offset in data["offsets"]]
                db.execute(update(ReminderRule).where(ReminderRule.owner_id==self.owner,
                    ReminderRule.id.in_(enabled_ids)).values(enabled=True))
                db.execute(update(ReminderOccurrence).where(ReminderOccurrence.owner_id==self.owner,
                    ReminderOccurrence.rule_id.in_(enabled_ids),ReminderOccurrence.status=="cancelled",
                    ReminderOccurrence.available_at>=now_utc()).values(status="pending"))
            else:
                raise AuthError(409,"reminder_transition_unavailable")
            self.audit(db,identifier,"reminder_"+action)
            return {**data,"status":row.status}

    def occurrence_action(self, identifier, action, until):
        now = now_utc()
        with self.db.begin() as db:
            self.lock(db)
            row = self.own(db,ReminderOccurrence,identifier,lock=True)
            rule=self.own(db,ReminderRule,row.rule_id)
            if not (rule.recurrence_rule or "").startswith((PERSONAL,AUTOMATED)):
                raise AuthError(404,"reminder_record_unavailable")
            if row.status not in ACTIVE_OCCURRENCES:
                raise AuthError(409,"reminder_transition_unavailable")
            if action=="snooze":
                if until is None or until.tzinfo is None or not now < until <= now+timedelta(days=365):
                    raise AuthError(422,"reminder_invalid_snooze")
                row.status,row.available_at,row.snoozed_until = "snoozed",until,until
            elif action in ("complete","skip"):
                row.status = "completed" if action=="complete" else "dismissed"
                if action=="complete":
                    row.completed_at = now
                else:
                    row.dismissed_at = now
            else:
                raise AuthError(422,"reminder_invalid_action")
            self.audit(db,identifier,"reminder_occurrence_"+action)
            return {"id":row.id,"status":row.status,"available_at":row.available_at}
