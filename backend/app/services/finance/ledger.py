"""Cash postings and reversals for owner-scoped obligations."""
from decimal import Decimal
from sqlalchemy import select

from app.models.assets import InsurancePolicy, InsuranceRenewal
from app.models.finance import Bill, BillPayment, Expense, Subscription, SubscriptionPayment
from app.services.auth.store import AuthError
from app.services.encryption.documents import utcnow
from .base import next_due
from .records import Records


class Ledger(Records):
    def payment_view(self, db, row):
        data = self.open(row, "finance_payment", row.details_ciphertext, {})
        return {**data, "id": row.id, "amount": str(row.amount), "currency": row.currency,
                "paid_on": self.timestamp_date(db, row.paid_at) if row.paid_at else None,
                "occurrence_on": getattr(row, "occurrence_on", None), "status": row.status,
                "document": self.doc_view(db, data.get("document"))}

    def payments(self, db, model, column, identifier):
        return [self.payment_view(db, row) for row in db.scalars(select(model).where(
            model.owner_id == self.owner, column == identifier
        ).order_by(model.created_at.desc()).limit(100))]

    def payment(self, kind, identifier, data):
        bill = kind == "bills"
        parent_model, model = (Bill, BillPayment) if bill else (Subscription, SubscriptionPayment)
        relation = "bill_id" if bill else "subscription_id"
        name = "receipt_document_id" if bill else "invoice_document_id"
        self.refuse_payment_secrets(data)
        payload = self.payload(data)
        with self.db.begin() as db:
            self.lock(db)
            parent = self.owned(db, parent_model, identifier, lock=True)
            row = db.scalar(select(model).where(model.owner_id == self.owner, model.idempotency_key == data.request_id))
            if row:
                if getattr(row, relation) != identifier or self.open(row, "finance_payment", row.details_ciphertext, {}) != payload:
                    raise AuthError(409, "finance_request_conflict")
                return self.payment_view(db, row)
            if parent.deleted_at or parent.status in {"cancelled", "expired"} or data.currency != parent.currency:
                raise AuthError(422, "finance_obligation_unavailable")
            if data.paid_on > self.today(db) or (bill and data.occurrence_on):
                raise AuthError(422, "finance_invalid_paid_date")
            self.reference(db, "expenses", data.category_id)
            doc = self.doc(db, data.document)
            event_id = self.uid(kind + "_payment", data.request_id)
            extra = {relation: identifier, name: doc}
            if not bill:
                occurrence = data.occurrence_on or parent.renewal_on
                if not occurrence:
                    raise AuthError(422, "finance_occurrence_required")
                completed = db.scalar(select(model.id).where(model.owner_id == self.owner,
                    model.subscription_id == identifier, model.occurrence_on == occurrence, model.status == "completed").limit(1))
                if completed:
                    raise AuthError(409, "finance_subscription_cycle_paid")
                extra["occurrence_on"] = occurrence
            row = model(id=event_id, owner_id=self.owner, amount=data.amount, currency=data.currency,
                        paid_at=self.at(db, data.paid_on), status="completed", idempotency_key=data.request_id,
                        details_ciphertext=self.seal(event_id, "finance_payment", payload), **extra)
            db.add(row)
            db.flush()
            posting_id = self.uid("payment_posting", row.id)
            self.posting(db, identifier=posting_id, category_id=data.category_id, amount=data.amount,
                         currency=data.currency, occurred_on=data.paid_on, detail=payload,
                         invoice_document=doc, asset_id=data.asset_id, service_id=data.service_id,
                         **{"bill_payment" if bill else "subscription_payment": row.id})
            if bill:
                paid = self.bill_paid(db, parent.id)
                parent.status = "paid" if paid >= parent.amount else "partial"
            elif parent.renewal_on == occurrence and parent.status == "active":
                detail = self.details(kind, parent)
                parent.renewal_on = next_due(occurrence, parent.recurrence_rule, detail.get("interval", 1),
                                             detail.get("anchor", occurrence.day))
            parent.revision += 1
            self.event(db, event_id, "finance_payment_recorded")
            return self.payment_view(db, row)

    def void_payment(self, kind, identifier, payment_id):
        bill = kind == "bills"
        with self.db.begin() as db:
            self.lock(db)
            parent = self.owned(db, Bill if bill else Subscription, identifier, lock=True)
            payment = self.owned(db, BillPayment if bill else SubscriptionPayment, payment_id, lock=True)
            if (payment.bill_id if bill else payment.subscription_id) != identifier:
                raise AuthError(404, "finance_record_not_found")
            if payment.status == "void":
                return self.payment_view(db, payment)
            source = "bill_payment_id" if bill else "subscription_payment_id"
            posting = db.scalar(select(Expense).where(Expense.owner_id == self.owner,
                                getattr(Expense, source) == payment_id).with_for_update())
            if posting:
                if db.scalar(select(Expense.id).where(Expense.owner_id == self.owner, Expense.parent_id == posting.id).limit(1)):
                    raise AuthError(409, "finance_expense_has_adjustments")
                if posting.id == self.uid("payment_posting", payment.id):
                    posting.deleted_at = utcnow()
                else:
                    setattr(posting, source, None)
                posting.revision += 1
            payment.status = "void"
            if bill and parent.status != "cancelled":
                paid = self.bill_paid(db, parent.id)
                parent.status = "paid" if paid >= parent.amount else ("partial" if paid else "pending")
            parent.revision += 1
            self.event(db, payment_id, "finance_payment_voided")
            return self.payment_view(db, payment)

    def adjustment(self, identifier, data):
        with self.db.begin() as db:
            self.lock(db)
            original = self.owned(db, Expense, identifier, lock=True)
            posting_id = self.uid("adjustment", data.request_id)
            existing = db.get(Expense, posting_id)
            payload = self.payload(data)
            if existing:
                if existing.parent_id != identifier or self.open(existing, "finance_expense", existing.description_ciphertext, {}) != payload:
                    raise AuthError(409, "finance_request_conflict")
                return self.expense_view(db, existing)
            if original.deleted_at or original.kind != "expense" or not original.occurred_on <= data.occurred_on <= self.today(db):
                raise AuthError(422, "finance_invalid_adjustment_date")
            taken = sum(db.scalars(select(Expense.amount).where(Expense.owner_id == self.owner,
                         Expense.parent_id == original.id, Expense.deleted_at.is_(None))), Decimal(0))
            if not 0 < data.amount <= original.amount - taken:
                raise AuthError(422, "finance_adjustment_exceeds_original")
            row = Expense(id=posting_id, owner_id=self.owner, category_id=original.category_id,
                          amount=data.amount, currency=original.currency, kind=data.kind, parent_id=original.id,
                          occurred_on=data.occurred_on, posting_key=posting_id, revision=1,
                          description_ciphertext=self.seal(posting_id, "finance_expense", payload))
            db.add(row)
            self.event(db, row.id, "finance_expense_adjusted")
            return self.expense_view(db, row)

    def renewal_view(self, db, row):
        payload = self.open(row, "finance_renewal", row.details_ciphertext, {})
        return {**payload, "id": row.id, "policy_id": row.policy_id, "premium": str(row.premium),
                "currency": row.currency, "starts_on": row.period_starts_on, "expires_on": row.period_ends_on,
                "status": row.status, "document": self.doc_view(db, payload.get("document"))}

    def renewal(self, identifier, data):
        self.refuse_payment_secrets(data)
        with self.db.begin() as db:
            self.lock(db)
            policy = self.owned(db, InsurancePolicy, identifier, lock=True)
            if policy.deleted_at or policy.status == "cancelled" or policy.currency != data.currency:
                raise AuthError(422, "finance_policy_unavailable")
            payload = self.payload(data)
            row = db.scalar(select(InsuranceRenewal).where(InsuranceRenewal.owner_id == self.owner,
                InsuranceRenewal.policy_id == identifier, InsuranceRenewal.period_starts_on == data.starts_on))
            if row and self.open(row, "finance_renewal", row.details_ciphertext, {}) == payload:
                return self.renewal_view(db, row)
            if row and db.scalar(select(Expense.id).where(Expense.owner_id == self.owner, Expense.renewal_id == row.id)):
                raise AuthError(409, "finance_renewal_already_posted")
            self.doc(db, data.document)
            if row is None:
                row = InsuranceRenewal(id=self.uid("renewal", data.request_id), owner_id=self.owner, policy_id=identifier)
                if db.get(InsuranceRenewal, row.id):
                    raise AuthError(409, "finance_request_conflict")
                db.add(row)
            row.period_starts_on, row.period_ends_on = data.starts_on, data.expires_on
            row.premium, row.currency, row.status = data.premium, data.currency, data.status
            row.renewed_at = utcnow() if row.status == "renewed" else None
            row.details_ciphertext = self.seal(row.id, "finance_renewal", payload)
            self.event(db, row.id, "finance_renewal_recorded")
            return self.renewal_view(db, row)

    def renewal_payment(self, identifier, renewal_id, data):
        self.refuse_payment_secrets(data)
        with self.db.begin() as db:
            self.lock(db)
            policy = self.owned(db, InsurancePolicy, identifier, lock=True)
            renewal = self.owned(db, InsuranceRenewal, renewal_id, lock=True)
            if renewal.policy_id != identifier:
                raise AuthError(404, "finance_record_not_found")
            payload = self.payload(data)
            posting_id = self.uid("renewal_payment", data.request_id)
            existing = db.scalar(select(Expense).where(Expense.owner_id == self.owner, Expense.renewal_id == renewal.id))
            if existing:
                if existing.id != posting_id or self.open(existing, "finance_expense", existing.description_ciphertext, {}) != payload:
                    raise AuthError(409, "finance_renewal_already_posted")
                return self.expense_view(db, existing)
            if (policy.deleted_at or renewal.status != "renewed" or data.paid_on > self.today(db)
                    or data.amount != renewal.premium or data.currency != renewal.currency
                    or any((data.asset_id, data.service_id, data.occurrence_on))):
                raise AuthError(422, "finance_invalid_renewal_payment")
            if db.get(Expense, posting_id):
                raise AuthError(409, "finance_request_conflict")
            self.reference(db, "expenses", data.category_id)
            document = self.doc(db, data.document)
            posting = self.posting(db, identifier=posting_id, category_id=data.category_id, amount=data.amount,
                currency=data.currency, occurred_on=data.paid_on, detail=payload, invoice_document=document, renewal=renewal.id)
            self.event(db, posting.id, "finance_renewal_payment_recorded")
            return self.expense_view(db, posting)
