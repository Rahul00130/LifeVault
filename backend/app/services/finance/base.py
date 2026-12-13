"""Finance integrates the existing verified vault and encryption boundary."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal
import re
from uuid import uuid4, uuid5

from sqlalchemy import select, text

from app.models.assets import Asset, InsurancePolicy, InsuranceRenewal, InsuranceType, ServiceRecord
from app.models.documents import Document
from app.models.finance import Bill, BillCategory, Budget, Expense, ExpenseCategory, InsuranceClaim, Subscription
from app.models.operations import AuditLog
from app.services.assets import Assets, add_months
from app.services.auth.store import AuthError

MODELS = {"bills": Bill, "subscriptions": Subscription, "insurance": InsurancePolicy,
          "expenses": Expense, "budgets": Budget, "claims": InsuranceClaim}
REFERENCE = {"bills": BillCategory, "insurance": InsuranceType, "expenses": ExpenseCategory}
MONTHS = {"monthly": 1, "quarterly": 3, "half_yearly": 6, "yearly": 12}
LIMIT = 250


def next_due(on, cadence, interval=1, anchor=None):
    try:
        if cadence in MONTHS:
            target = add_months(on, MONTHS[cadence] * interval)
            if anchor:
                from calendar import monthrange
                target = target.replace(day=min(anchor, monthrange(target.year, target.month)[1]))
            return target
        return on + timedelta(days=(7 if cadence == "weekly" else 1) * interval)
    except (OverflowError, ValueError):
        raise AuthError(422, "finance_date_out_of_range") from None


def monthly(amount, cadence, interval=1):
    if cadence in MONTHS:
        return amount / (MONTHS[cadence] * interval)
    return amount * Decimal(365) / (12 * (7 if cadence == "weekly" else 1) * interval)


def csv_safe(value):
    text_value = str(value)
    head = text_value.lstrip()
    return "'" + text_value if text_value.startswith(("\r", "\n", "\t")) or head.startswith(("=", "+", "-", "@", "\uff1d", "\uff0b", "\uff0d", "\uff20")) else text_value


class FinanceBase(Assets):
    def owned(self, db, model, identifier, *, lock=False):
        query = select(model).where(model.owner_id == self.owner, model.id == identifier)
        row = db.scalar(query.with_for_update() if lock else query)
        if row is None:
            raise AuthError(404, "finance_record_unavailable")
        return row

    def event(self, db, identifier, code):
        db.add(AuditLog(actor_id=self.owner, subject_id=self.owner, resource_id=identifier,
                        resource_kind="finance", event_code=code, outcome="allowed"))

    def uid(self, domain, value):
        return uuid5(self.owner, f"finance/{domain}/{value}")

    def lock(self, db):
        db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:owner, 808))"), {"owner": str(self.owner)})

    def revision(self, row, expected):
        if row.revision != expected:
            raise AuthError(409, "finance_revision_conflict")

    def reference(self, db, kind, identifier):
        if not db.get(REFERENCE[kind], identifier):
            raise AuthError(422, "finance_category_unavailable")

    def catalogs(self):
        with self.db() as db:
            return {key: [{"id": row.id, "label": row.label, "code": row.code}
                          for row in db.scalars(select(model).order_by(model.label))]
                    for key, model in REFERENCE.items()}

    def doc(self, db, link):
        if link:
            self.validate_document(db, link.document_id, link.version_id)
            return link.document_id
        return None

    def doc_view(self, db, link):
        if not link:
            return None
        from uuid import UUID
        target = UUID(str(link["document_id"]))
        status = db.scalar(select(Document.status).where(Document.owner_id == self.owner,
                           Document.id == target, Document.deleted_at.is_(None)))
        return {**link, "available": status == "available"}

    def refuse_payment_secrets(self, data):
        # Dedicated payment-method fields accept labels rather than payment credentials.
        for key in ("payment_method", "account_label", "reference"):
            value = getattr(data, key, "")
            if re.search(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)", value) or re.search(
                r"\b(cvv|pin|otp|password)\s*[:=]", value, re.I
            ):
                raise AuthError(422, "finance_payment_credentials_forbidden")

    def at(self, db, on):
        return datetime.combine(on, time(12), tzinfo=self.zone(db))

    def timestamp_date(self, db, value):
        return value.astimezone(self.zone(db)).date() if value is not None else None

    def due_status(self, row, today, paid=Decimal(0), details=None):
        details = details or {}
        if row.deleted_at:
            return "archived"
        if row.status == "cancelled":
            return "cancelled"
        if details.get("dispute"):
            return "disputed"
        if paid > row.amount:
            return "overpaid"
        if paid == row.amount:
            return "paid"
        if row.due_on < today:
            return "overdue"
        return "partially_paid" if paid else "unpaid"

    def source(self, db, amount, currency, asset_id, service_id):
        if asset_id and service_id:
            raise AuthError(422, "finance_one_asset_source")
        if asset_id:
            row = self.owned(db, Asset, asset_id)
            actual = row.purchase_price
        elif service_id:
            row = self.owned(db, ServiceRecord, service_id)
            if self.service(row).get("removed"):
                raise AuthError(404, "finance_record_unavailable")
            actual = row.expense_amount
        else:
            return None
        if actual != amount or row.currency != currency:
            raise AuthError(422, "finance_asset_source_amount_mismatch")
        return (Expense.asset_id if asset_id else Expense.service_id, row.id)

    def posting(self, db, *, identifier, category_id, amount, currency, occurred_on, detail,
                invoice_document=None, bill_payment=None, subscription_payment=None, renewal=None,
                asset_id=None, service_id=None):
        match = self.source(db, amount, currency, asset_id, service_id)
        row = None
        if match:
            column, value = match
            row = db.scalar(select(Expense).where(Expense.owner_id == self.owner, column == value).with_for_update())
        if row:
            if row.deleted_at or not any((bill_payment, subscription_payment, renewal)) or any(
                (row.bill_payment_id, row.subscription_payment_id, row.renewal_id)
            ):
                raise AuthError(409, "finance_source_already_posted")
            if row.amount != amount or row.currency != currency:
                raise AuthError(422, "finance_asset_source_amount_mismatch")
            row.bill_payment_id, row.subscription_payment_id, row.renewal_id = bill_payment, subscription_payment, renewal
            row.revision += 1
            return row
        if invoice_document and db.scalar(select(Expense.id).where(
                Expense.owner_id == self.owner, Expense.invoice_document_id == invoice_document)):
            if not any((bill_payment, subscription_payment, renewal)):
                raise AuthError(409, "finance_document_already_posted")
            # A single receipt may support multiple confirmed payments. Payment records
            # retain their own verified document links; the ledger anchor is unique.
            invoice_document = None
        row = Expense(id=identifier, owner_id=self.owner, posting_key=identifier, category_id=category_id,
                      amount=amount, currency=currency, kind="expense", occurred_on=occurred_on,
                      invoice_document_id=invoice_document, asset_id=asset_id, service_id=service_id,
                      bill_payment_id=bill_payment, subscription_payment_id=subscription_payment, renewal_id=renewal,
                      description_ciphertext=self.seal(identifier, "finance_expense", detail), revision=1)
        db.add(row)
        return row

    def expense_view(self, db, row):
        details = self.open(row, "finance_expense", row.description_ciphertext, {})
        return {**details, "id": row.id, "kind": row.kind, "asset_id": row.asset_id, "service_id": row.service_id,
                "parent_id": row.parent_id, "category_id": row.category_id, "revision": row.revision,
                "amount": str(row.amount), "currency": row.currency, "occurred_on": row.occurred_on,
                "bill_payment_id": row.bill_payment_id, "subscription_payment_id": row.subscription_payment_id,
                "renewal_id": row.renewal_id, "archived": row.deleted_at is not None,
                "document": self.doc_view(db, details.get("document"))}

    def matches(self, data):
        self.refuse_payment_secrets(data)
        with self.db() as db:
            doc = self.doc(db, data.document)
            query = select(Expense).where(Expense.owner_id == self.owner,
                Expense.currency == data.currency, Expense.amount == data.amount, Expense.deleted_at.is_(None))
            rows = db.scalars(query.order_by(Expense.occurred_on.desc()).limit(101)).all()
            exact, possible = [], []
            for row in rows[:100]:
                details = self.open(row, "finance_expense", row.description_ciphertext, {})
                original = details.get("document") or {}
                same_document = doc and row.invoice_document_id == doc and (
                    not data.document.version_id or original.get("version_id") == str(data.document.version_id)
                )
                if same_document or (data.reference and self.identity_digest("finance_tx", data.reference)
                        == self.identity_digest("finance_tx", details.get("reference"))):
                    exact.append(row.id)
                elif row.occurred_on == data.occurred_on and (
                    not data.provider or data.provider.casefold() == details.get("provider", "").casefold()
                ):
                    possible.append(row.id)
            return {"exact": exact, "possible": possible, "truncated": len(rows) > 100}
