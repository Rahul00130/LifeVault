"""Private universal search, analytics and bounded report endpoints."""
import csv
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
from typing import Literal
from uuid import UUID, uuid5

from fastapi import APIRouter, Depends, Request, Response
from pydantic import Field, model_validator
from sqlalchemy import case, func, select

from app.api.v1 import dashboard
from app.api.v1.auth import csrf_guard, ip, runtime
from app.api.v1.dashboard import workspace
from app.api.v1.vault import PRIVATE
from app.models.assets import InsurancePolicy
from app.models.finance import Expense, ExpenseCategory, InsuranceClaim
from app.models.reminders import NotificationPreference
from app.schemas.assets import Input
from app.services.assets import Assets
from app.services.auth.store import AuthError
from app.services.discovery import SearchRequest, search
from app.services.finance.base import csv_safe
from app.services.finance.deadlines import FinanceWorkspace
from app.services.finance.subscription_insights import subscription_insights
from app.services.reminders.delivery import Delivery
from app.services import report_files

router = APIRouter(prefix="/api/v1/discovery", tags=["Search and analytics"], dependencies=[Depends(csrf_guard)])
PREFERENCE = "discovery_workspace_v1"
Section = Literal["finance", "assets", "documents", "warranties", "insurance", "subscriptions", "reminders", "organization"]


class ReportInput(Input):
    section: Section = "finance"
    start: date
    end: date
    currency: str | None = Field(None, pattern=r"^[A-Z]{3}$")
    category_id: UUID | None = None
    upcoming_days: int = Field(default=30, ge=1, le=90)
    granularity: Literal[
        "daily", "weekly", "monthly", "quarterly", "yearly"
    ] = "monthly"
    title: str = Field("LifeVault analytics", min_length=1, max_length=100)
    format: Literal["csv", "xlsx", "pdf"] = "csv"

    @model_validator(mode="after")
    def bounded(self):
        if not 0 <= (self.end - self.start).days <= 366:
            raise ValueError("Choose a period of up to 367 calendar days")
        return self


class SavedSearch(Input):
    name: str = Field(min_length=1, max_length=80)
    search: SearchRequest


class Preference(Input):
    history_enabled: bool = False
    history: list[SearchRequest] = Field(default_factory=list, max_length=10)
    searches: list[SavedSearch] = Field(default_factory=list, max_length=20)
    reports: list[ReportInput] = Field(default_factory=list, max_length=20)


def preferences(service, row):
    if row is None:
        return Preference()
    if row.owner_id != service.owner:
        raise AuthError(404, "discovery_preference_unavailable")
    return Preference.model_validate(service.unseal(row, PREFERENCE, row.settings_ciphertext))


@router.get("/preferences")
def get_preferences(context=Depends(workspace)):
    service = Delivery(*context)
    with service.db() as db:
        return preferences(service, db.get(NotificationPreference, uuid5(service.owner, PREFERENCE)))


@router.put("/preferences")
def put_preferences(data: Preference, request: Request, context=Depends(workspace), rt=Depends(runtime)):
    service = Delivery(*context)
    rt.limits.consume("dashboard_save_layout", ip(request), str(service.owner))
    key = uuid5(service.owner, PREFERENCE)
    with service.db.begin() as db:
        service.lock(db)
        row = db.get(NotificationPreference, key)
        preferences(service, row)
        if row is None:
            row = NotificationPreference(id=key, owner_id=service.owner, channel_id=service.channel_id(db, "in_app"),
                                         notification_type=PREFERENCE, enabled=True)
            db.add(row)
        if not data.history_enabled:
            data.history = []
        row.settings_ciphertext = service.seal(key, PREFERENCE, data.model_dump(mode="json"))
    return data


@router.post("/search")
def execute_search(data: SearchRequest, request: Request, context=Depends(workspace), rt=Depends(runtime)):
    rt.limits.consume("discovery_search", ip(request), str(context[0].user_id))
    return search(context, data)


def _filter_currency_map(values: dict, currency: str | None) -> dict:
    if not currency:
        return values
    return {code: val for code, val in values.items() if code == currency}


