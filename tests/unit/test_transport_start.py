import asyncio
import logging
from dataclasses import dataclass
from importlib.metadata import distribution

import pytest
from uvicorn import Config

from lukowski_project_memory import __main__ as cli
from lukowski_project_memory.config import ConfigurationError, Settings, load_settings
from lukowski_project_memory.logging import Event
from lukowski_project_memory.transports import http


@pytest.mark.parametrize(
    "host", ["0.0.0.0", "::", "synthetic.invalid", "192.0.2.1", "localhost", "::ffff:127.0.0.1"]
)
def test_non_numeric_loopback_or_unsafe_bind_is_rejected(host: str) -> None:
    with pytest.raises(ConfigurationError, match="Invalid hub setting"):
        load_settings({"LUKOWSKI_PROJECT_MEMORY_HTTP_HOST": host})


@pytest.mark.parametrize("port", ["0", "65536", "-1", "8765 ", "８７６５"])
def test_invalid_listener_port_is_rejected(port: str) -> None:
    with pytest.raises(ConfigurationError):
        load_settings({"LUKOWSKI_PROJECT_MEMORY_HTTP_PORT": port})


def test_module_configuration_is_explicit_and_unique() -> None:
    source = {"LUKOWSKI_PROJECT_MEMORY_ENABLED_MODULES": '["synthetic"]'}
    assert load_settings(source, available_modules={"synthetic"}).enabled_modules == ("synthetic",)
    with pytest.raises(ConfigurationError, match="Duplicate enabled module"):
        load_settings(
            {"LUKOWSKI_PROJECT_MEMORY_ENABLED_MODULES": '["synthetic","synthetic"]'},
            available_modules={"synthetic"},
        )


@pytest.mark.parametrize("host", ["127.0.0.1", "::1"])
def test_http_runner_uses_only_validated_loopback(
    monkeypatch: pytest.MonkeyPatch, host: str
) -> None:
    @dataclass
    class FakeServer:
        config: Config
        started = False

        async def serve(self) -> None:
            assert self.config.host == host
            assert self.config.port == 12345
            assert self.config.workers == 1
            assert self.config.lifespan == "on"
            assert not self.config.proxy_headers
            self.started = True

    monkeypatch.setattr(http, "Server", FakeServer)
    monkeypatch.setattr(http, "make_http_app", lambda *_: object())
    settings = load_settings(
        {"LUKOWSKI_PROJECT_MEMORY_HTTP_HOST": host, "LUKOWSKI_PROJECT_MEMORY_HTTP_PORT": "12345"}
    )
    asyncio.run(http.serve_http([], settings, {}))


def test_http_runner_never_starts_with_an_unsafe_constructed_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def must_not_create_server(*_):
        pytest.fail("Unsafe listener reached Uvicorn.")

    monkeypatch.setattr(http, "Server", must_not_create_server)
    unsafe = Settings.model_construct(http_host="0.0.0.0")
    with pytest.raises(ConfigurationError, match="numeric loopback"):
        asyncio.run(http.serve_http([], unsafe, {}))


def test_cli_sanitizes_transport_start_failure(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    async def fail(*_) -> None:
        raise OSError("synthetic-private-exception")

    monkeypatch.setattr(cli, "serve_http", fail)
    monkeypatch.setattr(cli, "configure_logging", lambda *_: None)
    monkeypatch.setattr(cli.os, "environ", {})
    with caplog.at_level(logging.ERROR):
        assert cli.main(("--http",)) == 1
    assert [record.msg for record in caplog.records] == [Event.TRANSPORT_FAILED]


def test_installed_console_entry_point_loads() -> None:
    script = next(
        entry
        for entry in distribution("lukowski-project-memory").entry_points
        if entry.group == "console_scripts" and entry.name == "lukowski-project-memory"
    )
    assert script.load() is cli.main
