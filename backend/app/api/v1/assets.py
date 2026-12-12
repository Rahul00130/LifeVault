"""Authenticated asset and lifecycle endpoints."""
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.v1.auth import csrf_guard, ip, runtime
from app.api.v1.vault import PRIVATE, services
from app.schemas.assets import (
    AssetCreate, AssetInput, AssetUpdate, ClaimInput, Depreciation, Input, LinkInput,
    Name, OcrSource, ScheduleAction, ScheduleInput, ServiceInput, Transition, WarrantyInput,
)
from app.services.assets import Assets, estimate

router = APIRouter(prefix="/api/v1/assets", tags=["Assets and product lifecycle"], dependencies=[Depends(csrf_guard)])


class CategoryInput(Input):
    label: Name


class FavouriteInput(Input):
    favourite: bool


def workspace(response: Response, context=Depends(services)):
    response.headers.update(PRIVATE)
    return Assets(*context)


def mutation(request: Request, result=Depends(workspace), rt=Depends(runtime)):
    rt.limits.consume("asset_" + request.scope["route"].name, ip(request), str(result.owner))
    return result


@router.get("/categories")
def categories(service=Depends(workspace)):
    return service.category_list()


@router.post("/categories", status_code=201)
def create_category(data: CategoryInput, service=Depends(mutation)):
    return service.category_create(data.label)


@router.post("/ocr-draft")
def draft(data: OcrSource, service=Depends(mutation)):
    return service.drafts(data)


@router.post("/duplicates")
def duplicates(data: AssetInput, service=Depends(mutation)):
    return service.duplicates(data)


@router.get("/reports/{kind}")
def dashboard(kind: Literal["warranties", "claims", "services", "maintenance", "finances"], service=Depends(workspace)):
    return service.finances() if kind == "finances" else service.dashboards(kind)


@router.get("")
def listing(search: str = Query("", max_length=160), category: UUID | None = None,
            state: str = Query("", max_length=32), condition: str = Query("", max_length=24),
            brand: str = Query("", max_length=160), location: str = Query("", max_length=160),
            offset: int = Query(0, ge=0, le=300),
            sort: Literal["newest", "oldest", "price", "recent"] = "newest",
            before: date | None = None, after: date | None = None,
            minimum: Decimal | None = Query(None, ge=0, le=999999999999999),
            maximum: Decimal | None = Query(None, ge=0, le=999999999999999),
            favourite: bool = False, coverage: str = Query("", max_length=24),
            service=Depends(workspace)):
    return service.listing(search, category, state, condition, brand, location, offset, sort, before, after, minimum, maximum, favourite, coverage)


@router.post("", status_code=201)
def create(data: AssetCreate, service=Depends(mutation)):
    return service.create(data)


@router.get("/{asset_id}")
def detail(asset_id: UUID, service=Depends(workspace)):
    return service.asset_detail(asset_id)


@router.put("/{asset_id}")
def update(asset_id: UUID, data: AssetUpdate, service=Depends(mutation)):
    return service.update(asset_id, data)


@router.post("/{asset_id}/lifecycle")
def transition(asset_id: UUID, data: Transition, service=Depends(mutation)):
    return service.transition(asset_id, data)


@router.post("/{asset_id}/viewed")
def viewed(asset_id: UUID, service=Depends(mutation)):
    return service.mark(asset_id)


@router.put("/{asset_id}/favourite")
def favourite(asset_id: UUID, data: FavouriteInput, service=Depends(mutation)):
    return service.mark(asset_id, favourite=data.favourite)


@router.post("/{asset_id}/documents", status_code=201)
def link(asset_id: UUID, data: LinkInput, service=Depends(mutation)):
    return service.document_change(asset_id, data)


@router.delete("/{asset_id}/documents/{link_id}")
def unlink(asset_id: UUID, link_id: UUID, service=Depends(mutation)):
    return service.document_change(asset_id, link_id=link_id)


@router.post("/{asset_id}/warranties", status_code=201)
def warranty(asset_id: UUID, data: WarrantyInput, service=Depends(mutation)):
    return service.warranty_change(asset_id, data)


@router.put("/{asset_id}/warranties/{identifier}")
def update_warranty(asset_id: UUID, identifier: UUID, data: WarrantyInput, service=Depends(mutation)):
    return service.warranty_change(asset_id, data, identifier)


@router.delete("/{asset_id}/warranties/{identifier}")
def delete_warranty(asset_id: UUID, identifier: UUID, service=Depends(mutation)):
    return service.warranty_change(asset_id, identifier=identifier)


@router.post("/{asset_id}/warranties/{warranty_id}/claims", status_code=201)
def claim(asset_id: UUID, warranty_id: UUID, data: ClaimInput, service=Depends(mutation)):
    return service.claim_change(asset_id, warranty_id, data)


@router.put("/{asset_id}/warranties/{warranty_id}/claims/{identifier}")
def update_claim(asset_id: UUID, warranty_id: UUID, identifier: UUID, data: ClaimInput, service=Depends(mutation)):
    return service.claim_change(asset_id, warranty_id, data, identifier)


@router.post("/{asset_id}/services", status_code=201)
def record_service(asset_id: UUID, data: ServiceInput, service=Depends(mutation)):
    return service.service_change(asset_id, data)


@router.put("/{asset_id}/services/{identifier}")
def update_service(asset_id: UUID, identifier: UUID, data: ServiceInput, service=Depends(mutation)):
    return service.service_change(asset_id, data, identifier)


@router.delete("/{asset_id}/services/{identifier}")
def delete_service(asset_id: UUID, identifier: UUID, service=Depends(mutation)):
    return service.service_change(asset_id, identifier=identifier)


@router.post("/{asset_id}/maintenance", status_code=201)
def schedule(asset_id: UUID, data: ScheduleInput, service=Depends(mutation)):
    return service.schedule_create(asset_id, data)


@router.post("/{asset_id}/maintenance/{identifier}/action")
def schedule_action(asset_id: UUID, identifier: UUID, data: ScheduleAction, service=Depends(mutation)):
    return service.schedule_action(asset_id, identifier, data)


@router.post("/{asset_id}/depreciation")
def depreciation(asset_id: UUID, data: Depreciation, service=Depends(mutation)):
    details = service.asset_detail(asset_id)
    basis = Decimal(details["purchase_price"]) if details["purchase_price"] is not None else None
    return {"estimated": str(estimate(basis, data)), "currency": details["currency"], "assumptions": data.model_dump(mode="json")}


@router.get("/{asset_id}/reminder-candidates")
def reminder_candidates(asset_id: UUID, service=Depends(workspace)):
    return service.reminder_candidates(asset_id)
