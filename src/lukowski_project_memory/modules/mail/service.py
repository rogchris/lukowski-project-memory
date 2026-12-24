"""Read-only mail operations independent of MCP and the IMAP transport."""

import json
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import date

from lukowski_project_memory.core.tools import Outcome, ToolFailure

from . import content, models
from .cursors import Cursors, InvalidCursor
from .imap import (
    MAX_HEADER,
    Header,
    ImapBackend,
    MailLimit,
    MailMissing,
    MailUnavailable,
    Session,
)

_FOLDER_TOOL = "mail_list_folders"
_WINDOW = 128
_MAX_WINDOWS = 2
_MAX_EXAMINED = 50
_MAX_BODY_SEARCH = 48 * 1024
_OUTPUT_BUDGET = 40 * 1024
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class MailService:
    def __init__(
        self,
        backend: ImapBackend,
        folders: Mapping[str, str],
        cursor_key: bytes,
        actor: Callable[[], str | None],
        permitted_objects: Callable[[str], frozenset[str]],
    ) -> None:
        self._backend = backend
        self._folders = dict(folders)
        self._cursors = Cursors(cursor_key)
        self._actor = actor
        self._permitted_objects = permitted_objects

    async def folders(self, _: models.Empty) -> models.FolderList:
        allowed = self._permitted_objects(_FOLDER_TOOL)
        return models.FolderList(folders=sorted(allowed.intersection(self._folders)))

    async def status(self, request: models.FolderInput) -> models.MailStatus:
        def operation(client: Session, physical: str) -> models.MailStatus:
            status = client.status(physical)
            return models.MailStatus(
                folder=request.folder,
                messages=status.messages,
                unseen=status.unseen,
                uidvalidity=status.uidvalidity,
            )

        return await self._operation(request.folder, operation)

    async def search(self, request: models.SearchInput) -> models.Page:
        return await self._page(request, unread=False)

    async def unread(self, request: models.PageInput) -> models.Page:
        return await self._page(request, unread=True)

    async def read(self, request: models.MessageInput) -> models.Message:
        def extract(client: Session, header: Header) -> models.Message:
            text = content.body_text(content.parse(client.message(header)))
            return models.Message(
                folder=request.folder,
                uidvalidity=request.uidvalidity,
                message=_summary(header),
                text=text[:3200],
                truncated=len(text) > 3200,
            )

        return await self._message(request, extract)

    async def list_attachments(self, request: models.MessageInput) -> models.AttachmentList:
        def extract(client: Session, header: Header) -> models.AttachmentList:
            parts = content.attachments(content.parse(client.message(header)))
            return models.AttachmentList(
                attachments=[
                    models.Attachment(
                        part=part_id,
                        filename=content.safe_filename(part.get_filename())[:55],
                        media_type=part.get_content_type()[:100],
                        may_read_text=part.get_content_type() == "text/plain",
                    )
                    for part_id, part in parts
                ]
            )

        return await self._message(request, extract)

    async def get_attachment(self, request: models.AttachmentInput) -> models.AttachmentText:
        def extract(client: Session, header: Header) -> models.AttachmentText:
            for part_id, part in content.attachments(content.parse(client.message(header))):
                if part_id == request.part:
                    text = content.attachment_text(part)
                    if len(json.dumps(text, ensure_ascii=True)) > _OUTPUT_BUDGET:
                        raise MailLimit
                    return models.AttachmentText(
                        part=part_id,
                        filename=content.safe_filename(part.get_filename()),
                        text=text,
                    )
            raise MailMissing

        return await self._message(request, extract)

    async def _message[Result](
        self, request: models.MessageInput, extract: Callable[[Session, Header], Result]
    ) -> Result:
        def operation(client: Session, physical: str) -> Result:
            mailbox = client.examine(physical)
            if mailbox.uidvalidity != request.uidvalidity or request.uid >= mailbox.uidnext:
                raise MailMissing
            return extract(client, client.header(request.uid))

        return await self._operation(request.folder, operation)

    async def _operation[Result](
        self, folder: str, operation: Callable[[Session, str], Result]
    ) -> Result:
        physical = self._folders.get(folder)
        if physical is None:
            raise ToolFailure(Outcome.NOT_FOUND)
        try:
            return await self._backend.run(lambda client: operation(client, physical))
        except MailUnavailable:
            raise ToolFailure(Outcome.UPSTREAM_UNAVAILABLE) from None
        except MailMissing:
            raise ToolFailure(Outcome.NOT_FOUND) from None
        except MailLimit:
            raise ToolFailure(Outcome.LIMIT_EXCEEDED) from None
        except InvalidCursor:
            raise ToolFailure(Outcome.CURSOR_INVALID) from None
        except content.UnsupportedAttachment:
            raise ToolFailure(Outcome.ATTACHMENT_UNSUPPORTED) from None

    async def _page(self, request: models.PageInput, *, unread: bool) -> models.Page:
        actor = self._actor()
        if actor is None:
            raise ToolFailure(Outcome.NOT_FOUND)
        binding = self._cursors.binding(actor, request.model_dump_json(exclude={"cursor"}), unread)
        try:
            saved = self._cursors.decode(request.cursor, binding) if request.cursor else None
        except InvalidCursor:
            raise ToolFailure(Outcome.CURSOR_INVALID) from None

        def operation(client: Session, physical: str) -> models.Page:
            mailbox = client.examine(physical)
            position = saved or self._cursors.start(mailbox.uidvalidity, mailbox.uidnext - 1)
            if position.uidvalidity != mailbox.uidvalidity:
                raise InvalidCursor
            upper = min(position.upper, mailbox.uidnext - 1)
            criteria = _criteria(request, unread=unread)
            terms = _terms(request)
            scanned = 0
            remaining = _OUTPUT_BUDGET
            collected: list[models.Summary] = []
            partial = False
            for _ in range(_MAX_WINDOWS):
                if upper < 1:
                    break
                lower = max(1, upper - _WINDOW + 1)
                for uid in client.search(lower, upper, criteria):
                    if scanned >= _MAX_EXAMINED or len(collected) >= request.limit:
                        upper = uid
                        break
                    scanned += 1
                    try:
                        header = client.header(uid)
                        row, incomplete = _matches(client, header, terms, unread=unread)
                    except MailMissing:
                        # Expunges during a page are allowed.
                        continue
                    partial |= incomplete
                    if row is not None:
                        size = len(row.model_dump_json(ensure_ascii=True)) + 1
                        if size > remaining:
                            upper = uid
                            break
                        collected.append(row)
                        remaining -= size
                else:
                    upper = lower - 1
                    continue
                break
            next_cursor = (
                self._cursors.encode(replace(position, upper=upper), binding) if upper > 0 else None
            )
            return models.Page(
                folder=request.folder,
                uidvalidity=mailbox.uidvalidity,
                messages=collected,
                next_cursor=next_cursor,
                partial=partial,
            )

        return await self._operation(request.folder, operation)


