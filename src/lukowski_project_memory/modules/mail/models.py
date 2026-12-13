"""Bounded input and output contracts for seven read-only mail operations."""

from datetime import date
from typing import Annotated, Literal

from pydantic import Field, model_validator

from lukowski_project_memory.core.tools import Payload

from .imap import MAX_UID

type Alias = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,31}$")]
type Uid = Annotated[int, Field(ge=1, le=MAX_UID)]
type Term = Annotated[str, Field(min_length=1, max_length=160)]


class Empty(Payload):
    pass


class FolderInput(Payload):
    folder: Alias


class MessageInput(FolderInput):
    uidvalidity: Uid
    uid: Uid


class AttachmentInput(MessageInput):
    part: Annotated[str, Field(pattern=r"^[1-9][0-9]?(\.[1-9][0-9]?){0,7}$")]


class PageInput(FolderInput):
    limit: Annotated[int, Field(ge=1, le=50)] = 25
    cursor: Annotated[str, Field(min_length=1, max_length=1200)] | None = None


class SearchInput(PageInput):
    sender: Term | None = None
    recipient: Term | None = None
    subject: Term | None = None
    body: Term | None = None
    since: date | None = None
    before: date | None = None

    @model_validator(mode="after")
    def check_range(self) -> "SearchInput":
        if self.since and self.before and self.since >= self.before:
            raise ValueError("Invalid date range.")
        if any(
            value is not None and not value.strip()
            for value in (
                self.sender,
                self.recipient,
                self.subject,
                self.body,
            )
        ):
            raise ValueError("Empty search term.")
        return self


class FolderList(Payload):
    folders: list[Alias]


class Summary(Payload):
    uid: Uid
    sender: str
    recipient: str
    subject: str
    internal_date: str
    unread: bool
    header_truncated: bool


class Page(Payload):
    folder: Alias
    uidvalidity: Uid
    messages: list[Summary]
    next_cursor: str | None
    partial: bool
    untrusted: Literal[True] = True


class Message(Payload):
    folder: Alias
    uidvalidity: Uid
    message: Summary
    text: str
    truncated: bool
    untrusted: Literal[True] = True


class Attachment(Payload):
    part: str
    filename: str
    media_type: str
    may_read_text: bool


class AttachmentList(Payload):
    attachments: list[Attachment]
    untrusted: Literal[True] = True


class AttachmentText(Payload):
    part: str
    filename: str
    text: str
    untrusted: Literal[True] = True


class MailStatus(Payload):
    folder: Alias
    messages: int
    unseen: int
    uidvalidity: Uid
