from app.api.v1.vault import router as vault_router
from app.api.v1.admin import router as admin_router
from app.api.v1.ocr import router as ocr_router
from app.api.v1.assets import router as asset_router
from app.api.v1.finance import router as finance_router
from app.api.v1.reminders import router as reminder_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.discovery import router as discovery_router
import logging
import os
from contextlib import asynccontextmanager
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.middleware.cors import CORSMiddleware

from app.api.v1.health import router
from app.api.v1.auth import AuthRuntime, router as auth_router, users as users_router
from app.core.auth_settings import AuthSettings
from app.services.auth.store import AuthError
from app.core.logging import configure_logging
from app.core.settings import Settings
from app.middleware.request_context import RequestContext

logger = logging.getLogger("lifevault.errors")


def create_app(settings: Settings | None = None, auth_settings: AuthSettings | None = None) -> RequestContext:
    settings = settings or Settings()
    configure_logging(settings.log_level)
    @asynccontextmanager
    async def lifespan(app):
        try:
            if settings.app_env == "production":
                from app.core.production import preflight
                from starlette.concurrency import run_in_threadpool
                await run_in_threadpool(preflight, settings)
            yield
        finally:
            if app.state.auth_runtime:
                app.state.auth_runtime.engine.dispose()

    api = FastAPI(title=settings.app_name, version="0.3.0", debug=False, lifespan=lifespan,
                  openapi_url=None if settings.app_env == "production" else "/openapi.json")
    api.state.settings = settings
    api.state.auth_settings = auth_settings
    api.state.auth_runtime = None
    if settings.app_env == "production":
        from app.core.production import validate
        production_auth = auth_settings or AuthSettings(_env_file=None)
        validate(settings, production_auth)
        api.state.auth_runtime = AuthRuntime(settings, production_auth)
    api.include_router(router)
    api.include_router(auth_router)
    api.include_router(users_router)
    api.include_router(vault_router)
    api.include_router(ocr_router)
    api.include_router(asset_router)
    api.include_router(finance_router)
    api.include_router(reminder_router)
    api.include_router(dashboard_router)
    api.include_router(discovery_router)

    api.include_router(admin_router)
    if settings.local_mode == "demo":
        from app.services.documents.demo import router as demo_router
        api.include_router(demo_router)
    if settings.sharing_available:
        from app.api.v1.family import router as family_router
        from app.api.v1.sharing import router as sharing_router
        from app.api.v1.emergency import router as emergency_router
        from app.api.v1.public_sharing import router as public_sharing_router

        api.include_router(family_router)
        api.include_router(sharing_router)
        api.include_router(emergency_router)
        if settings.public_links_available:
            api.include_router(public_sharing_router)


    @api.exception_handler(AuthError)
    async def auth_error(request: Request, exc: AuthError) -> JSONResponse:
        headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else {}
        return JSONResponse({"detail": exc.code, "request_id": request.state.request_id},
                            status_code=exc.status, headers=headers)

    @api.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        try:
            detail = HTTPStatus(exc.status_code).phrase
        except ValueError:
            detail = "Request failed"
        return JSONResponse(
            {"detail": detail, "request_id": request.state.request_id},
            status_code=exc.status_code,
            headers=exc.headers,
        )

    @api.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, _: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            {"detail": "Invalid request", "request_id": request.state.request_id}, status_code=422,
        )


    @api.middleware("http")
    async def sharing_privacy(request: Request, call_next):
        response = await call_next(request)

        if request.url.path.startswith((
            "/api/v1/admin/",
            "/api/v1/family/",
            "/api/v1/public/sharing/",
            "/api/v1/sharing/",
        )):
            response.headers["Cache-Control"] = "no-store, private"
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["X-Content-Type-Options"] = "nosniff"

        return response

    @api.middleware("http")
    async def safe_errors(request: Request, call_next):
        try:
            return await call_next(request)
        except Exception as exc:
            logger.error("unhandled_error", extra={
                "request_id": request.state.request_id, "error_type": type(exc).__name__,
            })
            return JSONResponse(
                {"detail": "Internal server error", "request_id": request.state.request_id}, status_code=500,
            )

    return RequestContext(CORSMiddleware(
        api, allow_origins=settings.allowed_origins, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token"], allow_credentials=True,
        expose_headers=["X-Request-ID", "Retry-After"],
    ))


app = create_app(Settings(_env_file=None) if os.getenv("APP_ENV") == "production" else None)
