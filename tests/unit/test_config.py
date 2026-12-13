import logging

import pytest

from lukowski_project_memory import __main__ as cli
from lukowski_project_memory.config import ConfigurationError, Settings, load_settings
from lukowski_project_memory.logging import Event


def test_defaults_and_unrelated_environment() -> None:
    settings = load_settings({"UNRELATED_SYNTHETIC_OPTION": "arbitrary"})
    assert settings == Settings(log_level="INFO", enabled_modules=())


def test_overrides() -> None:
    settings = load_settings(
        {
            "LUKOWSKI_PROJECT_MEMORY_LOG_LEVEL": "DEBUG",
            "LUKOWSKI_PROJECT_MEMORY_ENABLED_MODULES": "[]",
        }
    )
    assert settings.log_level == "DEBUG"
    assert settings.enabled_modules == ()


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("LUKOWSKI_PROJECT_MEMORY_PASSWORD", "synthetic-private-value"),
        ("lukowski_project_memory_log_level", "INFO"),
        ("LUKOWSKI_PROJECT_MEMORY_LOG_LEVEL", "synthetic-private-value"),
        ("LUKOWSKI_PROJECT_MEMORY_LOG_LEVEL", "x" * 129),
        ("LUKOWSKI_PROJECT_MEMORY_ENABLED_MODULES", "["),
        ("LUKOWSKI_PROJECT_MEMORY_ENABLED_MODULES", '["mail"]'),
        ("LUKOWSKI_PROJECT_MEMORY_ENABLED_MODULES", '["unknown"]'),
        ("LUKOWSKI_PROJECT_MEMORY_ENABLED_MODULES", "{}"),
        ("LUKOWSKI_PROJECT_MEMORY_ENABLED_MODULES", "null"),
    ],
)
def test_invalid_config_has_value_free_error(key: str, value: str) -> None:
    with pytest.raises(ConfigurationError) as error:
        load_settings({key: value})
    assert key not in str(error.value)
    assert value not in str(error.value)


def test_cli_exits_safely_on_invalid_config(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("LUKOWSKI_PROJECT_MEMORY_LOG_LEVEL", "synthetic-private-value")
    monkeypatch.setattr(cli, "configure_logging", lambda *_: None)
    with caplog.at_level(logging.ERROR):
        assert cli.main(()) == 2
    assert [record.msg for record in caplog.records] == [Event.CONFIGURATION_INVALID]


def test_cli_validates_without_opening_a_listener(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(cli.os, "environ", {})
    monkeypatch.setattr(cli, "configure_logging", lambda *_: None)
    with caplog.at_level(logging.INFO):
        assert cli.main(()) == 0
    assert [record.msg for record in caplog.records] == [Event.FOUNDATION_READY]
