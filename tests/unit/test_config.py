import logging

import pytest

from lukora import __main__ as cli
from lukora.config import ConfigurationError, Settings, load_settings
from lukora.logging import Event


def test_defaults_and_unrelated_environment() -> None:
    settings = load_settings({"UNRELATED_SYNTHETIC_OPTION": "arbitrary"})
    assert settings == Settings(log_level="INFO", enabled_modules=())


def test_overrides() -> None:
    settings = load_settings({"LUKORA_LOG_LEVEL": "DEBUG", "LUKORA_ENABLED_MODULES": "[]"})
    assert settings.log_level == "DEBUG"
    assert settings.enabled_modules == ()


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("LUKORA_PASSWORD", "synthetic-private-value"),
        ("lukora_log_level", "INFO"),
        ("LUKORA_LOG_LEVEL", "synthetic-private-value"),
        ("LUKORA_LOG_LEVEL", "x" * 129),
        ("LUKORA_ENABLED_MODULES", "["),
        ("LUKORA_ENABLED_MODULES", '["mail"]'),
        ("LUKORA_ENABLED_MODULES", '["unknown"]'),
        ("LUKORA_ENABLED_MODULES", "{}"),
        ("LUKORA_ENABLED_MODULES", "null"),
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
    monkeypatch.setenv("LUKORA_LOG_LEVEL", "synthetic-private-value")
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
