"""Typed local configuration sourced from the process environment."""

import json
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, ValidationError, model_validator

_PREFIX = "LUKOWSKI_PROJECT_MEMORY_"
type LoopbackHost = Literal["127.0.0.1", "::1"]

_FIELDS = {
    "LUKOWSKI_PROJECT_MEMORY_LOG_LEVEL": "log_level",
    "LUKOWSKI_PROJECT_MEMORY_ENABLED_MODULES": "enabled_modules",
    "LUKOWSKI_PROJECT_MEMORY_HTTP_HOST": "http_host",
    "LUKOWSKI_PROJECT_MEMORY_HTTP_PORT": "http_port",
    "LUKOWSKI_PROJECT_MEMORY_SECURITY_FILE": "security_file",
    "LUKOWSKI_PROJECT_MEMORY_MAIL_FILE": "mail_file",
    "LUKOWSKI_PROJECT_MEMORY_KNOWLEDGE_DIR": "knowledge_dir",
    "LUKOWSKI_PROJECT_MEMORY_HTTP_SOCKET": "http_socket",
    "LUKOWSKI_PROJECT_MEMORY_RESOURCE_URL": "resource_url",
    "LUKOWSKI_PROJECT_MEMORY_PUBLIC_RESOURCE_URL": "public_resource_url",
    "LUKOWSKI_PROJECT_MEMORY_PUBLIC_CLIENT_ID": "public_client_id",
}


def _check_resource(resource: str) -> str:
    url = urlsplit(resource)
    if (
        url.scheme != "https"
        or not url.netloc
        or url.username is not None
        or url.password is not None
        or resource != f"https://{url.netloc}/mcp"
        or str(AnyHttpUrl(resource)) != resource
    ):
        raise ValueError("Invalid HTTPS resource URL.")
    return url.netloc


class ConfigurationError(Exception):
    """Invalid or unsupported configuration, with a value-free error message."""


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True, strict=True)

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    enabled_modules: tuple[str, ...] = ()
    http_host: LoopbackHost = "127.0.0.1"
    http_port: Annotated[int, Field(ge=1, le=65535)] = 8765
    security_file: Annotated[str, Field(min_length=1)] | None = None
    mail_file: Annotated[str, Field(min_length=1)] | None = None
    knowledge_dir: Annotated[str, Field(min_length=1)] | None = None
    http_socket: str | None = None
    resource_url: str | None = None
    public_resource_url: str | None = None
    public_client_id: Annotated[str, Field(pattern=r"^[!-~]{1,128}$")] | None = None

    @model_validator(mode="after")
    def check_transport(self) -> "Settings":
        if "knowledge" in self.enabled_modules and (
            self.knowledge_dir is None or not Path(self.knowledge_dir).is_absolute()
        ):
            raise ValueError("Enabled knowledge module requires an absolute storage directory.")
        if (self.public_resource_url is None) != (self.public_client_id is None):
            raise ValueError("Public resource requires a dedicated OAuth client.")
        if (
            self.http_socket is None
            and self.resource_url is None
            and self.public_resource_url is None
        ):
            return self
        if not self.http_socket or not self.resource_url:
            raise ValueError("Socket mode requires a socket path and HTTPS resource URL.")
        socket = Path(self.http_socket)
        if (
            not socket.is_absolute()
            or socket.suffix != ".sock"
            or any(ord(char) < 32 or ord(char) > 126 for char in self.http_socket)
            or len(self.http_socket) > 100
        ):
            raise ValueError("Invalid Unix socket path.")
        authority = _check_resource(self.resource_url)
        if (
            self.public_resource_url is not None
            and _check_resource(self.public_resource_url) == authority
        ):
            raise ValueError("Public resource requires a different authority.")
        return self


def load_settings(
    environ: Mapping[str, str], *, available_modules: Collection[str] = ()
) -> Settings:
    options: dict[str, object] = {}
    for key, value in environ.items():
        if not key.upper().startswith(_PREFIX):
            continue
        if key not in _FIELDS:
            raise ConfigurationError("Unknown hub setting.")
        if len(value) > 128:
            raise ConfigurationError("Hub setting exceeds its size limit.")
        if not value and _FIELDS[key] in {"public_resource_url", "public_client_id"}:
            continue
        options[_FIELDS[key]] = value

    raw_modules = options.get("enabled_modules", "[]")
    try:
        modules = json.loads(raw_modules)
    except (TypeError, ValueError):
        raise ConfigurationError("Invalid module configuration.") from None
    if not isinstance(modules, list) or not all(
        isinstance(name, str) and name in available_modules for name in modules
    ):
        raise ConfigurationError("Invalid module configuration.")
    if len(set(modules)) != len(modules):
        raise ConfigurationError("Duplicate enabled module.")
    options["enabled_modules"] = tuple(modules)

    if "http_port" in options:
        port = options["http_port"]
        if not isinstance(port, str) or not port.isascii() or not port.isdecimal():
            raise ConfigurationError("Invalid HTTP port.")
        options["http_port"] = int(port)

    try:
        return Settings.model_validate(options)
    except ValidationError:
        raise ConfigurationError("Invalid hub setting.") from None
