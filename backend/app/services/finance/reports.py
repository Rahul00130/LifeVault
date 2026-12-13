"""Calendar and analytics over confirmed cash postings and upcoming obligations."""
from collections import defaultdict
import csv
from datetime import date
from decimal import Decimal
from io import StringIO

from sqlalchemy import case, func, select

from app.models.assets import InsurancePolicy
from app.models.finance import Bill, BillPayment, Budget, Expense, ExpenseCategory, InsuranceClaim, Subscription
from app.services.auth.store import AuthError
from .base import csv_safe, monthly, next_due
from .ledger import Ledger


class Finance(Ledger):
    def recurrence(self, identifier, data):
        with self.db.begin() as db:
            self.lock(db)
            row = self.owned(db, Bill, identifier, lock=True)
            self.revision(row, data.revision)
            details = self.details("bills", row)
            if not row.recurrence_rule or row.deleted_at:
                raise AuthError(422, "finance_recurrence_unavailable")
            action = data.action
            due = date.fromisoformat(details["next_occurrence"])
            child = None
            if action in {"generate", "skip"}:
                if details.get("paused") or row.status == "cancelled":
                    raise AuthError(409, "finance_recurrence_paused")
                if action == "generate":
                    if details.get("variable") and data.amount is None:
                        raise AuthError(422, "finance_amount_required")
                    identity = self.uid("bill_occurrence", f"{row.id}:{due}")
                    if db.get(Bill, identity):
                        raise AuthError(409, "finance_occurrence_exists")
                    child = Bill(id=identity, owner_id=self.owner, category_id=row.category_id,
                        amount=row.amount if data.amount is None else data.amount, currency=row.currency,
                        due_on=due, status="pending", revision=1,
                        title_ciphertext=self.seal(identity, "finance_bill_title", self.open(row, "finance_bill_title", row.title_ciphertext, "")),
                        vendor_ciphertext=self.seal(identity, "finance_bill_provider", self.open(row, "finance_bill_provider", row.vendor_ciphertext, "")),
                        details_ciphertext=self.seal(identity, "finance_bills", {"template_id": str(row.id)}))
                    db.add(child)
                details["next_occurrence"] = next_due(due, row.recurrence_rule, details.get("interval", 1), details.get("anchor", due.day)).isoformat()
            elif action == "reschedule":
                if not data.due_on:
                    raise AuthError(422, "finance_due_date_required")
                details["next_occurrence"], details["anchor"] = data.due_on.isoformat(), data.due_on.day
            elif action == "cancel":
                row.status = "cancelled"
                details["paused"] = True
            else:
                if row.status == "cancelled":
                    raise AuthError(409, "finance_recurrence_cancelled")
                details["paused"] = action == "pause"
            row.details_ciphertext = self.seal(row.id, "finance_bills", details)
            row.revision += 1
            self.event(db, row.id, "finance_recurrence_changed")
            db.flush()
            return {"template": self.view(db, "bills", row), "occurrence": self.view(db, "bills", child) if child else None}

    def period(self, start, end):
        if end < start or (end - start).days > 730:
            raise AuthError(422, "finance_invalid_report_period")

    def ledger_rows(self, start, end):
        return (Expense.owner_id == self.owner, Expense.deleted_at.is_(None),
                Expense.occurred_on >= start, Expense.occurred_on <= end)

    def report(self, start, end):
        self.period(start, end)
        signed = case((Expense.kind == "expense", Expense.amount), else_=-Expense.amount)
        with self.db() as db:
            today = self.today(db)
            groups = db.execute(select(Expense.currency, Expense.category_id, Expense.occurred_on, func.sum(signed))
                .where(*self.ledger_rows(start, end)).group_by(Expense.currency, Expense.category_id, Expense.occurred_on)
                .order_by(Expense.occurred_on, Expense.currency, Expense.category_id))
            total, category, daily = defaultdict(Decimal), defaultdict(Decimal), defaultdict(Decimal)
            for currency, key, on, value in groups:
                total[currency] += value
                category[currency, key] += value
                daily[currency, on] += value
            budgets = []
            for row in db.scalars(select(Budget).where(Budget.owner_id == self.owner, Budget.deleted_at.is_(None),
                                        Budget.starts_on <= end, Budget.ends_on >= start).order_by(Budget.starts_on).limit(251)):
                filters = list(self.ledger_rows(row.starts_on, row.ends_on)) + [Expense.currency == row.currency]
                if row.category_id:
                    filters.append(Expense.category_id == row.category_id)
                spent = db.scalar(select(func.coalesce(func.sum(signed), 0)).where(*filters))
                percent = spent * 100 / row.amount if row.amount else None
                elapsed_days = (min(today, row.ends_on) - row.starts_on).days + 1
                remaining_days = (row.ends_on - max(today, row.starts_on)).days + 1
                remaining = row.amount - spent
                threshold = ("zero_budget" if percent is None else "limit_reached" if percent >= 100
                             else "near_limit" if percent >= 80 else "half_used" if percent >= 50 else "within_budget")
                budget = self.view(db, "budgets", row)
                reached = [warning for warning in budget["thresholds"] if percent is not None and percent >= warning]
                budgets.append({**budget, "spent": str(spent), "remaining": str(remaining), "thresholds_reached":reached,
                                "threshold_candidates":[{"id":self.uid("budget_threshold", f"{row.id}:{row.starts_on}:{row.ends_on}:{row.currency}:{row.category_id}:{warning}"),"percentage":warning} for warning in reached],
                                "over_budget": spent > row.amount, "percent": str(percent) if percent is not None else None,
                                "overspending": str(max(-remaining, Decimal(0))), "threshold": threshold,
                                "daily_average": str(spent / elapsed_days) if elapsed_days > 0 else None,
                                "remaining_daily_allowance": str(max(remaining, Decimal(0)) / remaining_days)
                                    if today >= row.starts_on and remaining_days > 0 else None})
            charges = defaultdict(Decimal)
            subscriptions = db.scalars(select(Subscription).where(Subscription.owner_id == self.owner,
                        Subscription.deleted_at.is_(None), Subscription.status == "active"))
            for row in subscriptions:
                details = self.details("subscriptions", row)
                charges[row.currency] += monthly(row.amount, row.recurrence_rule, details.get("interval", 1))
            outstanding = defaultdict(Decimal)
            paid = select(func.coalesce(func.sum(BillPayment.amount), 0)).where(
                BillPayment.owner_id == self.owner, BillPayment.bill_id == Bill.id,
                BillPayment.status == "completed").scalar_subquery()
            for code, value in db.execute(select(Bill.currency, func.sum(func.greatest(Bill.amount - paid, 0)))
                    .where(Bill.owner_id == self.owner, Bill.deleted_at.is_(None), Bill.status != "cancelled")
                    .group_by(Bill.currency)):
                if value:
                    outstanding[code] = value
            active_policies = db.scalar(select(func.count()).select_from(InsurancePolicy).where(
                InsurancePolicy.owner_id == self.owner, InsurancePolicy.deleted_at.is_(None),
                InsurancePolicy.status == "active", InsurancePolicy.starts_on <= today,
                (InsurancePolicy.expires_on.is_(None) | (InsurancePolicy.expires_on >= today))))
            return {"start": start, "end": end, "actual": {k: str(v) for k, v in total.items()},
                "outstanding_bills": {k: str(v) for k, v in outstanding.items()}, "active_policies": active_policies,
                "subscription_monthly_estimate": {k: str(v.quantize(Decimal("0.0001"))) for k, v in charges.items()},
                "daily": [{"currency": c, "on": on, "amount": str(v)} for (c, on), v in daily.items()],
                "categories": [{"currency": c, "category_id": key, "amount": str(v)} for (c, key), v in category.items()],
                "budgets": budgets[:250], "budgets_truncated": len(budgets) > 250}

    def calendar(self, start, end, *, include_cash=True):
        self.period(start, end)
        entries = []
        with self.db() as db:
            for kind, model, column in (("bills", Bill, Bill.due_on), ("subscriptions", Subscription, Subscription.renewal_on),
                                        ("insurance", InsurancePolicy, InsurancePolicy.renewal_on),
                                        ("insurance", InsurancePolicy, InsurancePolicy.expires_on)):
                rows = db.scalars(select(model).where(model.owner_id == self.owner, model.deleted_at.is_(None),
                    column >= start, column <= end).order_by(column, model.id).limit(251))
                for row in rows:
                    data = self.view(db, kind, row)
                    on = getattr(row, column.key)
                    entries.append({"id": row.id, "on": on, "type": kind, "event": column.key,
                        "status": data["status"], "title": data.get("title") or data.get("provider") or "Policy",
                        "currency": row.currency, "amount": data.get("outstanding", data.get("amount", data.get("premium")))})
            if include_cash:
                for row in db.scalars(select(Expense).where(*self.ledger_rows(start, end)).order_by(Expense.occurred_on, Expense.id).limit(251)):
                    entries.append({"id": row.id, "on": row.occurred_on, "type": "expenses", "event": row.kind,
                        "status": "recorded", "title": row.kind.capitalize(), "currency": row.currency, "amount": str(row.amount)})
            for kind, model, field in (("insurance", InsurancePolicy, "premium_due_on"),
                                       ("subscriptions", Subscription, "trial_end"),
                                       ("claims", InsuranceClaim, "follow_up_on"),
                                       ("bills", Bill, "next_occurrence")):
                query = select(model).where(model.owner_id == self.owner,
                    model.status.notin_(("cancelled","paused","settled","rejected")))
                if hasattr(model,"deleted_at"):
                    query = query.where(model.deleted_at.is_(None))
                for row in db.scalars(query.order_by(model.created_at.desc(),model.id).limit(251)):
                    info = self.details(kind, row)
                    raw = info.get(field)
                    if not raw or not start.isoformat() <= raw <= end.isoformat() or info.get("paused"):
                        continue
                    view = self.view(db, kind, row)
                    entries.append({"id":row.id,"on":date.fromisoformat(raw),"type":kind,"event":field,
                        "status":"scheduled","title":view.get("title") or view.get("provider") or "Commitment",
                        "currency":getattr(row,"currency",""),"amount":view.get("amount",view.get("premium",""))})
        entries.sort(key=lambda x: (x["on"], x["type"], str(x["id"])))
        return {"entries": entries[:250], "truncated": len(entries) > 250}

    def reminder_candidates(self, start, end):
        calendar = self.calendar(start, end, include_cash=False)
        mapped = {"due_on": "bill_due", "expires_on": "insurance_expiry", "custom_deadline": "custom_financial_deadline",
                  "premium_due_on": "insurance_premium", "trial_end": "subscription_trial_end",
                  "follow_up_on": "insurance_claim_followup", "next_occurrence": "recurring_bill"}
        active = []
        for entry in calendar["entries"]:
            if entry["type"] == "expenses" or entry["status"] in {"cancelled", "paid", "overpaid", "paused", "draft"}:
                continue
            kind = mapped.get(entry["event"], "subscription_renewal" if entry["type"] == "subscriptions" else "insurance_renewal")
            if kind == "bill_due" and entry["status"] == "overdue":
                kind = "bill_overdue"
            active.append((entry["id"], entry["on"], kind))
        extras = ((Bill, "bills", (("next_occurrence", "recurring_bill"),)),
                  (InsurancePolicy, "insurance", (("premium_due_on", "insurance_premium"),)),
                  (InsuranceClaim, "claims", (("follow_up_on", "insurance_claim_followup"),)),
                  (Subscription, "subscriptions", (("trial_end", "subscription_trial_end"),)))
        truncated = calendar["truncated"]
        with self.db() as db:
            for model, record_kind, rules in extras:
                query = select(model).where(model.owner_id == self.owner,
                       model.status.notin_(("cancelled", "paused", "expired", "settled", "rejected")))
                if hasattr(model, "deleted_at"):
                    query = query.where(model.deleted_at.is_(None))
                rows = db.scalars(query.order_by(model.created_at.desc(), model.id).limit(251)).all()
                truncated |= len(rows) > 250
                for row in rows[:250]:
                    details = self.details(record_kind, row)
                    for field, kind in rules:
                        value = details.get(field)
                        if value and start.isoformat() <= value <= end.isoformat() and not details.get("paused"):
                            active.append((row.id, date.fromisoformat(value), kind))
        active.sort(key=lambda item: (item[1], item[2], item[0]))
        with self.db() as db:
            timezone = self.zone(db).key
        active = list(dict.fromkeys(active))
        return {"items": [{"id": self.uid("reminder", f"{identifier}:{on}:{'bill_due' if kind == 'bill_overdue' else kind}"), "record_id": identifier,
                           "owner_id":self.owner, "source_module":"finance", "timezone":timezone,
                           "priority":"high" if kind=="bill_overdue" else "normal", "eligible":True,
                           "due_on": on, "kind": kind} for identifier, on, kind in active[:250]],
                "truncated": truncated or len(active) > 250}

    def export(self, start, end):
        self.period(start, end)
        output = StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(("Date", "Currency", "Amount", "Kind", "Category", "Description"))
        with self.db() as db:
            rows = db.execute(select(Expense, ExpenseCategory.label).join(ExpenseCategory)
                .where(*self.ledger_rows(start, end)).order_by(Expense.occurred_on, Expense.id).limit(5001)).all()
            if len(rows) > 5000:
                raise AuthError(422, "finance_export_narrow_period")
            for row, category in rows:
                details = self.open(row, "finance_expense", row.description_ciphertext, {})
                writer.writerow((row.occurred_on, row.currency, row.amount if row.kind == "expense" else -row.amount,
                                 row.kind, csv_safe(category), csv_safe(details.get("title", ""))))
        return output.getvalue()
