import logging

import pytest

from big_brain import __main__ as cli
from big_brain.config import ConfigurationError, Settings, load_settings
from big_brain.logging import Event


def test_defaults_and_unrelated_environment() -> None:
    settings = load_settings({"UNRELATED_SYNTHETIC_OPTION": "arbitrary"})
    assert settings == Settings(log_level="INFO", enabled_modules=())


def test_overrides() -> None:
    settings = load_settings({"BIG_BRAIN_LOG_LEVEL": "DEBUG", "BIG_BRAIN_ENABLED_MODULES": "[]"})
    assert settings.log_level == "DEBUG"
    assert settings.enabled_modules == ()


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("BIG_BRAIN_PASSWORD", "synthetic-private-value"),
        ("big_brain_log_level", "INFO"),
        ("BIG_BRAIN_LOG_LEVEL", "synthetic-private-value"),
        ("BIG_BRAIN_LOG_LEVEL", "x" * 129),
        ("BIG_BRAIN_ENABLED_MODULES", "["),
        ("BIG_BRAIN_ENABLED_MODULES", '["mail"]'),
        ("BIG_BRAIN_ENABLED_MODULES", '["unknown"]'),
        ("BIG_BRAIN_ENABLED_MODULES", "{}"),
        ("BIG_BRAIN_ENABLED_MODULES", "null"),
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
    monkeypatch.setenv("BIG_BRAIN_LOG_LEVEL", "synthetic-private-value")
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
