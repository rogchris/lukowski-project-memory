import io

import pytest

from lukowski_project_memory.config import ConfigurationError
from lukowski_project_memory.transports import glama


def test_glama_refuses_the_unpatched_runtime(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(glama.sqlite3, "sqlite_version_info", (3, 54, 1))
    with pytest.raises(ConfigurationError):
        glama._check_runtime()


def test_stdio_preserves_utf8_and_limits_bytes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(glama.sys, "stdin", io.TextIOWrapper(io.BytesIO("Köln\n".encode())))
    assert glama._BoundedInput().readline() == "Köln\n"

    raw = ("ä" * (glama._MAX_MESSAGE_BYTES // 2)).encode() + b"\n"
    monkeypatch.setattr(glama.sys, "stdin", io.TextIOWrapper(io.BytesIO(raw)))
    with pytest.raises(ValueError, match="transport limit"):
        glama._BoundedInput().readline()
