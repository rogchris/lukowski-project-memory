"""Serve a private Glama stdio process with isolated demo knowledge."""

import asyncio
import logging
import os
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

from lukowski_project_memory.config import ConfigurationError
from lukowski_project_memory.logging import Event, configure_logging
from lukowski_project_memory.transports import stdio

_logger = logging.getLogger(__name__)


def _check_runtime() -> None:
    if os.name != "posix" or not stdio.patched(sqlite3):
        raise ConfigurationError("Glama requires a supported platform and patched SQLite.")


def main() -> int:
    configure_logging()
    try:
        _check_runtime()
    except ConfigurationError:
        _logger.error(Event.GLAMA_RUNTIME_UNSUPPORTED)
        return 2
    try:
        with TemporaryDirectory(prefix="lpm-glama-") as work:
            data = Path(work) / "data"
            data.mkdir(mode=0o700)
            asyncio.run(stdio.serve(data, Path(work) / "security"))
    except (ConfigurationError, OSError):
        _logger.error(Event.CONFIGURATION_INVALID)
        return 2
    except KeyboardInterrupt:
        return 0
    except (Exception, SystemExit):
        _logger.error(Event.TRANSPORT_FAILED)
        return 1
    return 0
