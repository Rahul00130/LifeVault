"""Owner-scoped command centre read models and encrypted layout preferences."""
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from re import fullmatch
from typing import Literal
from uuid import uuid5
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import Field, field_validator
from sqlalchemy import case, func, select

from app.api.v1.auth import csrf_guard, ip, runtime
from app.api.v1.vault import PRIVATE, services
from app.models.assets import Asset, InsurancePolicy, MaintenanceSchedule
from app.models.documents import Document
from app.models.finance import Bill, BillPayment, Expense, ExpenseCategory, InsuranceClaim, Subscription
from app.models.identity import RecoveryCode, User, UserProfile, UserSession
from app.models.operations import AuditLog
from app.models.reminders import NotificationPreference
from app.schemas.assets import Input
from app.services.assets import Assets
from app.services.auth.store import AuthError
from app.services.documents.activation import upload_status
from app.services.encryption.recovery import recovery_verified
from app.services.finance.deadlines import FinanceWorkspace
from app.services.finance.subscription_insights import subscription_insights
from app.services.reminders.delivery import Delivery

router = APIRouter(prefix="/api/v1/dashboard", tags=["Dashboard"], dependencies=[Depends(csrf_guard)])
Widget = Literal["documents","assets","insurance","finance","agenda","notifications","activity","organization"]
WIDGETS = ["documents","assets","insurance","finance","agenda","notifications","activity","organization"]
MARKER = "dashboard_layout_v1"
INSIGHTS_MARKER = "dashboard_insights_v1"


class Layout(Input):
    order: list[Widget] = Field(default_factory=lambda:WIDGETS.copy(),min_length=8,max_length=8)
    hidden: list[Widget] = Field(default_factory=list,max_length=8)
    density: Literal["compact","comfortable"] = "comfortable"
    period: Literal["week","month","year"] = "month"
    currency: str = Field("",pattern="^([A-Z]{3})?$")
    sizes: dict[Widget,Literal["standard","wide"]] = Field(default_factory=dict,max_length=8)

    @field_validator("order","hidden")
    @classmethod
    def unique(cls, values):
        if len(set(values)) != len(values):
            raise ValueError("Widget names must be unique")
        return values


def workspace(response: Response, context=Depends(services)):
    response.headers.update(PRIVATE)
    return context


class InsightState(Input):
    dismissed: bool


def dismissed_insights(service, row):
    if row is None or row.owner_id != service.owner:
        return []
    return service.unseal(row, INSIGHTS_MARKER, row.settings_ciphertext)["dismissed"]


@router.get("/insights")
def insights(context=Depends(workspace)):
    service = Delivery(*context)
    with service.db() as db:
        return {"dismissed": dismissed_insights(service, db.get(
            NotificationPreference, uuid5(service.owner, INSIGHTS_MARKER),
        ))}


@router.put("/insights/{key}")
def update_insight(
    data: InsightState, request: Request,
    key: str, context=Depends(workspace), rt=Depends(runtime),
):
    if not fullmatch(r"(document|warranty|deadline|asset|coverage):[0-9a-f-]{36}:\d{4}-\d{2}-\d{2}", key):
        raise AuthError(422, "dashboard_invalid_insight")
    service = Delivery(*context)
    rt.limits.consume("dashboard_save_layout", ip(request), str(service.owner))
    identifier = uuid5(service.owner, INSIGHTS_MARKER)
    with service.db.begin() as db:
        service.lock(db)
        row = db.get(NotificationPreference, identifier)
        if row is not None and row.owner_id != service.owner:
            raise AuthError(404, "dashboard_insights_unavailable")
        dismissed = [item for item in dismissed_insights(service, row) if item != key]
        if data.dismissed:
            dismissed = [*dismissed, key][-250:]
        result = {"dismissed": dismissed}
        if row is None:
            row = NotificationPreference(id=identifier, owner_id=service.owner,
                channel_id=service.channel_id(db, "in_app"), notification_type=INSIGHTS_MARKER, enabled=True)
            db.add(row)
        row.settings_ciphertext = service.seal(identifier, INSIGHTS_MARKER, result)
    return result


