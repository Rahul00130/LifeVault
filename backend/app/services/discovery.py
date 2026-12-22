"""Bounded owner-scoped search over authorized domain metadata."""
from datetime import date, timedelta
from decimal import Decimal
from difflib import SequenceMatcher
import json
import re
from time import monotonic
import unicodedata
from typing import Literal

from pydantic import Field, model_validator
from sqlalchemy import and_, or_, select

from app.models.assets import (
    Asset, AssetCategory, CustomAssetCategory, InsurancePolicy, InsuranceType,
    MaintenanceSchedule, ServiceRecord, Warranty, WarrantyClaim,
)
from app.models.documents import Category, Document, DocumentFavorite, DocumentTag, DocumentVersion, OCRCorrection, OCRJob, OCRResult, Tag
from app.models.finance import BillCategory, Expense, ExpenseCategory, Subscription
from app.models.reminders import Notification, Reminder, ReminderRule
from app.schemas.assets import Input
from app.services.assets import Assets
from app.services.auth.store import AuthError
from app.services.finance.base import MODELS
from app.services.finance.deadlines import FinanceWorkspace
from app.services.reminders.store import PERSONAL, ReminderStore
from app.services.reminders.inbox import Inbox

Source = Literal[
    "documents", "assets", "warranties", "warranty-claims", "services",
    "maintenance", "bills", "subscriptions", "insurance", "expenses", "budgets", "claims", "reminders", "deadlines", "notifications",
]
MODELS_BY_SOURCE = {
    **MODELS,
    "assets": Asset,
    "documents": Document,
    "warranties": Warranty,
    "warranty-claims": WarrantyClaim,
    "services": ServiceRecord,
    "maintenance": MaintenanceSchedule,
    "reminders": Reminder,
    "deadlines": Reminder,
    "notifications": Notification,
}
SINGLE_SOURCE_LIMIT = 120
ALL_SOURCES_LIMIT = 60
PAGE_SIZE = 20


class SearchRequest(Input):
    query: str = Field("", max_length=160)
    source: Source | None = None
    currency: str | None = Field(None, pattern=r"^[A-Z]{3}$")
    category: str | None = Field(None, max_length=80)
    status: str | None = Field(None, max_length=32, pattern=r"^[a-z_]+$")
    start: date | None = None
    end: date | None = None
    minimum: Decimal | None = Field(None, ge=0, max_digits=19, decimal_places=4)
    maximum: Decimal | None = Field(None, ge=0, max_digits=19, decimal_places=4)
    archived: bool = False
    tag: str | None = Field(None, max_length=80)
    favorite_only: bool = False
    date_type: Literal["default", "created", "updated", "document", "expiry"] = "default"
    priority: Literal["low", "normal", "high", "urgent"] | None = None
    sort: Literal["relevance", "newest", "oldest", "title"] = "relevance"
    page: int = Field(1, ge=1, le=25)

    @model_validator(mode="before")
    @classmethod
    def legacy_priority(cls, value):
        if isinstance(value, dict) and value.get("priority") == "medium":
            value = {**value, "priority": "normal"}
        return value

    @model_validator(mode="after")
    def ranges(self):
        if self.start and self.end and self.start > self.end:
            raise ValueError("Invalid date range")
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("Invalid amount range")
        return self


def normalize(text):
    return unicodedata.normalize("NFKC", text).casefold().strip()


