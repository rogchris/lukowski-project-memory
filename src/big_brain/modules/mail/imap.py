"""Bounded read-only IMAP adapter for IMAP."""

import asyncio
import base64
import imaplib
import re
import ssl
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import suppress
from dataclasses import dataclass

PORT = 993
MAX_MESSAGE = 2 * 1024 * 1024
MAX_HEADER = 8192
MAX_UID = 2**32 - 1
_MAX_LINE = 16 * 1024
_MAX_WIRE = 3 * 1024 * 1024


class MailUnavailable(Exception):
    """The IMAP operation did not succeed."""


class MailMissing(Exception):
    """The message was removed or its mailbox generation changed."""


class MailLimit(Exception):
    """The operation exceeded a configured budget."""


def quoted(value: str) -> str:
    if any(ord(char) < 32 or ord(char) > 126 for char in value):
        raise ValueError("Invalid IMAP string.")
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def mailbox_arg(name: str) -> str:
    encoded = []
    for part in re.findall(r"[ -~]|[^ -~]+", name):
        if part == "&":
            encoded.append("&-")
        elif len(part) == 1 and 32 <= ord(part) <= 126:
            encoded.append(part)
        else:
            data = base64.b64encode(part.encode("utf-16-be")).decode().rstrip("=")
            encoded.append("&" + data.replace("/", ",") + "-")
    return quoted("".join(encoded))


class BoundedIMAP(imaplib.IMAP4_SSL):
    """Keep the standard IMAP parser, with hard wire and receive deadlines."""

    def __init__(self, host: str) -> None:
        self._deadline = time.monotonic() + 8
        self._remaining = _MAX_WIRE
        self._buffer = bytearray()
        super().__init__(host, PORT, timeout=3, ssl_context=ssl.create_default_context())
        self.debug = 0

    def _connect(self) -> None:
        self.debug = 0
        super()._connect()

    def _timeout(self) -> float:
        remaining = self._deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        return min(remaining, 3)

    def _receive(self) -> None:
        if self._remaining == 0:
            raise MailLimit
        self.sock.settimeout(self._timeout())
        data = self.sock.recv(min(8192, self._remaining))
        if not data:
            raise MailUnavailable
        self._remaining -= len(data)
        self._buffer.extend(data)

    def read(self, size: int) -> bytes:
        if not 0 <= size <= MAX_MESSAGE or size > self._remaining + len(self._buffer):
            raise MailLimit
        while len(self._buffer) < size:
            self._receive()
        data = bytes(self._buffer[:size])
        del self._buffer[:size]
        return data

    def readline(self) -> bytes:
        while True:
            end = self._buffer.find(b"\n")
            if end >= 0:
                return self.read(end + 1) if end < _MAX_LINE else self._line_limit()
            if len(self._buffer) >= _MAX_LINE:
                raise MailLimit
            self._receive()

    def _line_limit(self) -> bytes:
        raise MailLimit

    def send(self, data: bytes) -> None:
        self.sock.settimeout(self._timeout())
        super().send(data)

    def _log(self, _line: str) -> None:
        # imaplib's debug ring otherwise retains wire data, including LOGIN.
        return

    def _command(self, name: str, *args):
        if name == "UID":
            if not args or args[0] not in ("SEARCH", "FETCH"):
                raise MailUnavailable
            if args[0] == "FETCH" and (
                len(args) != 3 or "BODY[" in args[2] or "BODY.PEEK[" not in args[2]
            ):
                raise MailUnavailable
        elif name not in {"CAPABILITY", "LOGIN", "EXAMINE", "STATUS", "LOGOUT"}:
            raise MailUnavailable
        return super()._command(name, *args)


@dataclass(frozen=True)
class Mailbox:
    uidvalidity: int
    uidnext: int


@dataclass(frozen=True)
class Header:
    uid: int
    size: int
    data: bytes
    unread: bool
    internal_date: str


@dataclass(frozen=True)
class Status:
    messages: int
    unseen: int
    uidvalidity: int


def _integer(raw: bytes) -> int:
    if not re.fullmatch(rb"[0-9]{1,10}", raw):
        raise MailUnavailable
    value = int(raw)
    if value > MAX_UID:
        raise MailUnavailable
    return value


