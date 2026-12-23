"""One JSON object per log line. Document text and credentials are never logged."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime

_EXTRA = ("method", "path", "status", "elapsed_ms", "error_code", "request_id", "deleted")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
        }
        entry |= {name: getattr(record, name) for name in _EXTRA if hasattr(record, name)}
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry)


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("cargogap")
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False