def local_date(service,db):
    zone=db.scalar(select(UserProfile.timezone).where(UserProfile.owner_id==service.owner)) or "UTC"
    local=datetime.now(ZoneInfo(zone))
    return local,zone


@router.get("/summary")
def summary(context=Depends(workspace)):
    actor,vault=context
    service=Delivery(actor,vault)
    with service.db() as db:
        account, zone, has_recovery, asset_count, active_sessions = db.execute(
            select(
                User.email_verified_at,
                select(UserProfile.timezone).where(UserProfile.owner_id==service.owner).scalar_subquery(),
                select(RecoveryCode.user_id).where(RecoveryCode.user_id==service.owner,
                    RecoveryCode.consumed_at.is_(None),RecoveryCode.revoked_at.is_(None)).exists(),
                select(func.count()).select_from(Asset).where(
                    Asset.owner_id==service.owner,Asset.deleted_at.is_(None)).scalar_subquery(),
                select(func.count()).select_from(UserSession).where(
                    UserSession.user_id==service.owner,UserSession.revoked_at.is_(None),
                    UserSession.expires_at>func.now()).scalar_subquery(),
            ).where(User.id==service.owner)
        ).one()
        zone = zone or "UTC"
        today = datetime.now(ZoneInfo(zone))
        policies=db.scalar(select(func.count()).select_from(InsurancePolicy).where(InsurancePolicy.owner_id==service.owner,
            InsurancePolicy.deleted_at.is_(None),InsurancePolicy.status=="active",InsurancePolicy.starts_on<=today.date(),
            (InsurancePolicy.expires_on.is_(None)|(InsurancePolicy.expires_on>=today.date()))))
    uploads=upload_status(vault.settings,vault.keys)
    receipt_verified=(recovery_verified(vault.keys) if uploads=="synthetic_ready"
                      else uploads in {"scanner_unavailable","temporarily_unavailable","ready"})
    return {"date":today.date(),"hour":today.hour,"timezone":zone,"active_assets":asset_count,"active_policies":policies,
            "verified":account is not None,"active_sessions":active_sessions,"recovery_codes_available":has_recovery,
            "upload_status":uploads,"key_recovery_verified":receipt_verified,
            "live_ocr_enabled":vault.settings.ocr_live_processing}


@router.get("/documents")
def documents(context=Depends(workspace)):
    actor,vault=context
    stats=vault.statistics(actor)
    service=FinanceWorkspace(actor,vault)
    with service.db() as db:
        today,_=local_date(service,db)
        base=(Document.owner_id==service.owner,Document.deleted_at.is_(None),Document.status=="available")
        recent=db.scalars(select(Document).where(*base).order_by(Document.created_at.desc(),Document.id).limit(5))
        expiry=db.scalars(select(Document).where(*base,Document.expires_on.between(today.date(),today.date()+timedelta(days=30)))
                          .order_by(Document.expires_on,Document.id).limit(12))
        def view(row):
            return {"id":row.id,"title":vault.decode(actor,row.id,"title",row.title_ciphertext),"expires_on":row.expires_on}
        return {**stats,"recent":[view(row) for row in recent],"expiry":[view(row) for row in expiry]}


@router.get("/assets")
def assets(context=Depends(workspace)):
    service=Assets(*context)
    warranties=service.dashboards("warranties")
    maintenance=service.dashboards("maintenance")
    scope = (Asset.owner_id == service.owner, Asset.deleted_at.is_(None), Asset.status != "archived")
    category = func.coalesce(Asset.custom_category_id, Asset.category_id)
    with service.db() as db:
        counts = db.execute(select(category, func.count()).where(*scope).group_by(category)).all()
        purchases = db.execute(select(Asset.currency, func.sum(Asset.purchase_price)).where(
            *scope, Asset.purchase_price.is_not(None),
        ).group_by(Asset.currency)).all()
    labels = {row["id"]: row["label"] for row in service.category_list()} if counts else {}
    return {"warranties": warranties, "maintenance": maintenance,
            "finances": {"currencies": {code: {"purchase": str(amount)} for code, amount in purchases}},
            "categories": [{"id": identifier, "label": labels.get(identifier, "Uncategorized" if identifier is None
                            else "Unlisted category"), "count": count} for identifier, count in counts]}