class Session:
    def __init__(self, client: BoundedIMAP) -> None:
        self._client = client

    @staticmethod
    def _ok(response):
        status, rows = response
        if status != "OK":
            raise MailUnavailable
        return rows

    def status(self, name: str) -> Status:
        rows = self._ok(self._client.status(mailbox_arg(name), "(MESSAGES UNSEEN UIDVALIDITY)"))
        if len(rows) != 1 or not isinstance(rows[0], bytes):
            raise MailUnavailable
        match = re.search(rb"\(([^()]*)\)$", rows[0])
        if match is None:
            raise MailUnavailable
        fields = match[1].split()
        if len(fields) != 6:
            raise MailUnavailable
        parsed = {
            key.upper(): _integer(value)
            for key, value in zip(fields[::2], fields[1::2], strict=True)
        }
        if parsed.keys() != {b"MESSAGES", b"UNSEEN", b"UIDVALIDITY"}:
            raise MailUnavailable
        return Status(parsed[b"MESSAGES"], parsed[b"UNSEEN"], parsed[b"UIDVALIDITY"])

    def examine(self, name: str) -> Mailbox:
        self._ok(self._client.select(mailbox_arg(name), readonly=True))
        if self._client.response("READ-WRITE")[1] != [None]:
            raise MailUnavailable
        values = []
        for field in ("UIDVALIDITY", "UIDNEXT"):
            _, data = self._client.response(field)
            if len(data) != 1 or not isinstance(data[0], bytes):
                raise MailUnavailable
            values.append(_integer(data[0]))
        if not all(values):
            raise MailUnavailable
        return Mailbox(*values)

    def search(self, lower: int, upper: int, criteria: tuple[str, ...]) -> list[int]:
        rows = self._ok(self._client.uid("SEARCH", "UID", f"{lower}:{upper}", *criteria))
        if len(rows) != 1 or not isinstance(rows[0], bytes):
            raise MailUnavailable
        values = {_integer(uid) for uid in rows[0].split()}
        if any(not lower <= uid <= upper for uid in values):
            raise MailUnavailable
        return sorted(values, reverse=True)

    def _fetch(self, uid: int, section: str, limit: int, metadata: str = "") -> tuple[bytes, bytes]:
        rows = self._ok(
            self._client.uid("FETCH", str(uid), f"(UID {metadata}BODY.PEEK[{section}]<0.{limit}>)")
        )
        literals = [item for item in rows if isinstance(item, tuple)]
        if not literals:
            if rows in ([None], []):
                raise MailMissing
            raise MailUnavailable
        if len(literals) != 1 or len(rows) != 2 or rows[0] is not literals[0]:
            raise MailUnavailable
        head, body = literals[0]
        trailer = rows[1]
        if (
            not isinstance(trailer, bytes)
            or not trailer.endswith(b")")
            or not isinstance(head, bytes)
            or not isinstance(body, bytes)
        ):
            raise MailUnavailable
        item = re.search(rb"BODY\[([^\]]*)\]<0> \{[0-9]+\}$", head, flags=re.I)
        if item is None:
            raise MailUnavailable
        actual = item[1].upper()
        if section:
            fields = re.fullmatch(rb"HEADER\.FIELDS \(([A-Z ]+)\)", actual)
            if fields is None or sorted(fields[1].split()) != [b"DATE", b"FROM", b"SUBJECT", b"TO"]:
                raise MailUnavailable
        elif actual:
            raise MailUnavailable
        fields = head[: item.start()] + b" " + trailer[:-1]
        top_level = re.sub(rb'\([^()]*\)|"[^"]*"', b"", fields[fields.index(b"(") + 1 :])
        found = re.findall(rb"\bUID ([0-9]+)\b", top_level, flags=re.I)
        if len(found) != 1 or _integer(found[0]) != uid:
            raise MailUnavailable
        head = fields
        if len(body) > limit:
            raise MailLimit
        return head, body

    def header(self, uid: int) -> Header:
        head, data = self._fetch(
            uid,
            "HEADER.FIELDS (FROM TO SUBJECT DATE)",
            MAX_HEADER,
            "RFC822.SIZE FLAGS INTERNALDATE ",
        )
        size = re.search(rb"\bRFC822\.SIZE ([0-9]+)\b", head, flags=re.I)
        flags = re.search(rb"\bFLAGS \(([^()]*)\)", head, flags=re.I)
        date = re.search(rb'\bINTERNALDATE "([ 0-9A-Za-z:+-]{1,40})"', head, flags=re.I)
        if size is None or flags is None or date is None:
            raise MailUnavailable
        return Header(
            uid,
            _integer(size[1]),
            data,
            b"\\seen" not in flags[1].lower().split(),
            date[1].decode(),
        )

    def message(self, header: Header) -> bytes:
        if header.size > MAX_MESSAGE:
            raise MailLimit
        _, data = self._fetch(header.uid, "", header.size + 1)
        if len(data) != header.size:
            raise MailUnavailable
        return data


class ImapBackend:
    def __init__(
        self,
        username: str,
        password: str,
        host: str,
        connect: Callable[[str], BoundedIMAP] = BoundedIMAP,
    ) -> None:
        self._username = quoted(username)
        self._password = password
        self._connect = lambda: connect(host)
        self._slots = asyncio.Semaphore(2)
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="hub-mail")
        self._pending: set[asyncio.Task] = set()

    async def run[Result](self, operation: Callable[[Session], Result]) -> Result:
        await self._slots.acquire()
        try:
            future = self._pool.submit(self._run, operation)
        except BaseException:
            self._slots.release()
            raise
        worker = asyncio.create_task(self._collect(future))
        self._pending.add(worker)

        def finished(task: asyncio.Task) -> None:
            self._pending.discard(task)
            if not task.cancelled():
                task.exception()

        worker.add_done_callback(finished)
        return await asyncio.shield(worker)

    async def _collect[Result](self, future: Future[Result]) -> Result:
        try:
            # A bounded, dedicated pool keeps unrelated asyncio work independent.
            # Check completion on the event-loop thread without cross-thread callbacks.
            while not future.done():
                await asyncio.sleep(0.02)
            return future.result()
        finally:
            self._slots.release()

    async def aclose(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
        if self._pending:
            await asyncio.wait(self._pending, timeout=9)

    def _run[Result](self, operation: Callable[[Session], Result]) -> Result:
        client = None
        try:
            client = self._connect()
            client.login(self._username, self._password)
            result = operation(Session(client))
            with suppress(OSError, imaplib.IMAP4.error, MailUnavailable, MailLimit):
                client.logout()
            return result
        except (OSError, imaplib.IMAP4.error, ValueError):
            raise MailUnavailable from None
        finally:
            if client is not None:
                with suppress(OSError):
                    client.shutdown()
