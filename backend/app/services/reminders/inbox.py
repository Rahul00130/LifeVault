"""Authenticated notification state, scheduling views and browser acknowledgements."""
from datetime import date, timedelta
from uuid import uuid5

from sqlalchemy import func, or_, select, update

from app.models.reminders import Notification, NotificationChannel, NotificationDeliveryAttempt, Reminder, ReminderOccurrence, ReminderRule
from app.services.auth.store import AuthError
from .engine import ReminderEngine
from .store import AUTOMATED, PERSONAL, now_utc


class Inbox(ReminderEngine):
    def statistics(self):
        now=now_utc()
        from zoneinfo import ZoneInfo
        with self.db() as db:
            today=now.astimezone(ZoneInfo(self.preferences(db).timezone)).date()
            failures=db.scalar(select(func.count()).select_from(NotificationDeliveryAttempt).where(
                NotificationDeliveryAttempt.owner_id==self.owner,NotificationDeliveryAttempt.status=="failed"))
        sample=self.schedule(today-timedelta(days=30),today+timedelta(days=30))
        rows=sample["items"]
        active=[item for item in rows if item["status"] in ("scheduled","due","overdue","snoozed")]
        return {"today":today,"unread":self.unread()["count"],"failed_attempts":failures,"truncated":sample["truncated"],
                "due_today":sum(item["on"]==today for item in active),
                "overdue":sum(item["status"]=="overdue" for item in active),
                "snoozed":sum(item["status"]=="snoozed" for item in active),
                "completed":sum(item["status"]=="completed" for item in rows),
                "next_seven":sum(today<=item["on"]<=today+timedelta(days=7) for item in active),
                "next_thirty":sum(today<=item["on"]<=today+timedelta(days=30) for item in active),
                "high":sum(item["priority"] in ("high","urgent") for item in active),
                "sources":{source:sum(item["module"]==source for item in active) for source in ("personal","finance","assets","documents")}}

    def personal_list(self, offset):
        with self.db() as db:
            ids = self.manual_rules().with_only_columns(ReminderRule.reminder_id).distinct()
            rows = db.scalars(select(Reminder).where(Reminder.owner_id==self.owner,Reminder.id.in_(ids))
                .order_by(Reminder.created_at.desc(),Reminder.id).offset(offset).limit(26)).all()
            return {"items":[self.manual(db,row) for row in rows[:25]],"more":len(rows)>25}

    def schedule(self, start, end):
        if end<start or (end-start).days>100:
            raise AuthError(422,"reminder_invalid_period")
        from datetime import UTC, datetime, time
        from zoneinfo import ZoneInfo
        with self.db() as db:
            zone=ZoneInfo(self.preferences(db).timezone)
            low=datetime.combine(start,time.min,zone).astimezone(UTC)
            high=datetime.combine(end+timedelta(days=1),time.min,zone).astimezone(UTC)
            now=now_utc()
            rows=db.execute(select(ReminderOccurrence,ReminderRule,Reminder)
                .join(ReminderRule,ReminderRule.id==ReminderOccurrence.rule_id).join(Reminder,Reminder.id==ReminderRule.reminder_id)
                .where(ReminderOccurrence.owner_id==self.owner,ReminderOccurrence.scheduled_at>=low,ReminderOccurrence.scheduled_at<high,
                       ReminderRule.recurrence_rule.startswith(PERSONAL)|ReminderRule.recurrence_rule.startswith(AUTOMATED))
                .order_by(ReminderOccurrence.scheduled_at,ReminderOccurrence.id).limit(251)).all()
            output=[]
            for occurrence,rule,row in rows[:250]:
                on=occurrence.scheduled_at.astimezone(zone).date()
                status=occurrence.status
                if status=="pending":
                    status="scheduled" if occurrence.available_at>now else "due" if on==now.astimezone(zone).date() else "overdue"
                data=self.message(row,rule)
                output.append({**data,"id":occurrence.id,"reminder_id":row.id,"on":on,"scheduled_at":occurrence.scheduled_at,
                    "available_at":occurrence.available_at,"status":status})
            return {"items":output,"truncated":len(rows)>250,"timezone":zone.key}

    def inbox_query(self,db):
        return (Notification.owner_id==self.owner,Notification.notification_type.in_(("reminder","reminder_digest","sharing_event")),
            Notification.channel_id==self.channel_id(db,"in_app"))

    def visible(self):
        return or_(Notification.occurrence_id.is_(None),~select(ReminderOccurrence.id).where(
            ReminderOccurrence.id==Notification.occurrence_id,ReminderOccurrence.owner_id==self.owner,
            ReminderOccurrence.status=="snoozed",ReminderOccurrence.available_at>now_utc()).exists())

    def unread(self):
        with self.db() as db:
            count=db.scalar(select(func.count()).select_from(Notification).where(*self.inbox_query(db),
                Notification.read_at.is_(None),Notification.archived_at.is_(None),self.visible()))
            return {"count":count}

    def notifications(self,state,offset):
        with self.db() as db:
            clauses=list(self.inbox_query(db))
            clauses.append(Notification.archived_at.is_not(None) if state=="archived" else Notification.archived_at.is_(None))
            if state in ("read","unread"):
                clauses.append(Notification.read_at.is_not(None) if state=="read" else Notification.read_at.is_(None))
            clauses.append(~self.visible() if state=="snoozed" else self.visible())
            rows=db.scalars(select(Notification).where(*clauses).order_by(Notification.created_at.desc(),Notification.id.desc())
                .offset(offset).limit(26)).all()
            return {"items":[{**self.unseal(row,"reminder_notification",row.payload_ciphertext),"id":row.id,
                "occurrence_id":row.occurrence_id,"read":row.read_at is not None,"archived":row.archived_at is not None,
                "created_at":row.created_at} for row in rows[:25]],"more":len(rows)>25}

    def mark_all_read(self):
        with self.db.begin() as db:
            db.execute(update(Notification).where(*self.inbox_query(db),Notification.read_at.is_(None),
                Notification.archived_at.is_(None),self.visible()).values(read_at=now_utc()))
        return self.unread()

    def notification_action(self,identifier,action,until=None):
        if action=="snooze":
            with self.db() as db:
                note=self.own(db,Notification,identifier)
                occurrence_id=note.occurrence_id
                if note.channel_id!=self.channel_id(db,"in_app") or not occurrence_id or note.notification_type!="reminder":
                    raise AuthError(409,"reminder_transition_unavailable")
            return self.occurrence_action(occurrence_id,action,until)
        with self.db.begin() as db:
            row=self.own(db,Notification,identifier,lock=True)
            if row.channel_id!=self.channel_id(db,"in_app") or row.notification_type not in ("reminder","reminder_digest","sharing_event"):
                raise AuthError(404,"reminder_record_unavailable")
            if action in ("read","unread"):
                row.read_at=now_utc() if action=="read" else None
            elif action in ("archive","restore"):
                row.archived_at=now_utc() if action=="archive" else None
            else:
                raise AuthError(422,"reminder_invalid_action")
            return {"id":row.id,"read":row.read_at is not None,"archived":row.archived_at is not None}

    def delivery_history(self,offset):
        with self.db() as db:
            rows=db.execute(select(NotificationDeliveryAttempt,NotificationChannel.code)
                .join(Notification,Notification.id==NotificationDeliveryAttempt.notification_id)
                .join(NotificationChannel,NotificationChannel.id==Notification.channel_id)
                .where(NotificationDeliveryAttempt.owner_id==self.owner,Notification.owner_id==self.owner,
                    Notification.notification_type.in_(("reminder","reminder_digest")))
                .order_by(NotificationDeliveryAttempt.created_at.desc(),NotificationDeliveryAttempt.id).offset(offset).limit(26)).all()
            return {"items":[{"id":x.id,"notification_id":x.notification_id,"channel":code,"attempt":x.attempt_number,
                "status":x.status,"failure":x.failure_code,"attempted_at":x.attempted_at,
                "available_at":x.available_at} for x,code in rows[:25]],"more":len(rows)>25}
