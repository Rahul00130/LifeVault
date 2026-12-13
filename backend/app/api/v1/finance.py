"""Private, owner-scoped finance operations."""
from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.v1.auth import csrf_guard, ip, runtime
from app.api.v1.vault import PRIVATE, services
from app.schemas import finance as form
from app.services.finance.deadlines import DeadlineInput, FinanceWorkspace
from app.services.finance.subscription_insights import subscription_insights

Kind = Literal["bills", "subscriptions", "insurance", "expenses", "claims", "budgets"]
Payable = Literal["bills", "subscriptions"]
router = APIRouter(prefix="/api/v1/finance", tags=["Personal finance"], dependencies=[Depends(csrf_guard)])


def workspace(response: Response, context=Depends(services)):
    response.headers.update(PRIVATE)
    return FinanceWorkspace(*context)


def mutation(request: Request, service=Depends(workspace), rt=Depends(runtime)):
    rt.limits.consume("finance_" + request.scope["route"].name, ip(request), str(service.owner))
    return service


@router.get("/catalog")
def catalog(service=Depends(workspace)):
    return service.catalogs()


@router.get("/subscription-insights")
def insights(selected: Annotated[list[UUID] | None, Query(max_length=100)] = None,
             horizon: Annotated[int, Query(ge=1, le=365)] = 30, service=Depends(workspace)):
    return subscription_insights(service, set(selected or []), horizon)


@router.get("/deadlines")
def deadlines(service=Depends(workspace)):
    return service.deadlines()


@router.post("/deadlines", status_code=201)
def create_deadline(data: DeadlineInput, service=Depends(mutation)):
    return service.save_deadline(data)


@router.get("/deadlines/{identifier}")
def deadline(identifier: UUID, service=Depends(workspace)):
    return service.deadlines(identifier)


@router.put("/deadlines/{identifier}")
def update_deadline(identifier: UUID, data: DeadlineInput, service=Depends(mutation)):
    return service.save_deadline(data, identifier, data.revision)


@router.delete("/deadlines/{identifier}")
def delete_deadline(identifier: UUID, revision: Annotated[int, Query(ge=1)], service=Depends(mutation)):
    return service.save_deadline(None, identifier, revision, delete=True)


@router.get("/reports")
def report(start: date, end: date, service=Depends(workspace)):
    return service.report(start, end)


@router.get("/calendar")
def calendar(start: date, end: date, service=Depends(workspace)):
    return service.calendar(start, end)


@router.get("/reminder-candidates")
def reminder_candidates(start: date, end: date, service=Depends(workspace)):
    return service.reminder_candidates(start, end)


@router.get("/export")
def export(start: date, end: date, service=Depends(workspace)):
    return Response(service.export(start, end), media_type="text/csv", headers={
        **PRIVATE, "Content-Disposition": 'attachment; filename="lifevault-expenses.csv"',
    })


@router.post("/ocr-draft")
def draft(data: form.DraftInput, service=Depends(mutation)):
    return service.draft(data.job_id, data.kind)


@router.post("/matches")
def matches(data: form.MatchInput, service=Depends(mutation)):
    return service.matches(data)


@router.post("/bills/{identifier}/recurrence")
def recurrence(identifier: UUID, data: form.RecurrenceAction, service=Depends(mutation)):
    return service.recurrence(identifier, data)


@router.post("/{kind}/{identifier}/payments", status_code=201)
def payment(kind: Payable, identifier: UUID, data: form.PaymentInput, service=Depends(mutation)):
    return service.payment(kind, identifier, data)


@router.post("/{kind}/{identifier}/payments/{payment_id}/void")
def void_payment(kind: Payable, identifier: UUID, payment_id: UUID, service=Depends(mutation)):
    return service.void_payment(kind, identifier, payment_id)


@router.post("/expenses/{identifier}/adjustments", status_code=201)
def adjustment(identifier: UUID, data: form.AdjustmentInput, service=Depends(mutation)):
    return service.adjustment(identifier, data)


@router.post("/insurance/{identifier}/renewals", status_code=201)
def renewal(identifier: UUID, data: form.RenewalInput, service=Depends(mutation)):
    return service.renewal(identifier, data)


@router.post("/insurance/{identifier}/renewals/{renewal_id}/payment", status_code=201)
def renewal_payment(identifier: UUID, renewal_id: UUID, data: form.PaymentInput, service=Depends(mutation)):
    return service.renewal_payment(identifier, renewal_id, data)


@router.get("/{kind}")
def listing(kind: Kind, search: Annotated[str, Query(max_length=160)] = "",
            currency: Annotated[str, Query(pattern="^([A-Z]{3})?$")] = "",
            status: Annotated[str, Query(max_length=32)] = "", archived: bool = False,
            offset: Annotated[int, Query(ge=0, le=250)] = 0,
            sort: Literal["newest", "oldest", "title"] = "newest", service=Depends(workspace)):
    return service.listing(kind, search, currency, status, archived, offset, sort)


@router.get("/{kind}/{identifier}")
def item(kind: Kind, identifier: UUID, service=Depends(workspace)):
    return service.get(kind, identifier)


@router.post("/{kind}/{identifier}/archive")
def archive(kind: Kind, identifier: UUID, data: form.Revision, service=Depends(mutation)):
    return service.archive(kind, identifier, data.revision)


def register(kind, schema):
    def create(data: schema, job_id: UUID | None = None, service=Depends(mutation)):
        return service.save_record(kind, data, job_id=job_id)

    def update(identifier: UUID, data: schema, service=Depends(mutation)):
        return service.save_record(kind, data, identifier)

    router.add_api_route(f"/{kind}", create, methods=["POST"], name=f"create_{kind}", status_code=201)
    router.add_api_route(f"/{kind}/{{identifier}}", update, methods=["PUT"], name=f"update_{kind}")


for record_kind, record_schema in {
    "bills": form.BillInput, "subscriptions": form.SubscriptionInput, "insurance": form.PolicyInput,
    "expenses": form.ExpenseInput, "claims": form.ClaimInput, "budgets": form.BudgetInput,
}.items():
    register(record_kind, record_schema)