def _category_filtered_finance(context, data: ReportInput, report: dict):
    service = FinanceWorkspace(*context)
    signed = case((Expense.kind == "expense", Expense.amount), else_=-Expense.amount)
    with service.db() as db:
        filters = list(service.ledger_rows(data.start, data.end))
        if data.category_id:
            filters.append(Expense.category_id == data.category_id)
        if data.currency:
            filters.append(Expense.currency == data.currency)
        groups = db.execute(
            select(Expense.currency, Expense.occurred_on, func.sum(signed))
            .where(*filters)
            .group_by(Expense.currency, Expense.occurred_on)
            .order_by(Expense.occurred_on, Expense.currency)
        ).all()
        amounts = db.execute(
            select(
                Expense.currency,
                func.sum(case((Expense.kind == "expense", Expense.amount), else_=0)),
                func.sum(case((Expense.kind != "expense", Expense.amount), else_=0)),
                func.sum(case(((Expense.kind == "expense") & Expense.renewal_id.is_not(None), Expense.amount), else_=0)),
                func.sum(case(((Expense.kind == "expense") & (Expense.asset_id.is_not(None) | Expense.service_id.is_not(None)), Expense.amount), else_=0)),
                func.sum(Expense.amount).filter(Expense.kind == "expense", Expense.subscription_payment_id.is_not(None)),
            )
            .where(*filters)
            .group_by(Expense.currency)
        ).all()
    actual = {}
    daily = []
    for code, on, value in groups:
        actual[code] = str(Decimal(actual.get(code, "0")) + value)
        daily.append({"currency": code, "on": on, "amount": str(value)})
    report = {
        **report,
        "actual": actual,
        "cash": {
            code: {
                "gross": str(gross),
                "credits": str(credits),
                "premiums": str(premiums),
                "assets": str(asset),
                "subscriptions": str(subscription or 0),
            }
            for code, gross, credits, premiums, asset, subscription in amounts
        },
        "daily": daily,
        "categories": [
            row for row in report["categories"]
            if (not data.category_id or str(row["category_id"]) == str(data.category_id))
            and (not data.currency or row["currency"] == data.currency)
        ],
        "budgets": [
            row for row in report["budgets"]
            if (not data.category_id or str(row.get("category_id")) == str(data.category_id))
            and (not data.currency or row["currency"] == data.currency)
        ],
    }
    return report



