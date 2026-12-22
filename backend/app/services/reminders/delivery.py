"""Persistent external delivery attempts. SMTP acceptance is not recipient delivery."""
from datetime import timedelta
from email.message import EmailMessage
from random import randint
import smtplib
import ssl
from uuid import uuid5
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.core.settings import PROJECT_ROOT
from app.models.identity import User
from app.models.reminders import Notification, NotificationChannel, NotificationDeliveryAttempt, Reminder, ReminderOccurrence, ReminderRule
from app.services.auth.store import AuthError
from app.services.encryption.keys import private_directory
from app.services.storage.local import LocalObjectStore
from .engine import CATCHUP
from .inbox import Inbox
from .store import AUTOMATED, now_utc
from .time_rules import quiet_until


class CaptureProvider:
    def __init__(self, config):
        self.config=config

    def send(self,recipient,subject,description):
        directory=self.config.mail_directory
        if directory is None:
            return "failed","capture_unavailable"
        target=directory.resolve()
        if target.is_relative_to(PROJECT_ROOT) or target in PROJECT_ROOT.parents:
            return "failed","capture_unavailable"
        try:
            private_directory(target,initialize=not target.exists())
            mail=build_message(self.config,recipient,subject,description)
            LocalObjectStore(target).put(mail.as_bytes())
        except (OSError,ValueError):
            return "failed","delivery_unknown"
        return "delivered","local_capture"


def build_message(config,recipient,subject,description):
    mail=EmailMessage()
    mail["From"],mail["To"],mail["Subject"]=config.mail_from,recipient,subject
    mail.set_content(description+"\n\nOpen LifeVault to view details:\n"+config.web_origin+"/app/notifications\n")
    return mail


class SMTPProvider:
    def __init__(self,config):
        self.config=config

    def send(self,recipient,subject,description):
        settings=self.config
        submitting=False
        accepted=False
        if not settings.smtp_host:
            return "failed","smtp_unavailable"
        try:
            mail=build_message(settings,recipient,subject,description)
            context=ssl.create_default_context()
            if settings.smtp_port==465:
                client=smtplib.SMTP_SSL(settings.smtp_host,settings.smtp_port,timeout=6,context=context)
            else:
                client=smtplib.SMTP(settings.smtp_host,settings.smtp_port,timeout=6)
            with client:
                if settings.smtp_port!=465:
                    client.starttls(context=context)
                if settings.smtp_username:
                    client.login(settings.smtp_username,settings.smtp_password.get_secret_value())
                submitting=True
                client.send_message(mail)
                accepted=True
            return "delivered","smtp_accepted"
        except smtplib.SMTPAuthenticationError:
            return "failed","smtp_authentication"
        except smtplib.SMTPRecipientsRefused:
            return "failed","recipient_refused"
        except (ssl.SSLError,ValueError):
            return "failed","smtp_configuration"
        except smtplib.SMTPResponseException as error:
            if accepted:
                return "delivered","smtp_accepted"
            return ("retry","provider_temporary") if 400<=error.smtp_code<500 else ("failed","provider_rejected")
        except (OSError,smtplib.SMTPException):
            if accepted:
                return "delivered","smtp_accepted"
            return ("failed","delivery_unknown") if submitting else ("retry","provider_unreachable")