@router.get("/finance")
def finance(start:date,end:date,context=Depends(workspace)):
    service=FinanceWorkspace(*context)
    report=service.report(start,end)
    with service.db() as db:
        amounts=db.execute(select(Expense.currency,
            func.sum(case((Expense.kind=="expense",Expense.amount),else_=0)),
            func.sum(case((Expense.kind!="expense",Expense.amount),else_=0)),
            func.sum(case(((Expense.kind=="expense") & Expense.renewal_id.is_not(None),Expense.amount),else_=0)),
            func.sum(case(((Expense.kind=="expense") & (Expense.asset_id.is_not(None)|Expense.service_id.is_not(None)),Expense.amount),else_=0)),
            func.sum(Expense.amount).filter(Expense.kind=="expense", Expense.subscription_payment_id.is_not(None)),
        ).where(*service.ledger_rows(start,end)).group_by(Expense.currency)).all()
        category_labels = dict(db.execute(select(ExpenseCategory.id, ExpenseCategory.label)).all())
        commitments = defaultdict(Decimal)
        paid = select(func.coalesce(func.sum(BillPayment.amount), 0)).where(
            BillPayment.owner_id == service.owner, BillPayment.bill_id == Bill.id,
            BillPayment.status == "completed",
        ).scalar_subquery()
        bills = select(Bill.currency, func.sum(func.greatest(Bill.amount-paid, 0))).where(
            Bill.owner_id == service.owner, Bill.deleted_at.is_(None),
            Bill.status.notin_(("cancelled", "draft")), Bill.due_on.between(start,end),
        ).group_by(Bill.currency)
        subscriptions = select(Subscription.currency, func.sum(Subscription.amount)).where(
            Subscription.owner_id == service.owner, Subscription.deleted_at.is_(None),
            Subscription.status == "active", Subscription.renewal_on.between(start,end),
        ).group_by(Subscription.currency)
        for currency, value in db.execute(bills.union_all(subscriptions)):
            commitments[currency] += value
        policies = db.scalars(select(InsurancePolicy).where(
            InsurancePolicy.owner_id == service.owner, InsurancePolicy.deleted_at.is_(None),
            InsurancePolicy.status == "active",
        ).order_by(InsurancePolicy.id).limit(251)).all()
        for policy in policies[:250]:
            info = service.details("insurance", policy)
            due = info.get("premium_due_on")
            if due and start.isoformat() <= due <= end.isoformat() and not info.get("paused"):
                commitments[policy.currency] += policy.premium
    return {**report,"cash":{code:{"gross":str(gross),"credits":str(credits),"premiums":str(premiums),
                                   "assets":str(asset),"subscriptions":str(subscription or 0)}
                             for code,gross,credits,premiums,asset,subscription in amounts},
            "category_labels": {str(key):value for key,value in category_labels.items()},
            "commitments": {code: str(value) for code,value in commitments.items() if value},
            "commitments_truncated": len(policies)>250,
            "subscriptions":subscription_insights(service,set(),30,include_items=False)}


