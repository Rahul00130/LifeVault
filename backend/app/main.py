import logging
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.middleware.cors import CORSMiddleware

from app.api.v1.health import router
from app.core.logging import configure_logging
from app.core.settings import Settings
from app.middleware.request_context import RequestContext

logger = logging.getLogger("lifevault.errors")


def create_app(settings: Settings | None = None) -> RequestContext:
    settings = settings or Settings()
    configure_logging(settings.log_level)
    api = FastAPI(title=settings.app_name, version="0.1.0", debug=False)
    api.state.settings = settings
    api.include_router(router)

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
        api, allow_origins=settings.allowed_origins, allow_methods=["GET"],
        allow_headers=[], allow_credentials=False, expose_headers=["X-Request-ID"],
    ))


app = create_app()
