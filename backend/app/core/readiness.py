import logging
from collections.abc import Callable
from typing import Literal

from app.core.database import check_database
from app.core.settings import Settings
from app.services.storage.local import LocalObjectStore

ServiceStatus = Literal["up", "down", "unconfigured"]
logger = logging.getLogger("lifevault.readiness")


def probe(service: str, check: Callable[[], None]) -> ServiceStatus:
    try:
        check()
    except Exception as exc:
        logger.warning("readiness_probe_failed", extra={
            "service": service, "error_type": type(exc).__name__,
        })
        return "down"
    return "up"


def check_services(settings: Settings) -> dict[str, ServiceStatus]:
    deployment = settings.service_profile == "deployment"

    def database_probe() -> None:
        if settings.database_url is None:
            raise ValueError("PostgreSQL connection is required")
        check_database(settings.database_url.get_secret_value(), verify_native_role=not deployment)

    database = probe("postgresql", database_probe) if settings.database_url else "unconfigured"
    if deployment:
        from app.core.deployment import check_redis, check_s3

        return {
            "postgresql": database,
            "redis": probe("redis", lambda: check_redis(settings)),
            "storage": probe("storage", lambda: check_s3(settings)),
        }

    dependencies = {
        "postgresql": database,
        "storage": probe("storage", lambda: LocalObjectStore(settings.local_storage_root).probe()),
    }
    if settings.document_key_root is not None:
        from app.services.encryption.keys import WindowsKeys
        dependencies["document_keys"] = probe("document_keys", lambda: WindowsKeys(settings.document_key_root).check())
    return dependencies
