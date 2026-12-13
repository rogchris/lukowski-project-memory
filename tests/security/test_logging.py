import json
import logging
import sys

from lukowski_project_memory.logging import Event, SafeJsonFormatter


def test_catalogued_event_is_structured() -> None:
    record = logging.LogRecord("hub", logging.INFO, "cli.py", 1, Event.FOUNDATION_READY, (), None)
    payload = json.loads(SafeJsonFormatter().format(record))
    assert payload["event"] == "foundation_ready"
    assert payload["level"] == "INFO"
    assert payload["timestamp"].endswith("+00:00")


def test_uncatalogued_payload_is_redacted_without_stringifying() -> None:
    class Untrusted:
        def __str__(self) -> str:
            raise AssertionError("Raw log messages must never be rendered")

    try:
        raise ValueError("synthetic-private-error")
    except ValueError:
        record = logging.LogRecord(
            "synthetic-private-logger",
            logging.ERROR,
            "synthetic-private-path",
            1,
            Untrusted(),
            ("synthetic-private-argument",),
            sys.exc_info(),
            sinfo="synthetic-private-stack",
        )
    record.authorization = "synthetic-private-header"
    output = SafeJsonFormatter().format(record)
    assert "synthetic-private" not in output
    assert json.loads(output)["event"] == "redacted"
