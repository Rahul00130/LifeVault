"""Candidate reconciliation and durable reminder occurrence generation."""
from datetime import date, time, timedelta
from uuid import UUID, uuid5
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert

from app.models.documents import Document
from app.models.reminders import Notification, NotificationChannel, NotificationDeliveryAttempt, NotificationPreference, Reminder, ReminderOccurrence, ReminderRule
from app.schemas.reminders import RuleOverride
from app.services.auth.store import AuthError
from app.services.finance.deadlines import FinanceWorkspace
from .store import ACTIVE_OCCURRENCES, AUTOMATED, PERSONAL, ReminderStore, now_utc
from .time_rules import civil_time, occurrences, quiet_until

HORIZON = 95
CATCHUP = timedelta(days=2)


def proposed_rule(item, policy, now):
    """Prefer the user's lead times and add a preparation window when useful."""
    local = now.astimezone(ZoneInfo(item["timezone"]))
    days = (date.fromisoformat(item["due_on"]) - local.date()).days
    module = item["source_module"]
    kind = item["kind"]
    if module not in policy.enabled_modules:
        return None, "This module is paused in notification settings."
    if kind == "budget_threshold":
        return None, "Budget alerts follow the recorded threshold crossing."
    if days < 0 or (days == 0 and local.hour >= 9):
        return None, "The scheduled time has passed. Review the record before rescheduling."
    lead = 14 if module == "documents" or "warranty" in kind or "insurance" in kind else 3
    offsets = {0, lead, *policy.module_offsets.get(module, [])}
    upcoming = sorted((n for n in offsets if 0 <= n < days or
                       (n == days and local.hour < 9)), reverse=True)
    offsets = sorted({*upcoming[:7], 0}, reverse=True)
    priority = item.get("priority", "normal")
    if days <= 3 and priority in {"low", "normal"}:
        priority = "high"
    timing = "today" if not days else f"in {days} day{'s' if days != 1 else ''}"
    reason = f"Due {timing}. Schedule at 09:00 in {item['timezone']} using your notification preferences."
    return RuleOverride(offsets=offsets, priority=priority).model_dump(mode="json"), reason


