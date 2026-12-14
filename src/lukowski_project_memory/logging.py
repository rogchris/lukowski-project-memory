"""Structured standard logs with deny-by-default payload redaction."""

import json
import logging
from datetime import UTC, datetime
from enum import StrEnum


class Event(StrEnum):
    FOUNDATION_READY = "foundation_ready"
    CONFIGURATION_INVALID = "configuration_invalid"
    GLAMA_RUNTIME_UNSUPPORTED = "glama_runtime_unsupported"
    AUDIT_NEAR_CAPACITY = "audit_near_capacity"
    AUDIT_UNAVAILABLE = "audit_unavailable"
    TRANSPORT_FAILED = "transport_failed"


_STANDARD_LEVELS = {
    logging.DEBUG: "DEBUG",
    logging.INFO: "INFO",
    logging.WARNING: "WARNING",
    logging.ERROR: "ERROR",
    logging.CRITICAL: "CRITICAL",
}


class SafeJsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        # Keep only catalogued events. Never render message arguments, extras or exceptions.
        event = record.msg.value if type(record.msg) is Event and not record.args else "redacted"
        return json.dumps(
            {
                "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
                "level": _STANDARD_LEVELS.get(record.levelno, "UNKNOWN"),
                "event": event,
            },
            separators=(",", ":"),
        )


def configure_logging(level: int | str = logging.INFO) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(SafeJsonFormatter())
    logging.basicConfig(level=level, handlers=[handler], force=True)