def interpret(data, today):
    query = normalize(data.query)
    interpreted = {}
    if '"' not in query:
        for pattern, source in (
            (r"(?:\bdocuments?\b|(?<!\S)दस्तावेज़(?!\S))", "documents"),
            (r"(?:\bassets?\b|(?<!\S)संपत्ति(?!\S))", "assets"),
            (r"(?:\breminders?\b|(?<!\S)याद(?!\S))", "reminders"),
            (r"\bnotifications?\b", "notifications"),
            (r"\b(?:custom )?deadlines?\b", "deadlines"),
            (r"\bwarranty[- ]claims?\b", "warranty-claims"),
            (r"\bbills?\b", "bills"),
            (r"\bwarrant(?:y|ies)\b", "warranties"),
            (r"\bexpenses?\b", "expenses"),
            (r"\bsubscriptions?\b", "subscriptions"),
            (r"\binsurance(?: policies)?\b", "insurance"),
            (r"\bmaintenance(?: schedules?)?\b", "maintenance"),
            (r"\bservice(?: records?| history)?\b", "services"),
            (r"\bbudgets?\b", "budgets"),
            (r"\bclaims?\b", "claims"),
        ):
            if re.search(pattern, query) and (not data.source or data.source == source):
                if not data.source:
                    interpreted["source"] = source
                query = re.sub(pattern, "", query)
                break
        active_source = data.source or interpreted.get("source")
        if active_source == "notifications":
            state = re.search(r"\b(unread|read|archived|snoozed)\b", query)
            if state:
                if not data.status:
                    interpreted["status"] = state[1]
                query = query.replace(state[0], "", 1)
        if re.search(r"\b(?:unpaid|bakaya|bina paid)\b", query) and active_source == "bills":
            if not data.status:
                interpreted["status"] = "unpaid"
            query = re.sub(r"\b(?:unpaid|bakaya|bina paid)\b", "", query)
        if re.search(r"\b(?:last month|pichle mahine)\b", query) and data.start is None and data.end is None:
            last = today.replace(day=1) - timedelta(days=1)
            interpreted.update(start=last.replace(day=1), end=last)
            query = re.sub(r"\b(?:last month|pichle mahine)\b", "", query)
        if data.start is None and data.end is None and not interpreted.get("start"):
            phrase = next((phrase for phrase in (
                "next month", "agle mahine", "agla mahina", "this month", "is mahine",
                "this week", "is hafte", "within thirty days", "within 30 days",
            ) if phrase in query), None)
            if phrase:
                if phrase in {"next month", "agle mahine", "agla mahina", "this month", "is mahine"}:
                    first = today.replace(day=1)
                    if phrase not in {"this month", "is mahine"}:
                        first = (first + timedelta(days=32)).replace(day=1)
                    last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
                elif phrase in {"this week", "is hafte"}:
                    first = today - timedelta(days=today.weekday())
                    last = first + timedelta(days=6)
                else:
                    first, last = today, today + timedelta(days=30)
                interpreted.update(start=first, end=last)
                query = query.replace(phrase, "")
                query = re.sub(r"\b(?:expiring|expire hone wali|renewing|added)\b", "", query)
        if re.search(r"\boverdue\b", query) and active_source in {"maintenance", "bills"}:
            if not data.status:
                interpreted["status"] = "overdue"
            query = re.sub(r"\boverdue\b", "", query)
        if re.search(r"\b(?:expired|khatam)\b", query) and active_source in {"warranties", "insurance"}:
            if not data.status:
                interpreted["status"] = "expired"
            query = re.sub(r"\b(?:expired|khatam)\b", "", query)
        above = re.search(r"\babove ([0-9]{1,12}) (?:rupees|rs|inr)\b", query)
        if above and data.minimum is None and data.currency is None:
            interpreted.update(minimum=Decimal(above[1]) + Decimal("0.0001"), currency="INR")
            query = query.replace(above[0], "")
        below = re.search(r"\b(?:below|under) ([0-9]{1,12}) (?:rupees|rs|inr)\b", query)
        if below and data.maximum is None and data.currency is None:
            interpreted.update(maximum=Decimal(below[1]), currency="INR")
            query = query.replace(below[0], "")
        query = re.sub(r"\b(?:find|show|dikhao|ke|ki|ka|mein|se)\b", "", query)
    if query.count('"') % 2:
        raise AuthError(422, "search_unclosed_phrase")
    tokens = re.findall(r'"([^"]+)"|([^\s"]+)', query)
    if len(tokens) > 8:
        raise AuthError(422, "search_too_many_terms")
    return [phrase or word for phrase, word in tokens], interpreted