class ReminderEngine(ReminderStore):
    def source_guard(self,db):
        from app.services.documents.vault import _operation_key
        db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:owner,808))"),{"owner":str(self.owner)})
        db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:owner,707))"),{"owner":str(self.owner)})
        db.execute(text("SELECT pg_advisory_xact_lock(:key)"),{"key":_operation_key(self.owner)})

    def override_id(self, item):
        kind="bill_due" if item["kind"]=="bill_overdue" else item["kind"]
        return uuid5(self.owner,f"reminder-rule/{item['source_module']}/{item['record_id']}/{kind}")

    def overrides(self,db,items):
        identifiers={self.override_id(item) for item in items}
        rows=db.scalars(select(NotificationPreference).where(NotificationPreference.owner_id==self.owner,
            NotificationPreference.id.in_(identifiers)))
        return {row.id:RuleOverride.model_validate(self.unseal(row,"reminder_rule_override",row.settings_ciphertext)) for row in rows}

    def suggestions(self):
        now = now_utc()
        with self.db() as db:
            policy = self.preferences(db)
        items,truncated=self.discover(now.astimezone(ZoneInfo(policy.timezone)).date())
        with self.db() as db:
            rules=self.overrides(db,items)
        selected=[]
        for item in items:
            rule=rules.get(self.override_id(item),RuleOverride())
            if not rule.dismissed:
                proposal, reason = proposed_rule(item, policy, now)
                selected.append({**item, "rule": rule.model_dump(mode="json"),
                                 "proposal": proposal if rule.enabled else None, "reason": reason})
        selected.sort(key=lambda item: (item["due_on"], item["id"]))
        return {"items":selected[:40],"truncated":truncated or len(selected)>40}

    def save_override(self,identifier,data):
        with self.db() as db:
            zone = ZoneInfo(self.preferences(db).timezone)
        items,_=self.discover(now_utc().astimezone(zone).date())
        item=next((item for item in items if item["id"]==str(identifier)),None)
        if item is None:
            raise AuthError(404,"reminder_record_unavailable")
        key=self.override_id(item)
        with self.db.begin() as db:
            self.lock(db)
            row=db.get(NotificationPreference,key)
            if row is None:
                row=NotificationPreference(id=key,owner_id=self.owner,channel_id=self.channel_id(db,"in_app"),
                    notification_type="ro:"+str(key),enabled=True)
                db.add(row)
            row.settings_ciphertext=self.seal(key,"reminder_rule_override",data.model_dump(mode="json"))
        return data

    def eligible(self,db,items):
        rules=self.overrides(db,items)
        return {item["id"] for item in items if rules.get(self.override_id(item),RuleOverride()).enabled}

    def discover(self, today):
        finance = FinanceWorkspace(self.vault_actor(),self.vault)
        start,end = today-timedelta(days=7),today+timedelta(days=HORIZON)
        result = finance.reminder_candidates(start,end)
        with self.db() as db:
            timezone = self.preferences(db).timezone
            documents = db.execute(select(Document.id,Document.expires_on).where(
                Document.owner_id==self.owner,Document.deleted_at.is_(None),Document.status=="available",
                Document.expires_on.between(start,end)).order_by(Document.expires_on,Document.id).limit(101)).all()
        entries = [{**item,"id":str(item["id"]),"record_id":str(item["record_id"]),"owner_id":str(self.owner),
                    "asset_id":str(item["asset_id"]) if item.get("asset_id") else None,
                    "due_on":item["due_on"].isoformat()} for item in result["items"]]
        for identifier,due in documents[:100]:
            entries.append({"id":str(uuid5(self.owner,f"document_expiry/{identifier}/{due}")),"record_id":str(identifier),
                            "owner_id":str(self.owner),"source_module":"documents","timezone":timezone,"kind":"document_expiry",
                            "due_on":due.isoformat(),"priority":"normal","eligible":True})
        return entries,result["truncated"] or len(documents)>100

    def reconcile(self, now=None):
        now = now or now_utc()
        with self.db() as db:
            policy = self.preferences(db)
        from zoneinfo import ZoneInfo
        today = now.astimezone(ZoneInfo(policy.timezone)).date()
        candidates,truncated = self.discover(today)
        with self.db.begin() as db:
            self.lock(db)
            policy = self.preferences(db)
            accepted = set()
            pending = []
            overrides=self.overrides(db,candidates)
            for item in candidates:
                module = item["source_module"]
                override=overrides.get(self.override_id(item),RuleOverride())
                if module not in policy.enabled_modules or not override.enabled:
                    continue
                if override.priority:
                    item={**item,"priority":override.priority}
                origin = date.fromisoformat(item["due_on"])
                # Stable budget crossing identity persists even when today's evaluation date changes.
                identifier = UUID(item["id"])
                row = db.get(Reminder,identifier)
                if row is None:
                    row = Reminder(id=identifier,owner_id=self.owner,status="active",
                        label_ciphertext=self.seal(identifier,"automatic_reminder",item))
                    db.add(row)
                    db.flush()
                if row.status!="active":
                    continue
                stored=self.unseal(row,"automatic_reminder",row.label_ciphertext)
                if item["kind"]=="budget_threshold":
                    item=stored
                    origin=date.fromisoformat(item["due_on"])
                elif stored!=item:
                    row.label_ciphertext=self.seal(identifier,"automatic_reminder",item)
                offsets = [0] if item["kind"]=="budget_threshold" else (
                    override.offsets if override.offsets is not None else policy.module_offsets.get(module,[0]))
                for offset in offsets:
                    rule_id = uuid5(identifier,f"automatic/{offset}/{item['timezone']}")
                    accepted.add(rule_id)
                    rule = db.get(ReminderRule,rule_id)
                    if rule is None:
                        rule = ReminderRule(id=rule_id,owner_id=self.owner,reminder_id=row.id,
                            timezone=item["timezone"],recurrence_rule=f"{AUTOMATED}{offset}",
                            anchor_at=civil_time(origin,time(9),item["timezone"]),lead_minutes=max(0,offset*1440),enabled=True)
                        db.add(rule)
                        db.flush()
                    rule.enabled=True
                    self.collect_occurrence(pending,rule,civil_time(origin-timedelta(days=offset),time(9),rule.timezone),now)
            rules = db.scalars(select(ReminderRule).where(ReminderRule.owner_id==self.owner,
                ReminderRule.recurrence_rule.startswith(AUTOMATED),ReminderRule.enabled.is_(True)).limit(2000))
            for rule in rules:
                if rule.id not in accepted and (not truncated or not policy.enabled_modules):
                    rule.enabled=False
                    self.cancel_occurrences(db,rule)
            manual=db.execute(select(Reminder,ReminderRule).join(ReminderRule,ReminderRule.reminder_id==Reminder.id).where(
                Reminder.owner_id==self.owner,ReminderRule.owner_id==self.owner,Reminder.status=="active",
                ReminderRule.enabled.is_(True),ReminderRule.recurrence_rule.startswith(PERSONAL))
                .order_by(ReminderRule.anchor_at,ReminderRule.id).limit(1000)).all()
            payloads = {}
            for row, rule in manual:
                if "personal" not in policy.enabled_modules:
                    continue
                if row.id not in payloads:
                    payloads[row.id] = self.unseal(row,"manual_reminder",row.label_ciphertext)
                payload = payloads[row.id]
                anchor=date.fromisoformat(payload["day"])
                offset=int(rule.recurrence_rule.removeprefix(PERSONAL))
                clock=time.fromisoformat(payload["clock"])
                local=now.astimezone(ZoneInfo(rule.timezone)).date()
                for day in occurrences(anchor,payload["cadence"],payload["interval"],
                        local+timedelta(days=offset)-CATCHUP,local+timedelta(days=offset+7)):
                    self.collect_occurrence(pending,rule,civil_time(day-timedelta(days=offset),clock,rule.timezone),now)
            statement = insert(ReminderOccurrence).on_conflict_do_nothing()
            for offset in range(0, len(pending), 250):
                db.execute(statement, pending[offset:offset+250])
        return len(candidates)

    def collect_occurrence(self, pending, rule, scheduled, now):
        if scheduled < now-CATCHUP:
            return
        identifier=uuid5(rule.id,scheduled.isoformat())
        pending.append(dict(id=identifier,owner_id=self.owner,rule_id=rule.id,
                            scheduled_at=scheduled,available_at=scheduled,status="pending"))

    def cancel_occurrences(self,db,rule):
        from sqlalchemy import update
        db.execute(update(ReminderOccurrence).where(ReminderOccurrence.owner_id==self.owner,
            ReminderOccurrence.rule_id==rule.id,ReminderOccurrence.status.in_(ACTIVE_OCCURRENCES)).values(status="cancelled"))

    def message(self, row, rule):
        if rule.recurrence_rule.startswith(PERSONAL):
            payload=self.unseal(row,"manual_reminder",row.label_ciphertext)
            return {"title":payload["title"],"module":"personal","priority":payload["priority"],
                    "kind":"personal_reminder","source":str(row.id),"link":"/app/reminders/"+str(row.id)}
        item=self.unseal(row,"automatic_reminder",row.label_ciphertext)
        module=item["source_module"]
        kind=item["kind"]
        link="/app/finance/calendar"
        if module=="documents":
            link="/app/vault/documents/"+item["record_id"]
        elif module=="assets":
            link="/app/assets"+("/"+item["asset_id"] if item.get("asset_id") else "")
        elif module=="finance":
            routes=(("insurance_claim","claims"),("insurance","insurance"),("subscription","subscriptions"),
                    ("bill","bills"),("recurring_bill","bills"),("budget","budgets"),("custom","deadlines"))
            for prefix,target in routes:
                if kind.startswith(prefix):
                    link=f"/app/{target}/{item['record_id']}"
                    break
        return {"title":kind.replace("_"," ").capitalize(),"module":module,"priority":item["priority"],
                "kind":kind,"source":item["record_id"],"link":link}

    def publish(self, now=None):
        now=now or now_utc()
        from zoneinfo import ZoneInfo
        with self.db.begin() as db:
            self.lock(db)
            self.source_guard(db)
            policy=self.preferences(db)
            discovered,truncated=self.discover(now.astimezone(ZoneInfo(policy.timezone)).date())
            eligible=self.eligible(db,discovered)
            channels={code:identifier for code,identifier in db.execute(select(NotificationChannel.code,NotificationChannel.id))}
            due=db.execute(select(ReminderOccurrence,ReminderRule,Reminder)
                .join(ReminderRule,ReminderRule.id==ReminderOccurrence.rule_id).join(Reminder,Reminder.id==ReminderRule.reminder_id)
                .where(ReminderOccurrence.owner_id==self.owner,ReminderOccurrence.status.in_(ACTIVE_OCCURRENCES),
                       ReminderOccurrence.available_at<=now,ReminderRule.enabled.is_(True),Reminder.status=="active",
                       ReminderRule.recurrence_rule.startswith(PERSONAL) | ReminderRule.recurrence_rule.startswith(AUTOMATED),
                       (ReminderOccurrence.status=="snoozed") | ~select(Notification.id).where(
                           Notification.owner_id==self.owner,Notification.occurrence_id==ReminderOccurrence.id).exists())
                .order_by(ReminderOccurrence.available_at,ReminderOccurrence.id).limit(30).with_for_update(of=ReminderOccurrence,skip_locked=True)).all()
            for event,rule,row in due:
                if not rule.recurrence_rule.startswith(PERSONAL) and str(row.id) not in eligible:
                    if not truncated:
                        event.status="cancelled"
                    continue
                if event.available_at < now-CATCHUP:
                    event.status="dismissed"; event.dismissed_at=now
                    continue
                message=self.message(row,rule)
                if message["module"] not in policy.enabled_modules:
                    event.status="dismissed"
                    event.dismissed_at=now
                    continue
                allowed=policy.channels
                if message["module"]=="personal":
                    allowed=[code for code in allowed if code in self.unseal(row,"manual_reminder",row.label_ciphertext)["channels"]]
                if not allowed:
                    event.status="dismissed"
                    event.dismissed_at=now
                    continue
                for code in allowed:
                    wait=quiet_until(now,policy.timezone,policy.quiet_start,policy.quiet_end,policy.quiet_days)
                    if message["priority"]=="urgent" and policy.allow_urgent:
                        wait=None
                    notification_id=uuid5(event.id,code)
                    if db.get(Notification,notification_id):
                        continue
                    note=Notification(id=notification_id,owner_id=self.owner,occurrence_id=event.id,
                        channel_id=channels[code],notification_type="reminder",dedupe_key=notification_id,
                        payload_ciphertext=self.seal(notification_id,"reminder_notification",message),
                        delivered_at=now if code=="in_app" else None)
                    db.add(note)
                    db.flush()
                    if code!="in_app":
                        db.add(NotificationDeliveryAttempt(owner_id=self.owner,notification_id=note.id,attempt_number=1,
                            status="pending",available_at=wait or now,provider_idempotency_key=uuid5(note.id,"1")))
                if event.status=="snoozed":
                    event.status="pending"
                    event.snoozed_until=None
        return len(due)