@router.get("/agenda")
def agenda(start:date,end:date,context=Depends(workspace)):
    if end<start or (end-start).days>90:
        raise AuthError(422,"dashboard_invalid_period")
    reminders=Delivery(*context)
    finance=FinanceWorkspace(*context)
    commitments=finance.calendar(start,end,include_cash=False)
    for entry in commitments["entries"]:
        if entry["type"] == "claims":
            entry["link"] = "/app/insurance/claims"
    with finance.db() as db:
        pending_claims=db.scalar(select(func.count()).select_from(InsuranceClaim).where(
            InsuranceClaim.owner_id==finance.owner,
            InsuranceClaim.status.in_(("submitted","review","documents_requested")),
        ))
        premiums=db.execute(select(Expense.currency,func.sum(Expense.amount)).where(
            *finance.ledger_rows(start,end),Expense.kind=="expense",Expense.renewal_id.is_not(None),
        ).group_by(Expense.currency)).all()
    candidates,truncated=reminders.discover(start)
    for event in candidates:
        if event["source_module"] not in ("assets","documents") or not start.isoformat()<=event["due_on"]<=end.isoformat():
            continue
        module=event["source_module"]
        link="/app/assets/"+event["asset_id"] if module=="assets" and event.get("asset_id") else (
            "/app/vault/documents/"+event["record_id"] if module=="documents" else "/app/assets")
        commitments["entries"].append({"id":event["id"],"on":event["due_on"],"type":module,"event":event["kind"],
            "title":event["kind"].replace("_"," ").capitalize(),"status":"scheduled","link":link,"currency":"","amount":""})
    commitments["entries"].sort(key=lambda row: str(row["on"]))
    commitments["truncated"] |= truncated or len(commitments["entries"])>250
    commitments["entries"] = commitments["entries"][:250]
    return {"occurrences":reminders.schedule(start,end),"commitments":commitments,
            "insurance":{"pending_claims":pending_claims,
                         "period_premiums":{code:str(amount) for code,amount in premiums}}}


@router.get("/organization")
def organization(context=Depends(workspace)):
    service = Delivery(*context)
    factors, recommendations = [], []

    def factor(label, complete, total, link):
        if total:
            factors.append(dict(label=label, complete=complete, total=total, link=link))

    with service.db() as db:
        current, _ = local_date(service, db)
        today = current.date()
        assets = (Asset.owner_id == service.owner, Asset.deleted_at.is_(None), Asset.status != "archived")
        complete = Asset.manufacturer_ciphertext.is_not(None) & Asset.model_ciphertext.is_not(None)
        count, recorded = db.execute(select(func.count(), func.count().filter(complete)).select_from(Asset)
            .where(*assets, Asset.manufacturer_ciphertext.is_not(None) | Asset.model_ciphertext.is_not(None))).one()
        factor("Manufacturer and model", recorded, count, "/app/assets")
        incomplete = db.execute(select(Asset.id, Asset.manufacturer_ciphertext.is_(None)).where(*assets, ~complete,
            Asset.manufacturer_ciphertext.is_not(None) | Asset.model_ciphertext.is_not(None))
            .order_by(Asset.id).limit(8)).all()
        for identifier, missing_manufacturer in incomplete:
            recommendations.append(dict(id=f"asset:{uuid5(service.owner, f'{identifier}:{missing_manufacturer}')}:2000-01-01",
                title="Review asset information", reason="A recorded manufacturer or model is missing its counterpart.",
                link=f"/app/assets/{identifier}"))
        count, scheduled = db.execute(select(func.count(), func.count().filter(MaintenanceSchedule.next_due_at >= current))
            .select_from(MaintenanceSchedule).join(Asset, Asset.id == MaintenanceSchedule.asset_id)
            .where(*assets, MaintenanceSchedule.owner_id == service.owner, MaintenanceSchedule.active.is_(True))).one()
        factor("Current maintenance schedules", scheduled, count, "/app/maintenance")
        count, scheduled = db.execute(select(func.count(), func.count().filter(Subscription.renewal_on >= today))
            .select_from(Subscription).where(Subscription.owner_id == service.owner,
                Subscription.deleted_at.is_(None), Subscription.status == "active")).one()
        bill_count, bill_scheduled = db.execute(select(func.count(), func.count().filter(Bill.due_on >= today))
            .select_from(Bill).where(Bill.owner_id == service.owner, Bill.deleted_at.is_(None),
                Bill.recurrence_rule.is_not(None), Bill.status != "cancelled")).one()
        factor("Recurring obligations with current dates", scheduled + bill_scheduled,
               count + bill_count, "/app/finance")
        policy = service.preferences(db)
    candidates, truncated = service.discover(today)
    upcoming = [row for row in candidates if row["kind"] != "budget_threshold"
                and today.isoformat() <= row["due_on"] <= (today + timedelta(days=30)).isoformat()]
    with service.db() as db:
        rules = service.overrides(db, upcoming)
    configured_ids = set()
    for row in upcoming:
        override = rules.get(service.override_id(row))
        if row["source_module"] in policy.enabled_modules and (
            override is None or (override.enabled and override.offsets != [])
        ):
            configured_ids.add(row["id"])
    if not truncated:
        factor("Confirmed deadlines with configured reminders", len(configured_ids), len(upcoming), "/app/reminders")
    occurrences = service.schedule(today - timedelta(days=30), today)
    completed = sum(item["status"] == "completed" for item in occurrences["items"])
    overdue = sum(item["status"] == "overdue" for item in occurrences["items"])
    if not occurrences["truncated"]:
        factor("Resolved past reminder occurrences", completed, completed + overdue, "/app/reminders/calendar")
    actionable = {"bill_due", "bill_overdue", "maintenance_overdue", "insurance_renewal",
                  "subscription_trial_end", "budget_threshold"}
    for row in candidates:
        kind = row["kind"]
        if kind not in actionable:
            continue
        if row["due_on"] > (today + timedelta(days=30)).isoformat():
            continue
        module = "/app/finance" if row["source_module"] == "finance" else "/app/maintenance"
        recommendations.append(dict(id=f'deadline:{row["id"]}:{row["due_on"] if kind != "budget_threshold" else "2000-01-01"}',
            title=kind.replace("_", " ").capitalize(),
            reason="This recorded source condition is still eligible for a reminder.", link=module))
    for row in upcoming:
        if row["id"] not in configured_ids:
            recommendations.append(dict(id=f'coverage:{row["id"]}:{row["due_on"]}', title="Confirm reminder coverage",
                reason=f'{row["kind"].replace("_", " ").capitalize()} is due {row["due_on"]} with reminder coverage disabled.',
                link="/app/reminders"))
    return {"factors": factors, "insights": recommendations[:30], "truncated": truncated or len(recommendations)>30}