def _imap_date(day: date) -> str:
    return f"{day.day:02d}-{_MONTHS[day.month - 1]}-{day.year:04d}"


def _criteria(request: models.PageInput, *, unread: bool) -> tuple[str, ...]:
    criteria = ["UNSEEN"] if unread else []
    if isinstance(request, models.SearchInput):
        if request.since:
            criteria.extend(("SINCE", _imap_date(request.since)))
        if request.before:
            criteria.extend(("BEFORE", _imap_date(request.before)))
    return tuple(criteria)


def _normalized(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold()


def _terms(request: models.PageInput) -> dict[str, str]:
    if not isinstance(request, models.SearchInput):
        return {}
    values = {
        "From": request.sender,
        "To": request.recipient,
        "Subject": request.subject,
        "body": request.body,
    }
    return {
        field: _normalized(value.strip()) for field, value in values.items() if value is not None
    }


def _summary(header: Header) -> models.Summary:
    return _header_fields(header)[0]


def _header_fields(header: Header) -> tuple[models.Summary, dict[str, str]]:
    message = content.parse(header.data, headers_only=True)
    values = {name: content.header_value(message, name) for name in ("From", "To", "Subject")}
    return (
        models.Summary(
            uid=header.uid,
            sender=values["From"][:120],
            recipient=values["To"][:120],
            subject=values["Subject"][:160],
            internal_date=header.internal_date,
            unread=header.unread,
            header_truncated=len(header.data) >= MAX_HEADER
            or any(
                len(values[name]) > limit
                for name, limit in (("From", 120), ("To", 120), ("Subject", 160))
            ),
        ),
        values,
    )


def _matches(
    client: Session,
    header: Header,
    terms: dict[str, str],
    *,
    unread: bool,
) -> tuple[models.Summary | None, bool]:
    if unread and not header.unread:
        return None, False
    row, values = _header_fields(header)
    for field, term in terms.items():
        if field != "body" and term not in _normalized(values[field]):
            return None, len(header.data) >= MAX_HEADER
    if "body" in terms:
        if header.size > _MAX_BODY_SEARCH:
            return None, True
        raw = client.message(header)
        try:
            text = content.body_text(content.parse(raw))
        except (MailLimit, MailUnavailable):
            # One unparseable message must not block the rest of the folder.
            return None, True
        if terms["body"] not in _normalized(text):
            return None, False
    return row, False
