"""CRUD, reviewable OCR drafts and date-derived obligation state."""
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select

from app.models.assets import Asset, InsuranceDocument, InsurancePolicy, InsuranceRenewal
from app.models.finance import Bill, BillPayment, Budget, Expense, InsuranceClaim, Subscription, SubscriptionPayment
from app.services.auth.store import AuthError
from app.services.encryption.documents import utcnow
from app.services.ocr.contracts import VerifiedHandoff
from app.services.ocr.jobs import Jobs

from .base import FinanceBase, LIMIT, MODELS, next_due


class Records(FinanceBase):
    def payload(self, data, excluded=()):
        return data.model_dump(mode="json", exclude={"request_id", "revision", *excluded})

    def details(self, kind, row):
        return self.open(row, "finance_" + kind, row.details_ciphertext, {})

    def bill_paid(self, db, bill_id):
        return db.scalar(select(func.coalesce(func.sum(BillPayment.amount), 0)).where(
            BillPayment.owner_id == self.owner, BillPayment.bill_id == bill_id, BillPayment.status == "completed"))

    def view(self, db, kind, row):
        if kind == "expenses":
            return self.expense_view(db, row)
        today = self.today(db)
        if kind == "budgets":
            label = self.open(row, "finance_budget", row.label_ciphertext, "")
            settings = label if isinstance(label, dict) else {"title":label, "thresholds":[50,80,90,100]}
            return {"id": row.id, "revision": row.revision, **settings,
                    "currency": row.currency, "amount": str(row.amount), "starts_on": row.starts_on, "ends_on": row.ends_on,
                    "category_id": row.category_id, "archived": row.deleted_at is not None}
        data = self.details(kind, row)
        status = row.status
        result = {**data, "id": row.id, "revision": row.revision,
                  "archived": bool(getattr(row, "deleted_at", None)),
                  "document": self.doc_view(db, data.get("document"))}
        if kind == "bills":
            paid = self.bill_paid(db, row.id)
            status = self.due_status(row, today, paid, data)
            result.update(title=self.open(row, "finance_bill_title", row.title_ciphertext, ""),
                provider=self.open(row, "finance_bill_provider", row.vendor_ciphertext, ""),
                amount=str(row.amount), currency=row.currency, category_id=row.category_id, due_on=row.due_on,
                paid=str(paid), outstanding=str(max(Decimal(0), row.amount-paid)),
                overpayment=str(max(Decimal(0), paid-row.amount)))
        elif kind == "subscriptions":
            trial = data.get("trial_end")
            if status == "active" and trial and today.isoformat() <= trial:
                status = "trial"
            elif status == "active" and row.renewal_on and row.renewal_on <= today:
                status = "renewal_pending"
            result.update(title=self.open(row, "finance_subscription_title", row.name_ciphertext, ""),
                provider=self.open(row, "finance_subscription_provider", row.vendor_ciphertext, ""),
                amount=str(row.amount), currency=row.currency, next_on=row.renewal_on, stored_status=row.status)
        elif kind == "insurance":
            if status not in {"cancelled","draft"}:
                if row.starts_on > today:
                    status = "upcoming"
                elif row.expires_on and row.expires_on < today:
                    status = "expired"
                elif row.renewal_on and row.renewal_on <= today:
                    status = "renewal_pending"
                elif not row.expires_on:
                    status = "unknown_expiry"
                elif (row.expires_on - today).days <= data.get("warning_days",30):
                    status = "expiring_soon"
            result.update(provider=self.open(row, "finance_insurer", row.provider_ciphertext, ""),
                reference=self.open(row, "finance_policy_ref", row.policy_number_ciphertext, ""),
                policyholder=self.open(row, "finance_policy_holder", row.holder_ciphertext, ""),
                premium=str(row.premium), currency=row.currency, type_id=row.type_id, starts_on=row.starts_on,
                expires_on=row.expires_on, renewal_on=row.renewal_on, stored_status=row.status)
        elif kind == "claims":
            result.update(policy_id=row.policy_id, status_source="user", checklist=[
                {"item":"Incident date recorded","ready":bool(data.get("incident_on"))},
                {"item":"Supporting document linked","ready":bool(result["document"] and result["document"]["available"])},
                {"item":"Provider response recorded","ready":bool(data.get("response"))},
            ])
        result["status"] = status
        return result

    def get(self, kind, identifier):
        with self.db() as db:
            row = self.owned(db, MODELS[kind], identifier)
            view = self.view(db, kind, row)
            if kind in {"bills","subscriptions"}:
                model = BillPayment if kind == "bills" else SubscriptionPayment
                column = model.bill_id if kind == "bills" else model.subscription_id
                view["payments"] = self.payments(db, model, column, identifier)
            if kind == "insurance":
                view["renewals"] = [self.renewal_view(db, renewal) for renewal in db.scalars(select(InsuranceRenewal).where(
                    InsuranceRenewal.owner_id == self.owner, InsuranceRenewal.policy_id == row.id,
                ).order_by(InsuranceRenewal.period_starts_on.desc()).limit(100))]
            return view

    def listing(self, kind, search, currency, status, archived, offset, sort):
        with self.db() as db:
            model = MODELS[kind]
            query = select(model).where(model.owner_id == self.owner)
            if not archived and hasattr(model, "deleted_at"):
                query = query.where(model.deleted_at.is_(None))
            if currency and hasattr(model, "currency"):
                query = query.where(model.currency == currency)
            ordering = model.created_at.asc() if sort == "oldest" else model.created_at.desc()
            found = db.scalars(query.order_by(ordering, model.id).limit(LIMIT + 1)).all()
            output = []
            needle = search.casefold()
            for row in found[:LIMIT]:
                data = self.view(db, kind, row)
                if status and status != data.get("status"):
                    continue
                if needle and needle not in " ".join(str(data.get(key,"")) for key in ("title","provider")).casefold():
                    continue
                output.append(data)
            if sort == "title":
                output.sort(key=lambda item: str(item.get("title") or item.get("provider") or "").casefold())
            return {"items": output[offset:offset+24], "total": len(output), "truncated": len(found)>LIMIT,
                    "limit":LIMIT, "page_size":24}

    def draft(self, job_id, kind):
        job = Jobs(self.vault).get(self.actor, job_id)
        data = (job.get("review") or {}).get("handoff")
        if job.get("review_status") != "verified" or not data:
            raise AuthError(409, "finance_confirmed_ocr_required")
        handoff = VerifiedHandoff.model_validate(data)
        if handoff.job_id != job_id or handoff.document_id != job["document_id"] or handoff.version_id != job["version_id"]:
            raise AuthError(409, "finance_confirmed_ocr_required")
        allowed = {"insurance": {"insurance"}, "renewal": {"insurance"},
            "bill": {"purchase_invoice","tax_invoice","shopping_bill","electricity","water","internet","mobile","service_invoice","medical"},
            "expense": {"purchase_invoice","tax_invoice","shopping_bill","service_invoice","medical","subscription"},
            "subscription": {"subscription"}, "payment": {"shopping_bill","subscription","purchase_invoice","tax_invoice"}}
        if handoff.classification not in allowed[kind]:
            raise AuthError(422, "finance_ocr_classification_unsupported")
        fields = {field.name:field.value for field in handoff.fields}
        values = {}
        mapping = {"provider":"provider","currency":"currency","due_on":"due_date","reference":"invoice_number",
                   "account_label":"consumer_number","occurred_on":"purchase_date","amount":"total"}
        if kind in {"insurance","renewal"}:
            mapping = {"provider":"provider","currency":"currency","reference":"policy_number",
                       "starts_on":"start_date","expires_on":"expiry_date","renewal_on":"renewal_date","premium":"premium"}
        for key, name in mapping.items():
            if name in fields:
                values[key] = fields[name]
        if kind == "bill" and "amount" not in values and "bill_amount" in fields:
            values["amount"] = fields["bill_amount"]
        document = {"document_id": handoff.document_id, "version_id": handoff.version_id, "kind": "invoice"}
        return {"fields":values, "document":document, "handoff":handoff.model_dump(mode="json"),
                "confirmed_items": (job.get("review") or {}).get("line_items") or {}}

    def save_record(self, kind, data, identifier=None, *, job_id=None):
        self.refuse_payment_secrets(data)
        if kind == "expenses":
            job_id = data.ocr_job_id or job_id
        kinds = {"bills":"bill","expenses":"expense","insurance":"insurance","subscriptions":"subscription"}
        if job_id and kind not in kinds:
            raise AuthError(422, "finance_ocr_classification_unsupported")
        draft = self.draft(job_id, kinds[kind]) if job_id else None
        with self.db.begin() as db:
            self.lock(db)
            model = MODELS[kind]
            creating = identifier is None
            if creating:
                identifier = self.uid(kind, draft["handoff"]["version_id"] if draft else data.request_id)
                row = db.scalar(select(model).where(model.owner_id == self.owner, model.id == identifier))
                if row:
                    return self.view(db, kind, row)
                row = model(id=identifier, owner_id=self.owner, revision=1)
            else:
                row = self.owned(db, model, identifier, lock=True)
                self.revision(row, data.revision)
                if getattr(row, "deleted_at", None):
                    raise AuthError(409, "finance_record_archived")
            if kind == "budgets":
                if data.category_id:
                    self.reference(db, "expenses", data.category_id)
                row.label_ciphertext = self.seal(row.id, "finance_budget", {"title":data.title,"thresholds":data.thresholds})
                row.amount, row.currency = data.amount, data.currency
                row.category_id, row.starts_on, row.ends_on = data.category_id, data.starts_on, data.ends_on
            else:
                content = self.payload(data)
                original = (self.open(row,"finance_expense",row.description_ciphertext,{}) if kind=="expenses" else self.details(kind,row)) if not creating else {}
                if original.get("source"):
                    content["source"] = original["source"]
                document = self.doc(db, data.document)
                if draft:
                    if not creating:
                        raise AuthError(422, "finance_ocr_create_only")
                    from app.schemas.assets import LinkInput
                    safe = LinkInput.model_validate(draft["document"])
                    if data.document and (data.document.document_id != safe.document_id or
                                          data.document.version_id not in (None, safe.version_id)):
                        raise AuthError(422, "finance_ocr_document_mismatch")
                    document = self.doc(db, safe)
                    content["source"], content["document"] = draft["handoff"], safe.model_dump(mode="json")
                if kind == "bills":
                    self.reference(db, kind, data.category_id)
                    if data.asset_id:
                        self.owned(db, Asset, data.asset_id)
                    if not creating:
                        self.lock_currency(db, BillPayment, BillPayment.bill_id, row, data.currency)
                    row.category_id, row.amount, row.currency, row.due_on = data.category_id,data.amount,data.currency,data.due_on
                    row.invoice_document_id = document
                    row.title_ciphertext = self.seal(row.id,"finance_bill_title",data.title)
                    row.vendor_ciphertext = self.seal(row.id,"finance_bill_provider",data.provider)
                    row.recurrence_rule = data.cadence
                    row.recurrence_timezone = self.zone(db).key if data.cadence else None
                    row.status = (row.status or "pending")
                    if data.cadence:
                        content["next_occurrence"] = original.get("next_occurrence") or next_due(data.due_on, data.cadence, data.interval, data.due_on.day).isoformat()
                        content["anchor"] = original.get("anchor") or data.due_on.day
                        content["paused"] = original.get("paused", False)
                elif kind == "subscriptions":
                    content["anchor"] = (original.get("anchor", data.next_on.day)
                                         if data.next_on and row.renewal_on == data.next_on else
                                         data.next_on.day if data.next_on else None)
                    if not creating:
                        self.lock_currency(db, SubscriptionPayment, SubscriptionPayment.subscription_id, row, data.currency)
                        history = original.get("history", [])
                        if (row.amount,original.get("plan"),row.status)!=(data.amount,data.plan,data.status):
                            if len(history)>=120:
                                raise AuthError(409,"finance_subscription_history_limit")
                            history.append({"at":utcnow().isoformat(),"amount":str(row.amount),"plan":original.get("plan",""),"status":row.status})
                        content["history"] = history
                    row.name_ciphertext = self.seal(row.id,"finance_subscription_title",data.title)
                    row.vendor_ciphertext = self.seal(row.id,"finance_subscription_provider",data.provider)
                    row.amount,row.currency,row.renewal_on = data.amount,data.currency,data.next_on
                    row.timezone,row.recurrence_rule,row.status = self.zone(db).key,data.cadence,data.status
                    row.cancelled_at = (row.cancelled_at or utcnow()) if row.status=="cancelled" else None
                elif kind == "insurance":
                    self.reference(db, kind, data.type_id)
                    if data.asset_id:
                        self.owned(db, Asset, data.asset_id)
                    row.type_id,row.premium,row.currency = data.type_id,data.premium,data.currency
                    row.starts_on,row.expires_on,row.renewal_on,row.status = data.starts_on,data.expires_on,data.renewal_on,data.status
                    for purpose, field, value in (("finance_insurer","provider_ciphertext",data.provider),
                            ("finance_policy_ref","policy_number_ciphertext",data.reference),
                            ("finance_policy_holder","holder_ciphertext",data.policyholder)):
                        setattr(row,field,self.seal(row.id,purpose,value))
                elif kind == "expenses":
                    self.reference(db, "expenses", data.category_id)
                    if data.occurred_on > self.today(db):
                        raise AuthError(422, "finance_actual_date_in_future")
                    if creating:
                        if document and db.scalar(select(Expense.id).where(Expense.owner_id == self.owner,
                                Expense.invoice_document_id == document)):
                            raise AuthError(409, "finance_document_already_posted")
                        row = self.posting(db, identifier=identifier, category_id=data.category_id,
                            amount=data.amount,currency=data.currency,occurred_on=data.occurred_on,detail=content,
                            invoice_document=document,asset_id=data.asset_id,service_id=data.service_id)
                    else:
                        if row.kind!="expense" or any((row.bill_payment_id,row.subscription_payment_id,row.renewal_id,row.asset_id,row.service_id)):
                            raise AuthError(409,"finance_posting_is_linked")
                        child = db.scalar(select(Expense.id).where(Expense.owner_id==self.owner,Expense.parent_id==row.id).limit(1))
                        if child and (row.amount,row.currency,row.occurred_on,row.category_id)!=(data.amount,data.currency,data.occurred_on,data.category_id):
                            raise AuthError(409,"finance_expense_has_adjustments")
                        if data.asset_id or data.service_id:
                            raise AuthError(422,"finance_source_create_only")
                        if document and db.scalar(select(Expense.id).where(Expense.owner_id==self.owner,
                                Expense.invoice_document_id==document,Expense.id!=row.id)):
                            raise AuthError(409, "finance_document_already_posted")
                        row.amount,row.currency,row.category_id,row.occurred_on = data.amount,data.currency,data.category_id,data.occurred_on
                        row.invoice_document_id = document
                        row.description_ciphertext = self.seal(row.id,"finance_expense",content)
                elif kind == "claims":
                    policy = self.owned(db, InsurancePolicy, data.policy_id)
                    if not creating and row.policy_id!=data.policy_id:
                        raise AuthError(422,"finance_claim_policy_immutable")
                    row.policy_id,row.status = policy.id,data.status
                if kind != "expenses":
                    row.details_ciphertext = self.seal(row.id,"finance_" + kind,content)
            if not creating:
                row.revision += 1
            db.add(row)
            db.flush()
            if kind == "insurance" and document and not db.scalar(select(InsuranceDocument.id).where(
                    InsuranceDocument.owner_id==self.owner,InsuranceDocument.policy_id==row.id,
                    InsuranceDocument.document_id==document,InsuranceDocument.kind=="policy")):
                db.add(InsuranceDocument(owner_id=self.owner,policy_id=row.id,document_id=document,kind="policy"))
            self.event(db,row.id,"finance_record_created" if creating else "finance_record_updated")
            return self.view(db,kind,row)

    def lock_currency(self, db, model, relation, row, currency):
        if row.currency!=currency and db.scalar(select(model.id).where(model.owner_id==self.owner,relation==row.id).limit(1)):
            raise AuthError(409,"finance_linked_currency_immutable")

    def archive(self, kind, identifier, revision):
        with self.db.begin() as db:
            self.lock(db)
            row=self.owned(db, MODELS[kind], identifier, lock=True)
            self.revision(row,revision)
            if kind=="claims":
                row.status="cancelled"
            elif kind=="expenses":
                if row.kind!="expense" or any((row.bill_payment_id,row.subscription_payment_id,row.renewal_id,row.asset_id,row.service_id)):
                    raise AuthError(409,"finance_posting_is_linked")
                if db.scalar(select(Expense.id).where(Expense.owner_id==self.owner,Expense.parent_id==row.id).limit(1)):
                    raise AuthError(409,"finance_expense_has_adjustments")
                row.deleted_at=utcnow()
            else:
                row.deleted_at=utcnow()
            row.revision+=1
            self.event(db,row.id,"finance_record_archived")
            return self.view(db,kind,row)
