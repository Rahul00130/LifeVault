import json
import logging
import sys
from datetime import datetime, timezone


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "event": record.msg if isinstance(record.msg, str) and not record.args and record.msg in {
                "unhandled_error", "request_completed", "readiness_probe_failed",
            } else "event_redacted",
        }
        for field in ("request_id", "method", "status", "duration_ms", "service", "error_type"):
            if hasattr(record, field):
                value = getattr(record, field)
                if field == "method" and value not in ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"):
                    value = "OTHER"
                entry[field] = value
        return json.dumps(entry)


def configure_logging(level: str) -> None:
    logger = logging.getLogger("lifevault")
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logger.handlers = [handler]
    logger.setLevel(level)
    logger.propagate = False