def _document_enrichment(db, actor, vault, doc_ids):
    if not doc_ids:
        return {}, {}
    tag_rows = db.execute(
        select(DocumentTag.document_id, Tag).join(
            Tag, and_(Tag.id == DocumentTag.tag_id, Tag.owner_id == DocumentTag.owner_id),
        ).where(DocumentTag.owner_id == actor.user_id, DocumentTag.document_id.in_(doc_ids))
    ).all()
    tags_by_doc = {}
    decoded_tags = {}
    for doc_id, tag in tag_rows:
        if tag.id not in decoded_tags:
            decoded_tags[tag.id] = vault.decode(actor, tag.id, "tag_name", tag.name_ciphertext)
        tags_by_doc.setdefault(doc_id, []).append(decoded_tags[tag.id])

    ocr_rows = db.execute(
        select(DocumentVersion.document_id, OCRResult)
        .join(OCRJob, and_(OCRJob.version_id == DocumentVersion.id, OCRJob.owner_id == DocumentVersion.owner_id))
        .join(OCRResult, and_(OCRResult.job_id == OCRJob.id, OCRResult.owner_id == OCRJob.owner_id))
        .where(
            DocumentVersion.owner_id == actor.user_id,
            DocumentVersion.document_id.in_(doc_ids),
            OCRResult.review_status == "verified",
        )
        .order_by(OCRResult.verified_at.desc().nulls_last(), OCRResult.created_at.desc())
    ).all()
    ocr_by_doc = {}
    for doc_id, result in ocr_rows:
        if doc_id in ocr_by_doc:
            continue
        correction = db.scalar(
            select(OCRCorrection).where(
                OCRCorrection.owner_id == actor.user_id,
                OCRCorrection.result_id == result.id,
            ).order_by(OCRCorrection.created_at.desc(), OCRCorrection.id.desc()).limit(1)
        )
        if not correction:
            continue
        payload = json.loads(vault.keys.metadata(actor.user_id, correction.id, "ocr_correction", correction.revised_data_ciphertext, decrypt=True))
        handoff = payload.get("handoff") or {}
        if handoff.get("fields"):
            parts = [handoff.get("classification") or ""]
            for field in handoff["fields"]:
                parts.append(str(field.get("name") or ""))
                parts.append(str(field.get("value") or ""))
            ocr_by_doc[doc_id] = " ".join(part for part in parts if part)
    return tags_by_doc, ocr_by_doc


def _load_categories(db, owner):
    maps = {
        "documents": {r.id: (r.label, r.code) for r in db.scalars(select(Category))},
        "bills": {r.id: (r.label, r.code) for r in db.scalars(select(BillCategory))},
        "expenses": {r.id: (r.label, r.code) for r in db.scalars(select(ExpenseCategory))},
        "insurance": {r.id: (r.label, r.code) for r in db.scalars(select(InsuranceType))},
        "assets": {r.id: (r.label, r.code) for r in db.scalars(select(AssetCategory))},
        "custom_assets": {r.id: (r.label, "") for r in db.scalars(select(CustomAssetCategory).where(CustomAssetCategory.owner_id == owner))},
    }
    return maps


