from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from app.api.v1.auth import csrf_guard, current, runtime
from app.core.readiness import check_services
from app.schemas.admin import Overview, StatusChange
from app.services import admin

router = APIRouter(prefix="/api/v1/admin", tags=["Administration"], dependencies=[Depends(csrf_guard)])


@router.get("/overview", response_model=Overview)
def overview(request: Request, offset: int = Query(0, ge=0, le=1000000),
             limit: int = Query(20, ge=1, le=50), target: UUID | None = None,
             rt=Depends(runtime)):
    settings = request.app.state.settings
    with rt.db() as db:
        actor, _ = current(request, db, rt)
        admin.authorize(db, actor.id, settings.app_env == "production")
        actor_id = actor.id
    rt.limits.bump("admin_read", "account", str(actor_id), 60, 60)
    services = check_services(settings)
    with rt.db() as db:
        actor, _ = current(request, db, rt)
        admin.authorize(db, actor.id, settings.app_env == "production")
        data = admin.dashboard(db, settings, offset, limit, target)
    for name, state in services.items():
        if state != "up":
            data["alerts"].append(f"{name} is {state}.")
    return Overview(**data, services=services)


@router.post("/accounts/{target}/status", status_code=204)
def status(target: UUID, change: StatusChange, request: Request, rt=Depends(runtime)):
    production = request.app.state.settings.app_env == "production"
    with rt.db() as db:
        actor, _ = current(request, db, rt, recent=True)
        admin.authorize(db, actor.id, production)
        actor_id = actor.id
    rt.limits.bump("admin_write", "account", str(actor_id), 10, 60)
    with rt.db.begin() as db:
        actor, _ = current(request, db, rt, recent=True, lock=True)
        admin.authorize(db, actor.id, production)
        admin.change_status(db, actor.id, target, change)