class Delivery(Inbox):
    def retry(self,identifier):
        with self.db.begin() as db:
            self.lock(db)
            candidate=db.execute(self.attempt_query("email").where(NotificationDeliveryAttempt.id==identifier)
                .with_for_update(of=NotificationDeliveryAttempt)).one_or_none()
            if candidate is None:
                raise AuthError(404,"reminder_record_unavailable")
            attempt,note=candidate
            permitted={"smtp_authentication","capture_unavailable","smtp_configuration","smtp_unavailable",
                       "provider_temporary","provider_unreachable"}
            latest=db.scalar(select(NotificationDeliveryAttempt.attempt_number).where(
                NotificationDeliveryAttempt.owner_id==self.owner,NotificationDeliveryAttempt.notification_id==note.id)
                .order_by(NotificationDeliveryAttempt.attempt_number.desc()).limit(1))
            if attempt.status!="failed" or attempt.failure_code not in permitted or latest!=attempt.attempt_number or latest>=3:
                raise AuthError(409,"notification_retry_unavailable")
            identifier=uuid5(note.id,str(latest+1))
            db.add(NotificationDeliveryAttempt(id=identifier,notification_id=note.id,owner_id=self.owner,
                attempt_number=latest+1,status="retry",available_at=now_utc(),provider_idempotency_key=identifier))
            return {"id":identifier,"status":"retry"}

    def attempt_query(self,code):
        return (select(NotificationDeliveryAttempt,Notification)
                .join(Notification,Notification.id==NotificationDeliveryAttempt.notification_id)
                .join(NotificationChannel,NotificationChannel.id==Notification.channel_id)
                .where(NotificationDeliveryAttempt.owner_id==self.owner,Notification.owner_id==self.owner,
                       NotificationChannel.code==code,Notification.notification_type.in_(("reminder","reminder_digest"))))

    def claim(self,code,now):
        with self.db.begin() as db:
            self.lock(db)
            policy=self.preferences(db)
            stale=db.execute(self.attempt_query(code).where(NotificationDeliveryAttempt.status=="sending",
                NotificationDeliveryAttempt.attempted_at<now-timedelta(minutes=2)).limit(30).with_for_update(of=NotificationDeliveryAttempt)).all()
            for attempt,_ in stale:
                attempt.status,attempt.failure_code="failed","delivery_unknown"
            if code not in policy.channels or (code=="browser" and policy.browser_permission!="granted"):
                return None
            result=db.execute(self.attempt_query(code).where(NotificationDeliveryAttempt.status.in_(("pending","retry")),
                NotificationDeliveryAttempt.available_at<=now).order_by(NotificationDeliveryAttempt.available_at,NotificationDeliveryAttempt.id)
                .limit(15).with_for_update(of=NotificationDeliveryAttempt,skip_locked=True)).all()
            if not result:
                return None
            self.source_guard(db)
            current,truncated=self.discover(now.astimezone(ZoneInfo(policy.timezone)).date())
            eligible=self.eligible(db,current)
            for attempt,note in result:
                payload=self.unseal(note,"reminder_notification",note.payload_ciphertext)
                digest=note.notification_type=="reminder_digest"
                if not digest and payload["module"] not in policy.enabled_modules:
                    attempt.status,attempt.failure_code="failed","preference_suppressed"
                    continue
                if note.occurrence_id:
                    event=db.get(ReminderOccurrence,note.occurrence_id)
                    rule=db.get(ReminderRule,event.rule_id)
                    reminder=db.get(Reminder,rule.reminder_id)
                    if event.status=="snoozed" and event.available_at>now:
                        attempt.available_at=event.available_at
                        continue
                    if event.status not in ("pending","snoozed") or not rule.enabled or reminder.status!="active" or (
                        rule.recurrence_rule.startswith(AUTOMATED) and str(reminder.id) not in eligible):
                        if not truncated or not rule.enabled or reminder.status!="active":
                            attempt.status,attempt.failure_code="failed","source_ineligible"
                        continue
                    scheduled=max(note.created_at,event.available_at)
                else:
                    scheduled=note.created_at
                if scheduled<now-CATCHUP:
                    attempt.status,attempt.failure_code="failed","expired_delivery"
                    continue
                wait=quiet_until(now,policy.timezone,policy.quiet_start,policy.quiet_end,policy.quiet_days)
                if wait and not (payload["priority"]=="urgent" and policy.allow_urgent):
                    attempt.available_at=wait
                    continue
                attempt.status,attempt.attempted_at="sending",now
                return attempt.id,payload
        return None

    def finish(self,identifier,status,reason,now=None):
        now=now or now_utc()
        with self.db.begin() as db:
            self.lock(db)
            attempt=self.own(db,NotificationDeliveryAttempt,identifier,lock=True)
            if attempt.status!="sending":
                raise AuthError(409,"notification_attempt_unavailable")
            row=self.own(db,Notification,attempt.notification_id,lock=True)
            attempt.failure_code=reason
            if status=="retry" and attempt.attempt_number<3:
                attempt.status="failed"
                number=attempt.attempt_number+1
                db.add(NotificationDeliveryAttempt(owner_id=self.owner,notification_id=row.id,attempt_number=number,
                    status="retry",available_at=now+timedelta(seconds=(60*2**(number-2))+randint(0,30)),
                    provider_idempotency_key=uuid5(row.id,str(number))))
            elif status=="delivered":
                attempt.status="delivered"
                row.delivered_at=now
            else:
                attempt.status="failed"
        return {"id":identifier,"status":status}

    def email(self,provider,now=None):
        now=now or now_utc()
        claimed=self.claim("email",now)
        if not claimed:
            return False
        identifier,payload=claimed
        with self.db() as db:
            recipient=db.scalar(select(User.email_normalized).where(User.id==self.owner,
                User.status=="active",User.email_verified_at.is_not(None)))
        if not recipient:
            self.finish(identifier,"failed","recipient_unavailable",now)
        else:
            kind=payload["kind"]
            subject="LifeVault reminder"
            if kind in ("daily_digest","weekly_digest"):
                subject="LifeVault reminder digest"
                message=f"Your {kind.split('_')[0]} summary has {payload['count']} eligible items."
            else:
                message="You have an upcoming or due item in LifeVault."
            status,reason=provider.send(recipient,subject,message)
            self.finish(identifier,status,reason,now)
        return True

    def digest(self,now=None):
        now=now or now_utc()
        with self.db() as db:
            policy=self.preferences(db)
        local=now.astimezone(ZoneInfo(policy.timezone))
        if local.hour<9 or not (policy.daily_digest or policy.weekly_digest):
            return
        candidates,_=self.discover(local.date())
        with self.db.begin() as db:
            self.lock(db)
            for name,delta in (("daily",0),("weekly",7)):
                if not getattr(policy,name+"_digest") or (name=="weekly" and local.weekday()!=0):
                    continue
                limit=local.date()+timedelta(days=delta)
                sources={item["id"] for item in candidates if item["source_module"] in policy.enabled_modules
                         and item["due_on"]<=limit.isoformat()}
                scheduled=self.schedule(local.date()-timedelta(days=7),limit)
                personal={row["source"] for row in scheduled["items"] if row["module"]=="personal" and
                          "personal" in policy.enabled_modules and row["status"] in ("scheduled","due","overdue","snoozed")}
                count=len(sources)+len(personal)
                if not count:
                    continue
                for code in ("in_app","email"):
                    if code not in policy.channels:
                        continue
                    identifier=uuid5(self.owner,f"digest/{name}/{local.date()}/{code}")
                    if db.get(Notification,identifier):
                        continue
                    item={"title":name.capitalize()+" reminder digest","module":"personal","priority":"normal",
                        "kind":name+"_digest","link":"/app/reminders","count":count}
                    db.add(Notification(id=identifier,owner_id=self.owner,channel_id=self.channel_id(db,code),
                        notification_type="reminder_digest",dedupe_key=identifier,delivered_at=now if code=="in_app" else None,
                        created_at=now, payload_ciphertext=self.seal(identifier,"reminder_notification",item)))
                    db.flush()
                    if code=="email":
                        db.add(NotificationDeliveryAttempt(owner_id=self.owner,notification_id=identifier,attempt_number=1,
                            status="pending",available_at=now,provider_idempotency_key=uuid5(identifier,"1")))
