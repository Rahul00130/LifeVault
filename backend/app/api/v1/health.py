from datetime import datetime, timezone

from fastapi import APIRouter, Request, Response

from app.core.readiness import check_services
from app.schemas.health import Liveness, Readiness

router = APIRouter(prefix="/api/v1", tags=["System"])


@router.get("/health")
def health(request: Request) -> Liveness:
    return Liveness(service=request.app.state.settings.app_name, timestamp=datetime.now(timezone.utc))


@router.get("/ready", responses={503: {"model": Readiness}})
def ready(request: Request, response: Response) -> Readiness:
    dependencies = check_services(request.app.state.settings)
    if any(status != "up" for status in dependencies.values()):
        response.status_code = 503
        return Readiness(status="unavailable", dependencies=dependencies)
    return Readiness(status="ready", dependencies=dependencies)
