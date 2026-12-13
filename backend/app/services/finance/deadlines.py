"""Custom financial deadlines stored as dedicated user-owned reminder rules."""
from datetime import date
from typing import Literal
from uuid import UUID

from sqlalchemy import select

from app.models.assets import Asset
from app.models.reminders import Reminder, ReminderRule
from app.schemas.assets import Currency, Input, LinkInput, Money, Name, Notes
from app.services.assets import Assets
from app.services.auth.store import AuthError
from app.services.encryption.documents import utcnow
from .base import MODELS, next_due
from .reports import Finance


class DeadlineInput(Input):
    request_id: UUID
    revision: int | None = None
    title: Name
    notes: Notes = ""
    due_on: date
    amount: Money | None = None
    currency: Currency | None = None
    category: Name = "Other"
    priority: Literal["low", "normal", "high"] = "normal"
    cadence: Literal["monthly","weekly","yearly"] | None = None
    status: Literal["active","completed","cancelled"] = "active"
    asset_id: UUID | None = None
    document: LinkInput | None = None
    record_kind: Literal["bills","subscriptions","insurance","expenses","budgets","claims"] | None = None
    record_id: UUID | None = None


class FinanceWorkspace(Finance):
    def reminder_candidates(self, start, end):
        result = super().reminder_candidates(start, end)
        with self.db() as db:
            zone = self.zone(db).key
            today = self.today(db)
            asset_ids = db.scalars(select(Asset.id).where(Asset.owner_id == self.owner, Asset.deleted_at.is_(None))
                                   .order_by(Asset.created_at.desc(), Asset.id).limit(26)).all()
        result["truncated"] |= len(asset_ids) > 25
        for asset_id in asset_ids[:25]:
            for item in Assets.reminder_candidates(self, asset_id):
                if start <= item.due_on <= end:
                    result["items"].append({"id":item.idempotency_key,"record_id":item.source_id,"owner_id":self.owner,"asset_id":item.asset_id,
                        "source_module":"assets","timezone":zone,"priority":"normal","eligible":True,
                        "due_on":item.due_on,"kind":item.kind})
        if start <= today <= end:
            report = self.report(start, end)
            result["truncated"] |= report["budgets_truncated"]
            for item in report["budgets"]:
                if not item["starts_on"] <= today <= item["ends_on"]:
                    continue
                for crossing in item["threshold_candidates"]:
                    result["items"].append({"id":crossing["id"],"record_id":item["id"],"owner_id":self.owner,
                        "source_module":"finance","timezone":zone,"priority":"normal","eligible":True,
                        "due_on":today,"kind":"budget_threshold","percentage":crossing["percentage"]})
        result["items"].sort(key=lambda item: (item["due_on"],item["kind"],str(item["id"])))
        result["truncated"] |= len(result["items"]) > 250
        result["items"] = result["items"][:250]
        return result

    def calendar(self, start, end, *, include_cash=True):
        result = super().calendar(start, end, include_cash=include_cash)
        with self.db() as db:
            rows = db.execute(self.deadline_rows().where(
                Reminder.status == "active", ReminderRule.anchor_at >= self.at(db, start),
                ReminderRule.anchor_at <= self.at(db, end),
            ).order_by(ReminderRule.anchor_at).limit(251)).all()
            for reminder, rule in rows:
                item = self.deadline_view(db, reminder, rule)
                result["entries"].append({"id":reminder.id, "on":item["due_on"], "type":"deadlines",
                    "event":"custom_deadline", "status":reminder.status, "title":item["title"],
                    "currency":item.get("currency") or "", "amount":item.get("amount") or ""})
        result["entries"].sort(key=lambda item: (item["on"],item["type"],item["id"]))
        result["truncated"] |= len(result["entries"]) > 250
        result["entries"] = result["entries"][:250]
        return result

    def deadline_rows(self):
        return select(Reminder, ReminderRule).join(ReminderRule, ReminderRule.reminder_id == Reminder.id).where(
            Reminder.owner_id == self.owner, ReminderRule.owner_id == self.owner,
            ReminderRule.recurrence_rule.like("finance:%"))

    def deadline_view(self, db, reminder, rule):
        payload = self.open(reminder, "finance_deadline", reminder.label_ciphertext, {})
        return {**payload, "id": reminder.id, "status": reminder.status,
                "due_on": rule.anchor_at.astimezone(self.zone(db)).date(),
                "document": self.doc_view(db, payload.get("document"))}

    def deadlines(self, identifier=None):
        with self.db() as db:
            query = self.deadline_rows()
            if identifier:
                result = db.execute(query.where(Reminder.id == identifier)).one_or_none()
                if result is None:
                    raise AuthError(404, "finance_deadline_unavailable")
                item = self.deadline_view(db, *result)
                if item.get("deleted"):
                    raise AuthError(404, "finance_deadline_unavailable")
                return item
            rows = db.execute(query.order_by(ReminderRule.anchor_at, Reminder.id).limit(251)).all()
            items = [self.deadline_view(db, *row) for row in rows[:250]]
            return {"items": [item for item in items if not item.get("deleted")], "truncated": len(rows) > 250}

    def save_deadline(self, payload, identifier=None, revision=None, delete=False):
        with self.db.begin() as db:
            self.lock(db)
            creating = identifier is None
            identifier = identifier or self.uid("deadline", payload.request_id)
            pair = db.execute(self.deadline_rows().where(Reminder.id == identifier).with_for_update()).one_or_none()
            history = []
            if pair:
                reminder, rule = pair
                previous = self.deadline_view(db, reminder, rule)
                if creating:
                    return previous
                if previous.get("deleted") or previous["revision"] != revision:
                    raise AuthError(409, "finance_revision_conflict")
                history = previous.get("history", [])
                if len(history) >= 250:
                    raise AuthError(409, "finance_deadline_history_limit")
                history = [*history, {"status": previous["status"], "due_on": previous["due_on"].isoformat(),
                                      "recorded_at": utcnow().isoformat()}]
            elif creating:
                reminder = Reminder(id=identifier, owner_id=self.owner)
                rule = ReminderRule(owner_id=self.owner, reminder_id=identifier)
            else:
                raise AuthError(404, "finance_deadline_unavailable")
            if delete:
                content = self.open(reminder, "finance_deadline", reminder.label_ciphertext, {})
                content["deleted"] = True
                reminder.status = "cancelled"
            else:
                if (payload.amount is None) != (payload.currency is None) or bool(payload.record_kind) != bool(payload.record_id):
                    raise AuthError(422, "finance_deadline_invalid_link_or_currency")
                if payload.asset_id:
                    self.owned(db, Asset, payload.asset_id)
                if payload.record_id:
                    self.owned(db, MODELS[payload.record_kind], payload.record_id)
                reminder.document_id = self.doc(db, payload.document)
                self.refuse_payment_secrets(payload)
                content = self.payload(payload)
                reminder.status = payload.status
                due = payload.due_on
                anchor = (previous.get("anchor", due.day) if pair and previous["due_on"] == due else due.day)
                content["anchor"] = anchor
                if payload.status == "completed" and payload.cadence:
                    history.append({"status":"completed","due_on":due.isoformat(),"recorded_at":utcnow().isoformat()})
                    due = next_due(due, payload.cadence, anchor=anchor)
                    reminder.status = "active"
                rule.anchor_at = self.at(db, due)
                rule.timezone = self.zone(db).key
                rule.recurrence_rule = "finance:" + (payload.cadence or "once")
            content.update(revision=(revision or 0)+1, history=history)
            reminder.label_ciphertext = self.seal(identifier, "finance_deadline", content)
            reminder.cancelled_at = utcnow() if reminder.status == "cancelled" else None
            rule.enabled = reminder.status == "active"
            if creating:
                db.add(reminder)
                db.flush()
                db.add(rule)
            self.event(db, identifier, "finance_deadline_saved")
            db.flush()
            return self.deadline_view(db, reminder, rule)