def period_start(day, granularity):
    if granularity == "daily":
        return day

    if granularity == "weekly":
        return day - timedelta(days=day.weekday())

    if granularity == "monthly":
        return day.replace(day=1)

    if granularity == "quarterly":
        month = ((day.month - 1) // 3) * 3 + 1
        return date(day.year, month, 1)

    return date(day.year, 1, 1)

def financial_timeseries(context, data: ReportInput):
    service = FinanceWorkspace(*context)

    with service.db() as db:
        filters = list(
            service.ledger_rows(data.start, data.end)
        )

        if data.category_id:
            filters.append(
                Expense.category_id == data.category_id
            )

        if data.currency:
            filters.append(
                Expense.currency == data.currency
            )

        rows = db.execute(
            select(
                Expense.currency,
                Expense.occurred_on,
                func.sum(
                    case(
                        (Expense.kind == "expense", Expense.amount),
                        else_=0,
                    )
                ),
                func.sum(
                    case(
                        (Expense.kind != "expense", Expense.amount),
                        else_=0,
                    )
                ),
                func.sum(
                    case(
                        (Expense.kind == "refund", Expense.amount),
                        else_=0,
                    )
                ),
                func.sum(
                    case(
                        (Expense.kind == "reimbursement", Expense.amount),
                        else_=0,
                    )
                ),
                func.count(),
            )
            .where(*filters)
            .group_by(
                Expense.currency,
                Expense.occurred_on,
            )
            .order_by(
                Expense.occurred_on,
                Expense.currency,
            )
        ).all()

    buckets = {}

    for currency, day, gross, credits, refunds, reimbursements, count in rows:
        period = period_start(day, data.granularity)
        key = (period, currency)

        if key not in buckets:
            buckets[key] = {
                "period": period.isoformat(),
                "currency": currency,
                "gross": Decimal(0),
                "credits": Decimal(0),
                "refunds": Decimal(0),
                "reimbursements": Decimal(0),
                "transactions": 0,
            }

        bucket = buckets[key]
        bucket["gross"] += gross or Decimal(0)
        bucket["credits"] += credits or Decimal(0)
        bucket["refunds"] += refunds or Decimal(0)
        bucket["reimbursements"] += reimbursements or Decimal(0)
        bucket["transactions"] += count

    items = []

    for key in sorted(buckets):
        bucket = buckets[key]

        items.append({
            **bucket,
            "gross": str(bucket["gross"]),
            "credits": str(bucket["credits"]),
            "refunds": str(bucket["refunds"]),
            "reimbursements": str(bucket["reimbursements"]),
            "other_credits": str(
                bucket["credits"]
                - bucket["refunds"]
                - bucket["reimbursements"]
            ),
            "net": str(
                bucket["gross"] - bucket["credits"]
            ),
        })

    return {
        "granularity": data.granularity,
        "start": data.start.isoformat(),
        "end": data.end.isoformat(),
        "currency": data.currency,
        "category_id": (
            str(data.category_id)
            if data.category_id else None
        ),
        "items": items,
        "empty_periods_omitted": True,
        "source": "canonical_cash_ledger",
    }

def metrics(context, data: ReportInput):
    if data.section == "finance":
        report = dashboard.finance(data.start, data.end, context)
        if data.category_id:
            report = _category_filtered_finance(context, data, report)

            # These metrics do not have an equivalent expense-category
            # allocation. Do not present global values as filtered totals.
            report["outstanding_bills"] = {}
            report["commitments"] = {}
            report["subscription_monthly_estimate"] = {}

            report["subscriptions"] = {
                **report["subscriptions"],
                "currencies": {},
                "categories": {},
            }

        elif data.currency:
            report = {
                **report,
                "actual": _filter_currency_map(report["actual"], data.currency),
                "cash": _filter_currency_map(report["cash"], data.currency),
                "outstanding_bills": _filter_currency_map(report["outstanding_bills"], data.currency),
                "commitments": _filter_currency_map(report["commitments"], data.currency),
                "subscription_monthly_estimate": _filter_currency_map(report["subscription_monthly_estimate"], data.currency),
                "daily": [row for row in report["daily"] if row["currency"] == data.currency],
                "categories": [row for row in report["categories"] if row["currency"] == data.currency],
                "budgets": [row for row in report["budgets"] if row["currency"] == data.currency],
                "subscriptions": {
                    **report["subscriptions"],
                    "currencies": _filter_currency_map(report["subscriptions"]["currencies"], data.currency),
                },
            }
        report["timeseries"] = financial_timeseries(
            context, data
        )

        report["metric_scope"] = {
            "kind": "mixed_period_and_snapshot",
            "start": data.start.isoformat(),
            "end": data.end.isoformat(),
            "currency": data.currency,
            "category_id": str(data.category_id) if data.category_id else None,
            "period_metrics": [
                "actual",
                "cash",
                "daily",
                "timeseries",
                "categories",
                "budgets",
            ],
            "unavailable_under_category_filter": [
                "outstanding_bills",
                "commitments",
                "subscription_monthly_estimate",
                "subscriptions",
            ] if data.category_id else [],
        }
        return report
    if data.section == "assets":
        assets = Assets(*context)
        report = assets.finances()
        labels = {str(row["id"]): row["label"] for row in assets.category_list()}
        report["category_labels"] = labels
        if data.currency:
            report["currencies"] = _filter_currency_map(report["currencies"], data.currency)
        return report
    if data.section == "documents":
        actor, vault = context
        return vault.statistics(actor)
    if data.section == "warranties":
        assets = Assets(*context)
        report = assets.dashboards("warranties")
        labels = {str(row["id"]): row["label"] for row in assets.category_list()}
        return {
            "counts": report["counts"],
            "categories": {labels.get(key, "Uncategorized" if not key else key): count for key, count in report["categories"].items()},
            "providers": report["providers"],
            "without_warranty": report["without_warranty"],
            "total": report["total"],
            "truncated": report["truncated"],
        }
    if data.section == "insurance":
        report = dashboard.finance(data.start, data.end, context)
        service = FinanceWorkspace(*context)
        with service.db() as db:
            pending_claims = db.scalar(select(func.count()).select_from(InsuranceClaim).where(
                InsuranceClaim.owner_id == service.owner,
                InsuranceClaim.status.in_(("submitted", "review", "documents_requested")),
            ))
            upcoming_renewals = db.scalar(select(func.count()).select_from(InsurancePolicy).where(
                InsurancePolicy.owner_id == service.owner,
                InsurancePolicy.deleted_at.is_(None),
                InsurancePolicy.renewal_on.between(data.start, data.end),
            ))
        premiums = {code: row["premiums"] for code, row in report["cash"].items() if not data.currency or code == data.currency}
        return {
            "active_policies": report["active_policies"],
            "pending_claims": pending_claims,
            "upcoming_renewals": upcoming_renewals,
            "recorded_premiums": premiums,
        }
    if data.section == "subscriptions":
        report = subscription_insights(
            FinanceWorkspace(*context),
            set(),
            data.upcoming_days,
            include_items=False,
        )
        if data.currency:
            report["currencies"] = _filter_currency_map(report["currencies"], data.currency)
        return report
    if data.section == "reminders":
        return Delivery(*context).statistics()
    return dashboard.organization(context)


@router.get("/categories")
def analytics_categories(context=Depends(workspace)):
    service = FinanceWorkspace(*context)
    with service.db() as db:
        return [{"id": row.id, "label": row.label, "code": row.code}
                for row in db.scalars(select(ExpenseCategory).order_by(ExpenseCategory.label))]


@router.post("/analytics")
def analytics(
    data: ReportInput,
    request: Request,
    context=Depends(workspace),
    rt=Depends(runtime),
):
    rt.limits.consume(
        "discovery_search",
        ip(request),
        str(context[0].user_id),
    )
    result = metrics(context, data)

    if "metric_scope" not in result:
        result["metric_scope"] = {
            "kind": (
                "mixed_period_and_snapshot"
                if data.section == "insurance"
                else "current_snapshot"
            ),
            "start": data.start.isoformat(),
            "end": data.end.isoformat(),
            "historical_snapshot_available": False,
        }

    return result


@router.post("/comparison")
def comparison(
    data: ReportInput,
    request: Request,
    context=Depends(workspace),
    rt=Depends(runtime),
):
    rt.limits.consume(
        "discovery_search",
        ip(request),
        str(context[0].user_id),
    )

    if data.section != "finance" or data.start.toordinal() <= (data.end - data.start).days + 1:
        raise AuthError(422, "analytics_invalid_comparison")
    width = data.end.toordinal() - data.start.toordinal() + 1
    prev_start = date.fromordinal(data.start.toordinal() - width)
    prev_end = date.fromordinal(data.start.toordinal() - 1)
    service = FinanceWorkspace(*context)
    if data.category_id:
        signed = case((Expense.kind == "expense", Expense.amount), else_=-Expense.amount)
        def by_cat(start, end):
            with service.db() as db:
                rows = db.execute(
                    select(Expense.currency, func.sum(signed))
                    .where(*service.ledger_rows(start, end), Expense.category_id == data.category_id)
                    .group_by(Expense.currency)
                ).all()
                return {code: str(val) for code, val in rows}
        before = {"start": prev_start, "end": prev_end, "actual": by_cat(prev_start, prev_end)}
        current = {"start": data.start, "end": data.end, "actual": by_cat(data.start, data.end)}
    else:
        before = service.report(prev_start, prev_end)
        current = service.report(data.start, data.end)
    rows = []
    for code in sorted(set(before["actual"]) | set(current["actual"])):
        if data.currency and code != data.currency:
            continue
        old = Decimal(before["actual"][code]) if code in before["actual"] else None
        new = Decimal(current["actual"][code]) if code in current["actual"] else None
        delta = (new or Decimal(0)) - (old or Decimal(0)) if (old is not None or new is not None) else None
        percent = delta * 100 / abs(old) if old and delta is not None else None
        rows.append({"currency": code, "previous": old, "current": new, "difference": delta, "percent": percent})
    return {
        "current_start": data.start,
        "current_end": data.end,
        "previous_start": before["start"],
        "previous_end": before["end"],
        "items": rows,
    }


@router.post("/report")
def report(data: ReportInput, request: Request, context=Depends(workspace), rt=Depends(runtime)):
    rt.limits.consume("discovery_report", ip(request), str(context[0].user_id))
    result = metrics(context, data)
    rows = []
    if data.section == "finance":
        for name in ("actual", "outstanding_bills", "commitments", "subscription_monthly_estimate"):
            for code, amount in result[name].items():
                if not data.currency or data.currency == code:
                    rows.append((name, code, Decimal(amount)))
        for code, cash in result["cash"].items():
            if not data.currency or data.currency == code:
                for field in ("gross", "credits", "premiums", "assets", "subscriptions"):
                    rows.append((f"cash/{field}", code, Decimal(cash[field])))
        for row in result["categories"]:
            if not data.currency or data.currency == row["currency"]:
                label = result["category_labels"].get(str(row["category_id"]), "Other")
                rows.append((f"category/{label}", row["currency"], Decimal(row["amount"])))
        for budget in result["budgets"]:
            if not data.currency or data.currency == budget["currency"]:
                rows.append((f"budget/{budget['title']}/spent", budget["currency"], Decimal(budget["spent"])))
                rows.append((f"budget/{budget['title']}/remaining", budget["currency"], Decimal(budget["remaining"])))
        rows.append((
            "scope/aggregation",
            "",
            data.granularity,
        ))
        rows.append((
            "scope/empty_periods",
            "",
            "Periods without transactions are omitted",
        ))

        if data.category_id:
            rows.append((
                "scope/category_allocation",
                "",
                "Commitments and subscription estimates unavailable for category filter",
            ))

        for item in result["timeseries"]["items"]:
            for field in (
                "gross",
                "refunds",
                "reimbursements",
                "other_credits",
                "credits",
                "net",
            ):
                rows.append((
                    f"trend/{item['period']}/{field}",
                    item["currency"],
                    Decimal(item[field]),
                ))

            rows.append((
                f"trend/{item['period']}/transactions",
                item["currency"],
                item["transactions"],
            ))

    elif data.section == "insurance":
        rows.append(("active_policies", "", result["active_policies"]))
        rows.append(("pending_claims", "", result["pending_claims"]))
        rows.append(("upcoming_renewals", "", result["upcoming_renewals"]))
        for code, amount in result["recorded_premiums"].items():
            if not data.currency or data.currency == code:
                rows.append(("recorded_premiums", code, Decimal(amount)))
    elif data.section == "warranties":
        rows.append(("total", "", result["total"]))
        rows.append(("without_warranty", "", result["without_warranty"]))
        rows.append(("truncated", "", result["truncated"]))
        for field in ("counts", "categories", "providers"):
            for key, value in result[field].items():
                rows.append((f"{field}/{key}", "", value))
    elif data.section == "subscriptions":
        rows.append(("active_count", "", result["active_count"]))
        rows.append(("upcoming_days", "", result["upcoming_days"]))
        for code, values in result["currencies"].items():
            if not data.currency or data.currency == code:
                for metric, amount in values.items():
                    rows.append((metric, code, Decimal(amount)))
        for cat, currencies in result["categories"].items():
            for code, amount in currencies.items():
                if not data.currency or data.currency == code:
                    rows.append((f"category/{cat}", code, Decimal(amount)))
    else:
        rows = [(key, "", value) for key, value in result.items() if isinstance(value, (int, bool, str))]
        for field, values in result.items():
            if isinstance(values, dict):
                rows.extend((f"{field}/{key}", "", value) for key, value in values.items()
                            if isinstance(value, (str, int, bool)))
        if data.section == "assets":
            labels = result.get("category_labels", {})
            for key, value in result.get("category_counts", {}).items():
                rows.append((f"category_count/{labels.get(key, key)}", "", value))
            for code, values in result["currencies"].items():
                if not data.currency or data.currency == code:
                    for metric, amount in values.items():
                        rows.append((metric, code, Decimal(amount)))
        if data.section == "documents":
            rows.extend((f"category/{item['name']}", "", item["count"]) for item in result["categories"])
        if data.section == "organization":
            rows.extend((item["label"], "", f"{item['complete']}/{item['total']}") for item in result["factors"])
            rows.extend((f"insight/{item['title']}", "", item["reason"]) for item in result["insights"])
    if len(rows) > 500:
        raise AuthError(422, "discovery_report_too_large")
    columns = ["Report", "Section", "Start", "End", "Metric", "Currency", "Value"]
    tabular = [[data.title, data.section, data.start, data.end, name, code, value] for name, code, value in rows]
    headers = {**PRIVATE, "Content-Disposition": f'attachment; filename="lifevault-analytics-{data.section}.{data.format}"'}
    if data.format == "pdf":
        try:
            content = report_files.pdf(
                data.title, data.section, data.start, data.end, rows
            )
        except report_files.ReportTooLarge:
            raise AuthError(422, "discovery_report_too_large")
        return Response(
            content,
            media_type="application/pdf",
            headers=headers,
        )
    if data.format == "xlsx":
        return Response(report_files.workbook([columns, *tabular]),
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers=headers)
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(columns)
    writer.writerows([value if isinstance(value, (Decimal, int)) and not isinstance(value, bool) else csv_safe(value) for value in row]
                     for row in tabular)
    return Response(output.getvalue(), media_type="text/csv", headers=headers)