@router.get("/activity")
def activity(offset:int=Query(0,ge=0,le=500),module:str=Query("",max_length=30),context=Depends(workspace)):
    service=Delivery(*context)
    allowed=("document","asset","finance","reminder","account","auth","session","user")
    with service.db() as db:
        query=select(AuditLog).where(AuditLog.subject_id==service.owner,AuditLog.resource_kind.in_(allowed))
        if module:
            query=query.where(AuditLog.resource_kind==module)
        rows=db.scalars(query.order_by(AuditLog.created_at.desc(),AuditLog.id).offset(offset).limit(26)).all()
        return {"items":[{"id":r.id,"module":r.resource_kind,"event":r.event_code,"at":r.created_at,
                          "automated":r.actor_id is None} for r in rows[:25]],"more":len(rows)>25}


def layout_id(service):
    return uuid5(service.owner,MARKER)


@router.get("/layout")
def layout(context=Depends(workspace)):
    service=Delivery(*context)
    with service.db() as db:
        row=db.get(NotificationPreference,layout_id(service))
        return Layout.model_validate(service.unseal(row,MARKER,row.settings_ciphertext)) if row and row.owner_id==service.owner else Layout()


@router.put("/layout")
def save_layout(data:Layout,request:Request,context=Depends(workspace),rt=Depends(runtime)):
    service=Delivery(*context)
    rt.limits.consume("dashboard_save_layout",ip(request),str(service.owner))
    with service.db.begin() as db:
        service.lock(db)
        key=layout_id(service)
        row=db.get(NotificationPreference,key)
        if row is None:
            row=NotificationPreference(id=key,owner_id=service.owner,channel_id=service.channel_id(db,"in_app"),
                notification_type=MARKER,enabled=True)
            db.add(row)
        if row.owner_id!=service.owner:
            raise AuthError(404,"dashboard_layout_unavailable")
        row.settings_ciphertext=service.seal(key,MARKER,data.model_dump(mode="json"))
    return data
