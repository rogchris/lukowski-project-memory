"""Operator configuration and dependency injection for the Mail module."""

import unicodedata
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from lukowski_project_memory.config import ConfigurationError
from lukowski_project_memory.core.modules import Module
from lukowski_project_memory.core.tools import Tool
from lukowski_project_memory.security.files import read_json, read_private

from . import models
from .imap import ImapBackend
from .service import MailService

MAIL_SCOPES = {
    "mail_list_folders": "mail.folders.read",
    "mail_search": "mail.search.read",
    "mail_read": "mail.message.read",
    "mail_list_unread": "mail.search.read",
    "mail_list_attachments": "mail.attachment.list",
    "mail_get_attachment": "mail.attachment.read",
    "mail_get_status": "mail.status.read",
}


class MailConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True, frozen=True)

    host: Annotated[str, Field(pattern=r"^[a-zA-Z0-9.-]{1,253}$")]
    username: Annotated[str, Field(min_length=1, max_length=254, repr=False)]
    password_file: Annotated[str, Field(min_length=1)]
    cursor_key_file: Annotated[str, Field(min_length=1)]
    folders: Annotated[dict[models.Alias, str], Field(min_length=1, max_length=32)]
    allow_text_attachment_downloads: bool = False


def make_mail_module(
    config_file: Path,
    *,
    actor: Callable[[], str | None],
    permitted_objects: Callable[[str], frozenset[str]],
    backend_factory: Callable[[str, str, str], ImapBackend] = ImapBackend,
) -> Module:
    try:
        config = MailConfig.model_validate(read_json(config_file))
        password_path = config_file.parent / config.password_file
        cursor_path = config_file.parent / config.cursor_key_file
        if len({path.resolve() for path in (config_file, password_path, cursor_path)}) != 3:
            raise ValueError
        password = read_private(password_path, 513).decode("ascii").removesuffix("\n")
        key = read_private(cursor_path, 32)
        if (
            not 1 <= len(password) <= 512
            or any(not 32 <= ord(char) <= 126 for char in password + config.username)
            or len(key) != 32
            or len(set(config.folders.values())) != len(config.folders)
            or any(
                not 1 <= len(folder) <= 200
                or any(unicodedata.category(char).startswith("C") for char in folder)
                for folder in config.folders.values()
            )
        ):
            raise ValueError
    except (OSError, ValueError, RuntimeError, ValidationError, ConfigurationError):
        raise ConfigurationError("Invalid mail configuration.") from None

    @asynccontextmanager
    async def open_mail() -> AsyncIterator[list[Tool[Any, Any]]]:
        backend = backend_factory(config.username, password, config.host)
        service = MailService(
            backend,
            config.folders,
            key,
            actor,
            permitted_objects,
        )

        def object_key(request: models.FolderInput) -> str:
            return request.folder

        tools = [
            Tool(
                "mail_list_folders",
                "List mail folder aliases explicitly granted to this client.",
                models.Empty,
                models.FolderList,
                service.folders,
            ),
            Tool(
                "mail_search",
                "Search mail with structured German or English terms and date filters.",
                models.SearchInput,
                models.Page,
                service.search,
                object_key=object_key,
            ),
            Tool(
                "mail_read",
                "Read bounded, untrusted message text without changing read flags.",
                models.MessageInput,
                models.Message,
                service.read,
                object_key=object_key,
            ),
            Tool(
                "mail_list_unread",
                "List unread mail in a granted folder without changing flags.",
                models.PageInput,
                models.Page,
                service.unread,
                object_key=object_key,
            ),
            Tool(
                "mail_list_attachments",
                "List attachment metadata without opening the attachments.",
                models.MessageInput,
                models.AttachmentList,
                service.list_attachments,
                object_key=object_key,
            ),
            Tool(
                "mail_get_status",
                "Report message counts in a granted folder.",
                models.FolderInput,
                models.MailStatus,
                service.status,
                object_key=object_key,
            ),
        ]
        if config.allow_text_attachment_downloads:
            tools.append(
                Tool(
                    "mail_get_attachment",
                    "Read a small validated text/plain attachment as untrusted text.",
                    models.AttachmentInput,
                    models.AttachmentText,
                    service.get_attachment,
                    object_key=object_key,
                )
            )
        try:
            yield tools
        finally:
            await backend.aclose()

    return Module("mail", open_mail)