def search(context, data):
    actor, vault = context
    service = FinanceWorkspace(actor, vault)
    assets = Assets(actor, vault)
    reminders = ReminderStore(actor, vault)
    inbox = Inbox(actor, vault)
    results = []
    truncated = False
    scanned_count = 0
    stop_at = monotonic() + 3.0
    with service.db() as db:
        today = service.today(db)
        terms, interpreted = interpret(data, today)
        filters = data.model_copy(update=interpreted)
        candidate_limit = SINGLE_SOURCE_LIMIT if filters.source else ALL_SOURCES_LIMIT
        sources = [filters.source] if filters.source else list(MODELS_BY_SOURCE)
        categories = _load_categories(db, service.owner)
        category_filter = normalize(filters.category) if filters.category else None

        for source in sources:
            if (filters.tag or filters.favorite_only) and source != "documents":
                continue
            if filters.priority and source not in {"reminders", "deadlines", "notifications"}:
                continue
            if monotonic() >= stop_at:
                truncated = True
                break
            if source == "notifications":
                if filters.date_type not in {"default", "created"}:
                    continue
                if filters.currency or filters.minimum is not None or filters.maximum is not None or category_filter:
                    continue

                clauses = list(inbox.inbox_query(db))
                archived = filters.archived or filters.status == "archived"

                clauses.append(
                    Notification.archived_at.is_not(None)
                    if archived else Notification.archived_at.is_(None)
                )

                clauses.append(
                    ~inbox.visible()
                    if filters.status == "snoozed" else inbox.visible()
                )

                if filters.status == "read":
                    clauses.append(Notification.read_at.is_not(None))
                elif filters.status == "unread":
                    clauses.append(Notification.read_at.is_(None))
                elif filters.status not in {None, "archived", "snoozed"}:
                    continue

                if filters.start:
                    clauses.append(Notification.created_at >= service.at(db, filters.start))
                if filters.end and filters.end < date.max:
                    clauses.append(Notification.created_at < service.at(db, filters.end + timedelta(days=1)))

                rows = db.scalars(
                    select(Notification).where(*clauses)
                    .order_by(Notification.created_at.desc(), Notification.id)
                    .limit(candidate_limit + 1)
                ).all()

                truncated |= len(rows) > candidate_limit
                zone = service.zone(db)

                for row in rows[:candidate_limit]:
                    if monotonic() >= stop_at:
                        truncated = True
                        break

                    scanned_count += 1

                    payload = inbox.unseal(
                        row, "reminder_notification", row.payload_ciphertext
                    )

                    if filters.priority and payload.get("priority") != filters.priority:
                        continue

                    title = str(payload.get("title") or "Notification")
                    primary = normalize(title)
                    metadata = normalize(json.dumps(payload, ensure_ascii=False, default=str))
                    haystack = f"{primary} {metadata} {row.id}"

                    if any(term not in haystack for term in terms):
                        continue

                    status = (
                        "archived" if row.archived_at is not None else
                        "snoozed" if filters.status == "snoozed" else
                        "read" if row.read_at is not None else "unread"
                    )

                    score = sum(
                        4 if primary == term else
                        3 if primary.startswith(term) else
                        2 if term in primary else 1
                        for term in terms
                    )

                    results.append({
                        "id": row.id,
                        "source": source,
                        "title": title,
                        "status": status,
                        "link": "/app/notifications",
                        "date": row.created_at.astimezone(zone).date(),
                        "amount": None,
                        "currency": None,
                        "category": None,
                        "match": "Title match" if terms and all(t in primary for t in terms)
                                 else "Notification content match" if terms else "Filter match",
                        "_score": score,
                    })
                continue

            if source in {"reminders", "deadlines"}:
                if filters.date_type not in {"default", "created"}:
                    continue
                query = (
                    select(Reminder, ReminderRule)
                    .join(ReminderRule, ReminderRule.reminder_id == Reminder.id)
                    .where(
                        Reminder.owner_id == service.owner,
                        ReminderRule.owner_id == service.owner,
                        ReminderRule.recurrence_rule.like(
                            "finance:%" if source == "deadlines" else f"{PERSONAL}%"
                        ),
                    )
                )
                if filters.archived:
                    query = query.where(Reminder.status == "cancelled")
                else:
                    query = query.where(Reminder.status != "cancelled")
                reminder_date = Reminder.created_at if filters.date_type == "created" else ReminderRule.anchor_at
                if filters.start:
                    query = query.where(reminder_date >= service.at(db, filters.start))
                if filters.end and filters.end < date.max:
                    query = query.where(reminder_date < service.at(db, filters.end + timedelta(days=1)))
                pairs = db.execute(query.order_by(Reminder.created_at.desc(), Reminder.id).limit(candidate_limit * 2 + 1)).all()
                seen_reminders = set()
                deduped = []
                for reminder, rule in pairs:
                    if reminder.id in seen_reminders:
                        continue
                    seen_reminders.add(reminder.id)
                    deduped.append((reminder, rule))
                    if len(deduped) > candidate_limit:
                        break
                truncated |= len(deduped) > candidate_limit
                zone = service.zone(db)
                for reminder, rule in deduped[:candidate_limit]:
                    if monotonic() >= stop_at:
                        truncated = True
                        break
                    scanned_count += 1
                    is_finance = (rule.recurrence_rule or "").startswith("finance:")
                    if is_finance:
                        view = service.deadline_view(db, reminder, rule)
                        if view.get("deleted"):
                            continue
                        link = "/app/deadlines"
                        on = view.get("due_on")
                    else:
                        payload = reminders.unseal(reminder, "manual_reminder", reminder.label_ciphertext)
                        view = {**payload, "id": reminder.id, "status": reminder.status}
                        link = f"/app/reminders/{reminder.id}"
                        on = rule.anchor_at.astimezone(zone).date()
                        if "day" in view:
                            try:
                                on = date.fromisoformat(str(view["day"]))
                            except ValueError:
                                pass
                    if filters.date_type == "created":
                        on = reminder.created_at.astimezone(zone).date()
                    if filters.currency and view.get("currency") != filters.currency:
                        continue
                    if filters.priority and view.get("priority") != filters.priority:
                        continue
                    status = view.get("status")
                    if filters.status and filters.status != status:
                        continue
                    amount = view.get("amount")
                    if filters.minimum is not None and (amount is None or Decimal(amount) < filters.minimum):
                        continue
                    if filters.maximum is not None and (amount is None or Decimal(amount) > filters.maximum):
                        continue
                    cat_label = str(view.get("category") or "")
                    if category_filter and category_filter not in normalize(cat_label):
                        continue
                    title = str(view.get("title") or "Reminder")
                    primary = normalize(title)
                    metadata = normalize(" ".join(str(x or "") for x in (view.get("notes"), cat_label, view.get("priority"), "deadline" if is_finance else "reminder")))
                    haystack = f"{primary} {metadata} {reminder.id}"
                    unmatched = [term for term in terms if term not in haystack]
                    if unmatched and not (len(unmatched) == 1 and 5 <= len(unmatched[0]) <= 24 and
                        any(SequenceMatcher(None, unmatched[0], word).ratio() >= 0.82
                            for word in primary.split()[:12] if abs(len(word) - len(unmatched[0])) <= 2)):
                        continue
                    score = sum(4 if primary == term else 3 if primary.startswith(term) else 2 if term in primary
                                else 1 if term in haystack else 0 for term in terms)
                    results.append({
                        "id": reminder.id, "source": source, "title": title, "status": status, "link": link,
                        "date": on, "amount": amount, "currency": view.get("currency"), "category": cat_label or None,
                        "match": "Title match" if terms and all(term in primary for term in terms) else
                                 "Approximate title match" if unmatched else "Metadata match" if terms else "Filter match", "_score": score,
                    })
                continue

            model = MODELS_BY_SOURCE[source]
            query = select(model).where(model.owner_id == service.owner)
            if hasattr(model, "deleted_at"):
                query = query.where(model.deleted_at.is_not(None) if filters.archived else model.deleted_at.is_(None))
            elif filters.archived:
                continue
            if source == "documents":
                if filters.favorite_only:
                    query = query.where(
                        select(DocumentFavorite.id).where(
                            DocumentFavorite.owner_id == service.owner,
                            DocumentFavorite.document_id == Document.id,
                        ).exists()
                    )
                if filters.archived:
                    query = query.where(Document.status.in_(("available", "archived")))
                else:
                    query = query.where(Document.status == "available")
            if filters.currency:
                if not hasattr(model, "currency"):
                    continue
                query = query.where(model.currency == filters.currency)
            column = {
                "expenses": Expense.occurred_on, "bills": MODELS["bills"].due_on,
                "warranties": Warranty.expires_on,
                "insurance": InsurancePolicy.expires_on, "subscriptions": Subscription.renewal_on,
            }.get(source, model.created_at)

            if filters.date_type != "default":
                field = {
                    "created": "created_at",
                    "updated": "updated_at",
                    "document": "document_date",
                    "expiry": "expires_on",
                }[filters.date_type]
                column = getattr(model, field, None)
                if column is None:
                    continue

            timestamp_column = column.key in {"created_at", "updated_at"}

            if filters.start:
                query = query.where(
                    column >= (
                        service.at(db, filters.start)
                        if timestamp_column else filters.start
                    )
                )
            if filters.end:
                if timestamp_column:
                    if filters.end < date.max:
                        query = query.where(
                            column < service.at(db, filters.end + timedelta(days=1))
                        )
                else:
                    query = query.where(column <= filters.end)
            rows = db.scalars(query.order_by(model.created_at.desc(), model.id).limit(candidate_limit + 1)).all()
            truncated |= len(rows) > candidate_limit
            batch = rows[:candidate_limit]
            tags_by_doc, ocr_by_doc = (
                _document_enrichment(db, actor, vault, [r.id for r in batch])
                if source == "documents" else ({}, {})
            )
            for row in batch:
                if monotonic() >= stop_at:
                    truncated = True
                    break
                scanned_count += 1
                parent = row.id
                cat_label, cat_code = "", ""
                ocr_text = ""
                if source == "documents":
                    details = {}
                    if row.details_ciphertext:
                        details = json.loads(vault.decode(actor, row.id, "details", row.details_ciphertext))
                    cat_label, cat_code = categories["documents"].get(row.category_id, ("", ""))
                    doc_tags = tags_by_doc.get(row.id, [])
                    if filters.tag and not any(
                        normalize(filters.tag) == normalize(str(tag))
                        for tag in doc_tags
                    ):
                        continue
                    ocr_text = ocr_by_doc.get(row.id, "")
                    view = {
                        "title": vault.decode(actor, row.id, "title", row.title_ciphertext),
                        "status": row.status,
                        "description": details.get("description") or "",
                        "issuer": details.get("issuer") or "",
                        "tags": " ".join(doc_tags),
                    }
                    link = "/app/vault/trash" if filters.archived else f"/app/vault/documents/{row.id}"
                elif source == "assets":
                    view = assets.serialize(row, private=False)
                    if row.custom_category_id:
                        cat_label, cat_code = categories["custom_assets"].get(row.custom_category_id, ("", ""))
                    elif row.category_id:
                        cat_label, cat_code = categories["assets"].get(row.category_id, ("", ""))
                    link = f"/app/assets/{row.id}"
                elif source in MODELS:
                    view = service.view(db, source, row)
                    if source == "bills" and row.category_id:
                        cat_label, cat_code = categories["bills"].get(row.category_id, ("", ""))
                    elif source in {"expenses", "budgets"} and getattr(row, "category_id", None):
                        cat_label, cat_code = categories["expenses"].get(row.category_id, ("", ""))
                    elif source == "insurance" and row.type_id:
                        cat_label, cat_code = categories["insurance"].get(row.type_id, ("", ""))
                    elif source == "subscriptions":
                        cat_label = str(view.get("category") or "")
                    link = f"/app/{source}/{row.id}"
                else:
                    view, parent = asset_child_view(assets, row, source, today)
                    link = "/app/warranty-claims" if source == "warranty-claims" else f"/app/assets/{parent}"

                if category_filter:
                    cat_haystack = normalize(f"{cat_label} {cat_code}")
                    if not cat_haystack or category_filter not in cat_haystack:
                        continue

                status = view.get("status")
                if filters.status == "unpaid":
                    if source != "bills" or Decimal(view.get("outstanding", "0")) <= 0 or status == "cancelled":
                        continue
                elif filters.status and filters.status != status:
                    continue
                amount = view.get("amount", view.get("premium", view.get("purchase_price")))
                if filters.minimum is not None and (amount is None or Decimal(amount) < filters.minimum):
                    continue
                if filters.maximum is not None and (amount is None or Decimal(amount) > filters.maximum):
                    continue
                title = view.get("title") or view.get("name") or view.get("provider") or source.replace("-", " ").title()
                primary = normalize(title)
                metadata = normalize(" ".join(str(view.get(key) or "") for key in (
                    "brand", "model", "provider", "kind", "description", "issuer", "tags",
                    "notes", "reference", "serial_number", "merchant",
                    "policyholder", "invoice_number", "priority",
                )) + f" {cat_label} {cat_code}")
                ocr_norm = normalize(ocr_text)
                haystack = f"{primary} {metadata} {ocr_norm} {row.id}"
                unmatched = [term for term in terms if term not in haystack]
                if unmatched and not (len(unmatched) == 1 and 5 <= len(unmatched[0]) <= 24 and
                    any(SequenceMatcher(None, unmatched[0], word).ratio() >= 0.82
                        for word in primary.split()[:12] if abs(len(word) - len(unmatched[0])) <= 2)):
                    continue
                score = sum(4 if primary == term else 3 if primary.startswith(term) else 2 if term in primary
                            else 1 if term in haystack else 0 for term in terms)
                if terms and all(term in primary for term in terms):
                    match_label = "Title match"
                elif unmatched:
                    match_label = "Approximate title match"
                elif terms and ocr_norm and any(term in ocr_norm and term not in primary and term not in metadata for term in terms):
                    match_label = "Confirmed OCR match"
                elif terms:
                    match_label = "Metadata match"
                else:
                    match_label = "Filter match"
                results.append({
                    "id": row.id, "source": source, "title": title, "status": status, "link": link,
                    "date": getattr(row, column.key), "amount": amount, "currency": view.get("currency"),
                    "category": cat_label or None, "match": match_label, "_score": score,
                })
    def date_key(item):
        value = item.get("date")
        if value is None:
            return 0
        if isinstance(value, date):
            return value.toordinal()
        try:
            return date.fromisoformat(str(value)[:10]).toordinal()
        except ValueError:
            return 0

    results.sort(key=lambda item: (item["source"], str(item["id"])))

    if filters.sort == "newest":
        results.sort(key=date_key, reverse=True)
    elif filters.sort == "oldest":
        results.sort(key=lambda item: date_key(item) or date.max.toordinal())
    elif filters.sort == "title":
        results.sort(key=lambda item: normalize(item["title"]))
    else:
        results.sort(
            key=lambda item: (-item["_score"], -date_key(item))
        )

    for item in results:
        item.pop("_score", None)
    index = (data.page - 1) * PAGE_SIZE
    return {
        "items": results[index:index + PAGE_SIZE],
        "total": len(results),
        "truncated": truncated,
        "scanned_count": scanned_count,
        "scanned_limit": candidate_limit,
        "page": data.page,
        "more": len(results) > index + PAGE_SIZE,
        "interpreted": interpreted,
    }


def asset_child_view(service, row, source, today):
    if source == "warranty-claims":
        return service.claim(row), row.warranty_id
    if source == "warranties":
        return service.warranty(row, today), row.asset_id
    if source == "services":
        return service.service(row), row.asset_id
    return service.schedule(row, today), row.asset_id
