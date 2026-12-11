from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.core.readiness import ServiceStatus


class Liveness(BaseModel):
    status: Literal["ok"] = "ok"
    service: str
    timestamp: datetime


class Readiness(BaseModel):
    status: Literal["ready", "unavailable"]
    dependencies: dict[str, ServiceStatus]
