"""Owner-scoped asset operations and encrypted lifecycle metadata."""
from calendar import monthrange
from datetime import date, datetime, time, timedelta
from decimal import Decimal
import json
import re
from uuid import UUID, uuid4, uuid5
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import and_, or_, select, text

from app.models.assets import Asset, AssetCategory, AssetDocument, CustomAssetCategory, MaintenanceSchedule, ServiceRecord, Warranty, WarrantyClaim
from app.models.documents import Document, DocumentVersion
from app.models.identity import UserProfile
from app.models.operations import AuditLog
from app.schemas.assets import ReminderCandidate
from app.services.auth.store import AuthError
from app.services.encryption.documents import utcnow
from app.services.ocr.contracts import VerifiedHandoff
from app.services.ocr.jobs import Jobs
from app.services.warranties.assistant import claim_steps

SEARCH_LIMIT = 300
TERMINAL = {"sold", "donated", "disposed", "retired"}


def add_months(value: date, months: int) -> date:
    year, index = divmod(value.year * 12 + value.month - 1 + months, 12)
    if not 1 <= year <= 9999:
        raise AuthError(422, "asset_date_out_of_range")
    return date(year, index + 1, min(value.day, monthrange(year, index + 1)[1]))


def warranty_status(starts, expiry, today, *, lifetime=False, cancelled=False, warning=30):
    remaining = (expiry - today).days if expiry else None
    if cancelled:
        state = "cancelled"
    elif starts and starts > today:
        state = "upcoming"
    elif lifetime:
        state = "lifetime"
    elif remaining is None:
        state = "unknown_expiry"
    elif remaining < 0:
        state = "expired"
    elif remaining <= warning:
        state = "expiring_soon"
    else:
        state = "active"
    progress = None
    if starts and expiry:
        span = (expiry - starts).days + 1
        progress = max(0, min(100, ((today - starts).days * 100) // span))
    return {"status": state, "days_remaining": remaining, "coverage_progress": progress}


def estimate(purchase, rules):
    if purchase is None or rules.residual > purchase or rules.elapsed > rules.years:
        raise AuthError(422, "asset_depreciation_assumptions_invalid")
    if rules.method == "straight_line":
        value = purchase - (purchase - rules.residual) * Decimal(rules.elapsed) / rules.years
    elif rules.annual_percent is None:
        raise AuthError(422, "asset_depreciation_rate_required")
    else:
        value = purchase if rules.elapsed == 0 else purchase * (1 - rules.annual_percent / 100) ** rules.elapsed
    return max(rules.residual, value).quantize(Decimal(".0001"))


def recurrence(due, unit, interval):
    try:
        if unit in {"days", "weeks"}:
            return due + timedelta(days=interval * (7 if unit == "weeks" else 1))
        if unit in {"months", "years"}:
            return add_months(due, interval * (12 if unit == "years" else 1))
    except OverflowError:
        raise AuthError(422, "asset_date_out_of_range") from None
    return None


def stamp(value):
    return date.fromisoformat(value) if value else None


class Assets:
    def __init__(self, actor, vault):
        self.actor, self.vault = actor, vault
        self.owner = actor.user_id
        self.db = vault.sessions
        self.keys = vault.keys

    def owned(self, db, model, identifier, *, lock=False):
        query = select(model).where(model.owner_id == self.owner, model.id == identifier)
        row = db.scalar(query.with_for_update() if lock else query)
        if row is None:
            raise AuthError(404, "asset_record_unavailable")
        return row

    def seal(self, identifier, purpose, data):
        return self.keys.metadata(self.owner, identifier, purpose, json.dumps(data, ensure_ascii=False).encode())

    def open(self, row, purpose, value, default=None):
        return json.loads(self.keys.metadata(self.owner, row.id, purpose, value, decrypt=True)) if value is not None else default

    def event(self, db, asset, code):
        db.add(AuditLog(actor_id=self.owner, subject_id=self.owner, resource_id=asset,
                        resource_kind="asset", event_code=code, outcome="allowed"))

    def zone(self, db):
        name = db.scalar(select(UserProfile.timezone).where(UserProfile.owner_id == self.owner))
        try:
            return ZoneInfo(name or "UTC")
        except ZoneInfoNotFoundError:
            return ZoneInfo("UTC")

    def today(self, db):
        return utcnow().astimezone(self.zone(db)).date()

    def check_revision(self, row, revision):
        if row.revision != revision:
            raise AuthError(409, "asset_revision_conflict")

    def validate_document(self, db, identifier, version=None):
        if not identifier:
            return
        doc = db.scalar(select(Document).where(Document.owner_id == self.owner, Document.id == identifier,
                                               Document.deleted_at.is_(None), Document.status == "available"))
        if not doc:
            raise AuthError(404, "asset_document_unavailable")
        if version and not db.scalar(select(DocumentVersion.id).where(
            DocumentVersion.owner_id == self.owner, DocumentVersion.id == version,
            DocumentVersion.document_id == identifier, DocumentVersion.encryption_status == "available",
        )):
            raise AuthError(404, "asset_document_unavailable")

    def category_list(self):
        with self.db() as db:
            system = [dict(id=row.id, label=row.label, code=row.code, custom=False)
                      for row in db.scalars(select(AssetCategory).order_by(AssetCategory.label))]
            custom = [dict(id=row.id, label=self.open(row, "asset_category", row.label_ciphertext), code="custom", custom=True)
                      for row in db.scalars(select(CustomAssetCategory).where(CustomAssetCategory.owner_id == self.owner)
                                            .order_by(CustomAssetCategory.created_at).limit(50))]
            return system + custom

    def category_create(self, label):
        with self.db.begin() as db:
            db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:owner, 707))"), {"owner": str(self.owner)})
            existing = db.scalars(select(CustomAssetCategory).where(CustomAssetCategory.owner_id == self.owner).limit(50)).all()
            if len(existing) >= 50 or any(self.open(row, "asset_category", row.label_ciphertext).casefold() == label.casefold() for row in existing):
                raise AuthError(409, "asset_category_duplicate_or_limit")
            identifier = uuid4()
            db.add(CustomAssetCategory(id=identifier, owner_id=self.owner, label_ciphertext=self.seal(identifier, "asset_category", label)))
            return {"id": identifier}

    def identity_digest(self, domain, value):
        if not value:
            return None
        signature = self.keys.fingerprint(self.owner)
        signature.update((domain + "\x00" + " ".join(value.casefold().split())).encode())
        return signature.digest()

    def write_asset(self, db, row, data, extra):
        if data.category_id and not db.get(AssetCategory, data.category_id):
            raise AuthError(422, "asset_category_unavailable")
        if data.custom_category_id:
            self.owned(db, CustomAssetCategory, data.custom_category_id)
        if data.purchased_on and row.disposed_on and data.purchased_on > row.disposed_on:
            raise AuthError(422, "asset_purchase_after_disposal")
        row.category_id, row.custom_category_id = data.category_id, data.custom_category_id
        row.purchased_on, row.purchase_price, row.currency = data.purchased_on, data.purchase_price, data.currency
        for name, column in (("name", "name_ciphertext"), ("brand", "manufacturer_ciphertext"), ("model", "model_ciphertext"),
                             ("serial", "serial_ciphertext"), ("merchant", "merchant_ciphertext")):
            value = getattr(data, name)
            setattr(row, column, self.seal(row.id, "asset_" + name, value) if value else None)
        row.serial_digest = self.identity_digest("asset_serial", data.serial)
        row.imei_digest = self.identity_digest("asset_imei", data.imei)
        fields = data.model_dump(mode="json", exclude={"name", "brand", "model", "serial", "merchant", "category_id",
                            "custom_category_id", "purchased_on", "purchase_price", "currency",
                            "request_id", "revision", "source", "documents", "warranty"})
        row.details_ciphertext = self.seal(row.id, "asset_details", {**extra, **fields})

    def serialize(self, row, *, private=True):
        detail = self.open(row, "asset_details", row.details_ciphertext, {})
        info = {**detail, "id": row.id, "revision": row.revision, "status": row.status,
                "category_id": row.category_id, "custom_category_id": row.custom_category_id,
                "favourite": row.favourite, "viewed_at": row.viewed_at, "created_at": row.created_at,
                "purchased_on": row.purchased_on, "purchase_price": str(row.purchase_price) if row.purchase_price is not None else None,
                "currency": row.currency, "disposed_on": row.disposed_on}
        for name, column in (("name", "name_ciphertext"), ("brand", "manufacturer_ciphertext"), ("model", "model_ciphertext"),
                             ("serial", "serial_ciphertext"), ("merchant", "merchant_ciphertext")):
            info[name] = self.open(row, "asset_" + name, getattr(row, column), "")
        if not private:
            return {key: info.get(key) for key in ("id", "revision", "name", "brand", "model", "status", "category_id",
                    "custom_category_id", "purchased_on", "purchase_price", "currency", "condition", "location", "favourite")}
        return info

    def drafts(self, source):
        job = Jobs(self.vault).get(self.actor, source.job_id)
        review = job.get("review") or {}
        if job.get("review_status") != "verified" or not review.get("handoff"):
            raise AuthError(409, "asset_confirmed_ocr_required")
        handoff = VerifiedHandoff.model_validate(review["handoff"])
        if handoff.job_id != source.job_id or handoff.document_id != job["document_id"] or handoff.version_id != job["version_id"]:
            raise AuthError(409, "asset_confirmed_ocr_required")
        if handoff.classification not in {"purchase_invoice", "shopping_bill", "tax_invoice", "warranty"}:
            raise AuthError(422, "asset_ocr_type_unsupported")
        fields = {field.name: field.value for field in handoff.fields}
        mapped = {key: fields[field] for key, field in {
            "name": "product", "brand": "brand", "model": "model", "serial": "serial", "merchant": "provider",
            "purchased_on": "purchase_date", "invoice_number": "invoice_number",
        }.items() if field in fields}
        if "currency" in fields and len(fields["currency"]) == 3 and fields["currency"].isupper():
            mapped["currency"] = fields["currency"]
        rows = review.get("line_items") or {}
        eligible = {key: value["values"] for key, value in rows.items() if not value.get("warnings")}
        if source.item is not None:
            item = eligible.get(str(source.item))
            if not item:
                raise AuthError(422, "asset_ocr_line_unconfirmed")
            mapped["name"] = item["description"]
            from app.services.ocr.extraction import normalized
            quantity, status = normalized(item["quantity"], "number")
            count = Decimal(quantity) if status == "valid" else Decimal(0)
            if count == count.to_integral_value() and 1 <= count <= 10000:
                mapped["quantity"] = int(count)
            amount, status = normalized(item["line_total"], "money")
            if status == "valid" and "currency" in mapped:
                mapped["purchase_price"] = amount
        elif not eligible and "total" in fields and "currency" in mapped:
            mapped["purchase_price"] = fields["total"]
        if "purchase_price" not in mapped:
            mapped.pop("currency", None)
        kind = "warranty" if handoff.classification == "warranty" else "invoice"
        warranty = {key: fields[source_key] for key, source_key in {
            "provider": "warranty_provider", "starts_on": "start_date", "expires_on": "expiry_date",
        }.items() if source_key in fields}
        if warranty.get("starts_on"):
            warranty["start_confirmed"] = True
        duration = re.fullmatch(r"([1-9][0-9]{0,2})\s+(months?|years?)", fields.get("duration", ""), re.I)
        if duration:
            months = int(duration[1]) * (12 if duration[2].casefold().startswith("year") else 1)
            if months <= 1200:
                warranty["duration_months"] = months
        return {"fields": mapped, "items": eligible, "handoff": handoff.model_dump(mode="json"),
                "kind": kind, "warranty": warranty}

    def create(self, data):
        draft = self.drafts(data.source) if data.source else None
        if draft and draft["items"] and data.source.item is None:
            raise AuthError(422, "asset_ocr_line_selection_required")
        identity = (f"asset-ocr/{draft['handoff']['version_id']}/{data.source.item}" if draft else f"asset-request/{data.request_id}")
        identifier = uuid5(self.owner, identity)
        with self.db.begin() as db:
            db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 708))"), {"key": str(identifier)})
            existing = db.scalar(select(Asset).where(Asset.id == identifier, Asset.owner_id == self.owner))
            if existing:
                return self.serialize(existing)
            row = Asset(id=identifier, owner_id=self.owner, revision=1, favourite=False, status="active")
            extra = {"source": draft["handoff"]} if draft else {}
            self.write_asset(db, row, data, extra)
            db.add(row)
            db.flush()
            for item in data.documents:
                self.link(db, row, item.document_id, item.kind, item.version_id)
            if draft:
                handoff = draft["handoff"]
                self.link(db, row, UUID(handoff["document_id"]), draft["kind"], UUID(handoff["version_id"]))
            if data.warranty:
                warranty = Warranty(id=uuid4(), owner_id=self.owner, asset_id=identifier)
                self.write_warranty(db, warranty, data.warranty)
                db.add(warranty)
                self.event(db, identifier, "asset_warranty_recorded")
            self.event(db, identifier, "asset_registered")
            return self.serialize(row)

    def update(self, asset_id, data):
        with self.db.begin() as db:
            row = self.owned(db, Asset, asset_id, lock=True)
            self.check_revision(row, data.revision)
            prior = self.open(row, "asset_details", row.details_ciphertext, {})
            self.write_asset(db, row, data, prior)
            row.revision += 1
            self.event(db, row.id, "asset_updated")
            for name, default in (("condition", "unknown"), ("ownership", "owned"), ("location", "")):
                if prior.get(name, default) != getattr(data, name):
                    self.event(db, row.id, f"asset_{name}_changed")
            return self.serialize(row)

    def transition(self, asset_id, data):
        with self.db.begin() as db:
            row = self.owned(db, Asset, asset_id, lock=True)
            self.check_revision(row, data.revision)
            if row.status == data.status:
                return self.serialize(row)
            metadata = self.open(row, "asset_details", row.details_ciphertext, {})
            when = data.occurred_on or self.today(db)
            if when > self.today(db) or (row.purchased_on and when < row.purchased_on):
                raise AuthError(422, "asset_transition_date_invalid")
            restoring = row.status == "archived" and data.status == "active"
            status = metadata.pop("prior_status", "active") if restoring else data.status
            if status == "archived":
                metadata["prior_status"] = row.status
            if data.status in TERMINAL:
                row.disposed_on = when
                metadata["lifecycle_note"] = data.notes
                if data.status == "sold" and data.sale_price is not None:
                    metadata["sale"] = {"on": when.isoformat(), "price": str(data.sale_price), "currency": data.currency}
            row.status = status
            row.revision += 1
            row.details_ciphertext = self.seal(row.id, "asset_details", metadata)
            self.event(db, row.id, "asset_restored" if restoring else "asset_" + row.status)
            return self.serialize(row)

    def link(self, db, asset, document, kind, version):
        self.validate_document(db, document, version)
        existing = db.scalar(select(AssetDocument).where(AssetDocument.owner_id == self.owner,
                            AssetDocument.asset_id == asset.id, AssetDocument.document_id == document, AssetDocument.kind == kind))
        if existing:
            return existing.id
        identifier = uuid4()
        db.add(AssetDocument(id=identifier, owner_id=self.owner, asset_id=asset.id, document_id=document, kind=kind))
        if version:
            details = self.open(asset, "asset_details", asset.details_ciphertext, {})
            details.setdefault("link_versions", {})[str(identifier)] = str(version)
            asset.details_ciphertext = self.seal(asset.id, "asset_details", details)
        self.event(db, asset.id, "asset_document_linked")
        return identifier

    def documents(self, db, asset, versions):
        query = select(AssetDocument, Document).join(Document, and_(Document.id == AssetDocument.document_id,
            Document.owner_id == AssetDocument.owner_id)).where(AssetDocument.owner_id == self.owner,
            AssetDocument.asset_id == asset).order_by(AssetDocument.created_at).limit(100)
        return [{"id": link.id, "document_id": doc.id, "kind": link.kind, "version_id": versions.get(str(link.id)),
                 "available": doc.deleted_at is None and doc.status == "available"} for link, doc in db.execute(query)]

    def duplicates(self, data):
        with self.db() as db:
            exact = []
            candidates = []
            for column, value in ((Asset.serial_digest, self.identity_digest("asset_serial", data.serial)),
                                  (Asset.imei_digest, self.identity_digest("asset_imei", data.imei))):
                if value:
                    candidates.append(column == value)
            if candidates:
                exact = db.scalars(select(Asset.id).where(Asset.owner_id == self.owner, or_(*candidates)).limit(25)).all()
            possible = []
            if data.purchased_on and data.model:
                query = select(Asset).where(Asset.owner_id == self.owner, Asset.purchased_on == data.purchased_on,
                     Asset.purchase_price == data.purchase_price, Asset.currency == data.currency).limit(100)
                for row in db.scalars(query):
                    detail = self.serialize(row)
                    if row.id not in exact and detail["model"].casefold() == data.model.casefold() and (
                        not data.invoice_number or detail.get("invoice_number", "").casefold() == data.invoice_number.casefold()
                    ):
                        possible.append(row.id)
            return {"exact": exact, "possible": possible}

    def write_warranty(self, db, row, data):
        self.validate_document(db, data.document_id)
        row.warranty_document_id = data.document_id
        row.starts_on = data.starts_on
        row.expires_on = data.expires_on
        expiry_source = "explicit" if data.expires_on else None
        if not row.expires_on and data.starts_on and data.duration_months and data.start_confirmed:
            row.expires_on = add_months(data.starts_on, data.duration_months)
            expiry_source = "calculated"
        row.verification_status = "verified" if data.start_confirmed else "unverified"
        row.provider_ciphertext = self.seal(row.id, "warranty_provider", data.provider)
        row.details_ciphertext = self.seal(row.id, "warranty_details", {
            **data.model_dump(mode="json", exclude={"provider", "document_id", "starts_on", "expires_on"}),
            "expiry_source": expiry_source,
        })

    def warranty(self, row, today):
        value = self.open(row, "warranty_details", row.details_ciphertext, {})
        return {**value, "id": row.id, "asset_id": row.asset_id, "provider": self.open(row, "warranty_provider", row.provider_ciphertext, ""),
                "starts_on": row.starts_on, "expires_on": row.expires_on, "document_id": row.warranty_document_id,
                **warranty_status(row.starts_on, row.expires_on, today, lifetime=value.get("lifetime", False),
                                  cancelled=value.get("cancelled", False), warning=value.get("warning_days", 30))}

    def document_change(self, asset_id, data=None, link_id=None):
        with self.db.begin() as db:
            asset = self.owned(db, Asset, asset_id, lock=True)
            if data:
                return {"id": self.link(db, asset, data.document_id, data.kind, data.version_id)}
            link = self.owned(db, AssetDocument, link_id)
            if link.asset_id != asset.id:
                raise AuthError(404, "asset_document_unavailable")
            details = self.open(asset, "asset_details", asset.details_ciphertext, {})
            details.get("link_versions", {}).pop(str(link_id), None)
            asset.details_ciphertext = self.seal(asset.id, "asset_details", details)
            db.delete(link)
            self.event(db, asset_id, "asset_document_unlinked")
            return {"id": link_id}
    def listing(self, search, category, status, condition, brand, location, offset, sort, before, after, minimum, maximum, fav, coverage):
        with self.db() as db:
            query = select(Asset).where(Asset.owner_id == self.owner, Asset.deleted_at.is_(None))
            if status:
                query = query.where(Asset.status == status)
            if category:
                query = query.where(or_(Asset.category_id == category, Asset.custom_category_id == category))
            if fav:
                query = query.where(Asset.favourite.is_(True))
            for value, predicate in ((before, Asset.purchased_on <= before if before else None),
                    (after, Asset.purchased_on >= after if after else None),
                    (minimum, Asset.purchase_price >= minimum if minimum is not None else None),
                    (maximum, Asset.purchase_price <= maximum if maximum is not None else None)):
                if value is not None:
                    query = query.where(predicate)
            sorter = {"newest": Asset.created_at.desc(), "oldest": Asset.created_at.asc(),
                      "price": Asset.purchase_price.desc().nulls_last(), "recent": Asset.viewed_at.desc().nulls_last()}[sort]
            if sort == "recent":
                query = query.where(Asset.viewed_at.is_not(None))
            rows = db.scalars(query.order_by(sorter, Asset.id).limit(SEARCH_LIMIT + 1)).all()
            today = self.today(db)
            covered = {}
            if coverage and rows:
                for row in db.scalars(select(Warranty).where(
                    Warranty.owner_id == self.owner, Warranty.asset_id.in_([asset.id for asset in rows]), Warranty.deleted_at.is_(None),
                ).limit(6000)):
                    covered.setdefault(row.asset_id, set()).add(self.warranty(row, today)["status"])
            items = []
            for row in rows[:SEARCH_LIMIT]:
                item = self.serialize(row, private=False)
                if condition and item["condition"] != condition:
                    continue
                if brand and brand.casefold() not in item["brand"].casefold():
                    continue
                if location and location.casefold() not in (item["location"] or "").casefold():
                    continue
                if search and search.casefold() not in " ".join((item["name"], item["brand"], item["model"])).casefold():
                    continue
                if coverage and coverage not in covered.get(row.id, {"missing"}):
                    continue
                items.append(item)
            return {"items": items[offset:offset + 24], "total": len(items), "truncated": len(rows) > SEARCH_LIMIT,
                    "limit": SEARCH_LIMIT, "page_size": 24}

    def mark(self, identifier, *, favourite=None):
        with self.db.begin() as db:
            row = self.owned(db, Asset, identifier, lock=True)
            if favourite is None:
                row.viewed_at = utcnow()
            else:
                row.favourite = favourite
            return {"id": row.id, "favourite": row.favourite}

    def timeline(self, db, identifier):
        query = select(AuditLog).where(AuditLog.subject_id == self.owner, AuditLog.resource_kind == "asset",
            AuditLog.resource_id == identifier).order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(100)
        return [{"id": event.id, "event": event.event_code, "at": event.created_at} for event in db.scalars(query)]

    def asset_detail(self, identifier):
        with self.db() as db:
            row = self.owned(db, Asset, identifier)
            today = self.today(db)
            asset = self.serialize(row)
            asset["documents"] = self.documents(db, row.id, asset.pop("link_versions", {}))
            warrants = self.children(db, Warranty, row.id, Warranty.deleted_at.is_(None))
            asset["warranties"] = [self.warranty(w, today) for w in warrants]
            asset["services"] = [service for record in self.children(db, ServiceRecord, row.id)
                                 if not (service := self.service(record)).get("removed")]
            asset["maintenance"] = [self.schedule(record, today) for record in self.children(db, MaintenanceSchedule, row.id)]
            warranty_ids = select(Warranty.id).where(Warranty.owner_id == self.owner, Warranty.asset_id == row.id)
            asset["claims"] = [self.claim(c) for c in db.scalars(select(WarrantyClaim).where(
                WarrantyClaim.owner_id == self.owner, WarrantyClaim.warranty_id.in_(warranty_ids),
            ).order_by(WarrantyClaim.created_at.desc()).limit(100))]
            for warranty in asset["warranties"]:
                warranty["claim_steps"] = claim_steps(asset, warranty, today)
            asset["timeline"] = self.timeline(db, row.id)
            asset["record_checks"] = [label for label, missing in (
                ("Add purchase details", not row.purchased_on or row.purchase_price is None),
                ("Link purchase proof", not any(d["kind"] == "invoice" and d["available"] for d in asset["documents"])),
                ("Review overdue maintenance", any(m["status"] == "overdue" for m in asset["maintenance"])),
            ) if missing]
            return asset

    def reminder_candidates(self, identifier):
        asset = self.asset_detail(identifier)
        candidates = []
        def add(kind, source, due):
            source_id = UUID(str(source))
            stable_kind = "maintenance" if kind.startswith("maintenance_") else kind
            candidates.append(ReminderCandidate(
                idempotency_key=uuid5(self.owner, f"{stable_kind}/{source_id}/{due}"),
                asset_id=identifier, source_id=source_id, kind=kind, due_on=due,
            ))
        for warranty in asset["warranties"]:
            if warranty["expires_on"] and warranty["status"] not in {"cancelled", "expired"}:
                add("warranty_expiry", warranty["id"], warranty["expires_on"])
        for schedule in asset["maintenance"]:
            if schedule["active"] and schedule["status"] != "usage_based":
                kind = "maintenance_overdue" if schedule["status"] == "overdue" else "maintenance_due"
                add(kind, schedule["id"], schedule["due_on"])
        for claim in asset["claims"]:
            if claim.get("expected_on") and claim["status"] not in {"closed", "cancelled", "denied"}:
                add("claim_follow_up", claim["id"], stamp(claim["expected_on"]))
        for record in asset["services"]:
            if record.get("service_warranty_on"):
                add("service_warranty_expiry", record["id"], stamp(record["service_warranty_on"]))
        return candidates

    def children(self, db, model, asset_id, *conditions):
        return db.scalars(select(model).where(model.owner_id == self.owner, model.asset_id == asset_id, *conditions)
                          .order_by(model.created_at.desc(), model.id.desc()).limit(100)).all()

    def warranty_change(self, asset_id, data=None, identifier=None):
        with self.db.begin() as db:
            self.owned(db, Asset, asset_id, lock=True)
            row = self.owned(db, Warranty, identifier, lock=True) if identifier else Warranty(id=uuid4(), owner_id=self.owner, asset_id=asset_id)
            if row.asset_id != asset_id or row.deleted_at:
                raise AuthError(404, "asset_record_unavailable")
            if data is None:
                row.deleted_at = utcnow()
            else:
                self.write_warranty(db, row, data)
                db.add(row)
            self.event(db, asset_id, "asset_warranty_changed")
            return self.warranty(row, self.today(db))

    def service(self, row):
        details = self.open(row, "asset_service", row.description_ciphertext, {})
        costs = [Decimal(details[key]) for key in ("labour", "parts", "tax") if details.get(key) is not None]
        return {**details, "id": row.id, "asset_id": row.asset_id, "serviced_on": row.serviced_on,
                "provider": self.open(row, "asset_service_provider", row.provider_ciphertext, ""),
                "document_id": row.document_id, "total": str(row.expense_amount) if row.expense_amount is not None else None,
                "currency": row.currency, "total_mismatch": bool(costs) and sum(costs, Decimal(0)) != row.expense_amount}

    def service_change(self, asset_id, data=None, identifier=None):
        with self.db.begin() as db:
            self.owned(db, Asset, asset_id, lock=True)
            row = self.owned(db, ServiceRecord, identifier, lock=True) if identifier else ServiceRecord(id=uuid4(), owner_id=self.owner, asset_id=asset_id)
            if row.asset_id != asset_id or self.service(row).get("removed"):
                raise AuthError(404, "asset_record_unavailable")
            if data is None:
                detail = self.open(row, "asset_service", row.description_ciphertext, {})
                detail["removed"] = True
                row.description_ciphertext = self.seal(row.id, "asset_service", detail)
            else:
                self.validate_document(db, data.document_id)
                row.document_id, row.serviced_on, row.expense_amount, row.currency = data.document_id, data.serviced_on, data.total, data.currency
                row.provider_ciphertext = self.seal(row.id, "asset_service_provider", data.provider)
                row.description_ciphertext = self.seal(row.id, "asset_service", data.model_dump(mode="json", exclude={
                    "document_id", "serviced_on", "total", "currency", "provider"}))
                db.add(row)
            self.event(db, asset_id, "asset_service_changed")
            return self.service(row)

    def claim(self, row):
        value = self.open(row, "asset_claim", row.outcomes_ciphertext, {})
        checklist = [{"item": "Describe the issue", "complete": bool(value.get("issue"))},
                     {"item": "Record date of issue", "complete": bool(value.get("occurred_on"))},
                     {"item": "Gather supporting documents", "complete": bool(value.get("documents"))},
                     {"item": "Record service center or provider contact", "complete": bool(value.get("center") or value.get("contact"))}]
        return {**value, "id": row.id, "warranty_id": row.warranty_id, "status": row.status, "status_source": "user",
                "reference": self.open(row, "asset_claim_reference", row.claim_reference_ciphertext, ""), "checklist": checklist}

    def claim_change(self, asset_id, warranty_id, data, identifier=None):
        with self.db.begin() as db:
            self.owned(db, Asset, asset_id, lock=True)
            warranty = self.owned(db, Warranty, warranty_id)
            if warranty.asset_id != asset_id:
                raise AuthError(404, "asset_record_unavailable")
            row = self.owned(db, WarrantyClaim, identifier, lock=True) if identifier else WarrantyClaim(
                id=uuid4(), owner_id=self.owner, warranty_id=warranty_id, submitted_at=utcnow())
            if row.warranty_id != warranty_id or (warranty.deleted_at and identifier is None):
                raise AuthError(404, "asset_record_unavailable")
            for document in data.documents:
                self.validate_document(db, document)
            row.status = data.status
            row.closed_at = utcnow() if row.status in {"closed", "cancelled"} else None
            row.claim_reference_ciphertext = self.seal(row.id, "asset_claim_reference", data.reference)
            row.outcomes_ciphertext = self.seal(row.id, "asset_claim", data.model_dump(mode="json", exclude={"reference", "status"}))
            db.add(row)
            self.event(db, asset_id, "asset_claim_changed")
            return self.claim(row)

    def schedule(self, row, today):
        details = self.open(row, "asset_schedule", row.details_ciphertext, {})
        due = row.next_due_at.astimezone(ZoneInfo(row.timezone)).date()
        status = details.get("inactive_reason", "completed") if not row.active else (
            "usage_based" if details.get("unit") == "usage" else "overdue" if due < today else "due" if due == today else "upcoming")
        return {**details, "id": row.id, "asset_id": row.asset_id, "title": self.open(row, "asset_schedule_title", row.label_ciphertext, ""),
                "due_on": due, "active": row.active, "status": status}

    def schedule_create(self, asset_id, data):
        with self.db.begin() as db:
            self.owned(db, Asset, asset_id, lock=True)
            if (data.unit == "usage") != bool(data.usage_target):
                raise AuthError(422, "asset_usage_target_required")
            zone = self.zone(db)
            identifier = uuid4()
            row = MaintenanceSchedule(id=identifier, asset_id=asset_id, owner_id=self.owner, active=True,
                next_due_at=datetime.combine(data.due_on, time(12), tzinfo=zone), timezone=zone.key,
                recurrence_rule=f"{data.unit}:{data.interval}", label_ciphertext=self.seal(identifier, "asset_schedule_title", data.title),
                details_ciphertext=self.seal(identifier, "asset_schedule", data.model_dump(mode="json", exclude={"title", "due_on"})))
            db.add(row)
            self.event(db, asset_id, "asset_maintenance_scheduled")
            return self.schedule(row, self.today(db))

    def schedule_action(self, asset_id, schedule_id, data):
        with self.db.begin() as db:
            self.owned(db, Asset, asset_id, lock=True)
            row = self.owned(db, MaintenanceSchedule, schedule_id, lock=True)
            if row.asset_id != asset_id:
                raise AuthError(404, "asset_record_unavailable")
            today = self.today(db)
            current = self.schedule(row, today)
            if not row.active or current["due_on"] != data.expected_due:
                raise AuthError(409, "asset_schedule_changed")
            detail = self.open(row, "asset_schedule", row.details_ciphertext, {})
            history = detail.setdefault("history", [])
            if len(history) >= 240:
                raise AuthError(409, "asset_schedule_history_limit")
            if data.action == "reschedule" and data.effective_on is None:
                raise AuthError(422, "asset_schedule_date_required")
            if data.action == "complete" and data.effective_on and data.effective_on > today:
                raise AuthError(422, "asset_completion_date_invalid")
            unit, interval = detail.get("unit", "once"), detail.get("interval", 1)
            if unit == "usage" and data.action == "complete" and data.usage_reading is None:
                raise AuthError(422, "asset_usage_reading_required")
            next_due = data.effective_on if data.action == "reschedule" else (
                recurrence(current["due_on"], unit, interval) if data.action in {"complete", "skip"} else None)
            history.append({"action": data.action, "date": (data.effective_on or today).isoformat(), "notes": data.notes,
                            "due_on": current["due_on"].isoformat(), "usage_reading": data.usage_reading})
            if data.action == "complete":
                detail["last_completed_on"] = (data.effective_on or today).isoformat()
            if next_due:
                row.next_due_at = datetime.combine(next_due, time(12), tzinfo=ZoneInfo(row.timezone))
            else:
                row.active = False
                detail["inactive_reason"] = {"cancel": "cancelled", "skip": "skipped", "complete": "completed"}[data.action]
            row.details_ciphertext = self.seal(row.id, "asset_schedule", detail)
            event = {"complete": "completed", "skip": "skipped", "cancel": "cancelled", "reschedule": "rescheduled"}[data.action]
            self.event(db, asset_id, "asset_maintenance_" + event)
            return self.schedule(row, today)

    def dashboards(self, kind):
        with self.db() as db:
            assets = db.scalars(select(Asset).where(Asset.owner_id == self.owner, Asset.deleted_at.is_(None))
                                .order_by(Asset.id).limit(SEARCH_LIMIT + 1)).all()
            limited = len(assets) > SEARCH_LIMIT
            assets = assets[:SEARCH_LIMIT]
            ids = [asset.id for asset in assets]
            today = self.today(db)
            names = {asset.id: self.open(asset, "asset_name", asset.name_ciphertext, "") for asset in assets}
            if kind == "warranties":
                rows = db.scalars(select(Warranty).where(Warranty.owner_id == self.owner,
                        Warranty.asset_id.in_(ids), Warranty.deleted_at.is_(None)).order_by(Warranty.expires_on.asc().nulls_last()).limit(1001)).all()
                counts, categories, providers, output = {}, {}, {}, []
                category_by_asset = {a.id: a.category_id or a.custom_category_id for a in assets}
                for row in rows[:1000]:
                    record = self.warranty(row, today)
                    counts[record["status"]] = counts.get(record["status"], 0) + 1
                    provider = record["provider"] or "Unspecified"
                    providers[provider] = providers.get(provider, 0) + 1
                    category = str(category_by_asset[row.asset_id] or "")
                    categories[category] = categories.get(category, 0) + 1
                    output.append({**record, "asset_name": names[row.asset_id]})
                return {"items": output, "counts": counts, "categories": categories, "providers": providers,
                        "without_warranty": len(set(ids) - {r.asset_id for r in rows}),
                        "total": len(output), "truncated": limited or len(rows) > 1000}
            if kind == "claims":
                query = select(WarrantyClaim, Warranty.asset_id).join(Warranty, and_(
                    Warranty.id == WarrantyClaim.warranty_id, Warranty.owner_id == WarrantyClaim.owner_id,
                )).where(WarrantyClaim.owner_id == self.owner, Warranty.asset_id.in_(ids)).order_by(WarrantyClaim.created_at.desc()).limit(1001)
                rows = db.execute(query).all()
                return {"items": [{**self.claim(row), "asset_id": asset, "asset_name": names[asset]} for row,asset in rows[:1000]],
                        "truncated": limited or len(rows) > 1000}
            model = MaintenanceSchedule if kind == "maintenance" else ServiceRecord
            rows = db.scalars(select(model).where(model.owner_id == self.owner, model.asset_id.in_(ids))
                              .order_by(model.created_at.desc()).limit(1001)).all()
            values = [(self.schedule(row, today) if kind == "maintenance" else self.service(row)) for row in rows[:1000]]
            return {"items": [{**item, "asset_name": names[item["asset_id"]]} for item in values if not item.get("removed")],
                    "truncated": limited or len(rows) > 1000}

    def finances(self):
        with self.db() as db:
            assets = db.scalars(select(Asset).where(Asset.owner_id == self.owner, Asset.deleted_at.is_(None))
                                .order_by(Asset.id).limit(SEARCH_LIMIT + 1)).all()
            summary, category, monthly, repair_by_asset, lifecycle = {}, {}, {}, {}, {}
            category_counts = {}
            maintenance_monthly = {}
            def currency(code):
                return summary.setdefault(code, {key: Decimal(0) for key in ("purchase", "service", "repair", "sale")})
            for row in assets[:SEARCH_LIMIT]:
                lifecycle[row.status] = lifecycle.get(row.status, 0) + 1
                category_id = str(row.category_id or row.custom_category_id or "uncategorized")
                category_counts[category_id] = category_counts.get(category_id, 0) + 1
                if row.purchase_price is not None:
                    currency(row.currency)["purchase"] += row.purchase_price
                    key = f"{row.category_id or row.custom_category_id or 'uncategorized'}:{row.currency}"
                    category[key] = category.get(key, Decimal(0)) + row.purchase_price
                sale = self.open(row, "asset_details", row.details_ciphertext, {}).get("sale")
                if sale:
                    currency(sale["currency"])["sale"] += Decimal(sale["price"])
            rows = db.scalars(select(ServiceRecord).where(ServiceRecord.owner_id == self.owner,
                ServiceRecord.asset_id.in_([asset.id for asset in assets[:SEARCH_LIMIT]])).order_by(ServiceRecord.id).limit(6001)).all()
            for record in rows[:6000]:
                details = self.service(record)
                if details.get("removed") or record.expense_amount is None:
                    continue
                totals = currency(record.currency)
                totals["service"] += record.expense_amount
                if details.get("kind") in {"repair", "component", "battery"}:
                    totals["repair"] += record.expense_amount
                    key = f"{record.asset_id}:{record.currency}"
                    repair_by_asset[key] = repair_by_asset.get(key, Decimal(0)) + record.expense_amount
                key = f"{record.serviced_on:%Y-%m}:{record.currency}"
                monthly[key] = monthly.get(key, Decimal(0)) + record.expense_amount
                if details.get("kind") in {"routine", "preventive", "inspection", "cleaning", "software"}:
                    maintenance_monthly[key] = maintenance_monthly.get(key, Decimal(0)) + record.expense_amount
            for totals in summary.values():
                totals["ownership"] = totals["purchase"] + totals["service"]
                totals["net"] = totals["ownership"] - totals["sale"]
            return {"currencies": {code: {k: str(v) for k,v in totals.items()} for code,totals in summary.items()},
                    "purchase_by_category": {k: str(v) for k,v in category.items()},
                    "category_counts": category_counts,
                    "maintenance_by_month": {k: str(v) for k,v in maintenance_monthly.items()},
                    "service_by_month": {k: str(v) for k,v in monthly.items()}, "lifecycle": lifecycle,
                    "repair_by_asset": {k: str(v) for k,v in repair_by_asset.items()},
                    "truncated": len(assets) > SEARCH_LIMIT or len(rows) > 6000}

