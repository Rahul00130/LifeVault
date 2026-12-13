import logging
from time import perf_counter
from uuid import uuid4

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("lifevault.http")


class RequestContext:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        started = perf_counter()

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                headers["Cache-Control"] = "no-store"
                headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
                if scope["path"].startswith(("/api/v1/auth", "/api/v1/users/me", "/api/v1/vault", "/api/v1/assets", "/api/v1/finance", "/api/v1/reminders", "/api/v1/reminder-occurrences", "/api/v1/notifications")):
                    headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
                logger.info("request_completed", extra={
                    "request_id": request_id, "method": scope["method"],
                    "status": message["status"],
                    "duration_ms": round((perf_counter() - started) * 1000, 2),
                })
            await send(message)

        await self.app(scope, receive, send_with_headers)
