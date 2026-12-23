"""Regression cases for untrusted mail data and worker lifetime."""

import asyncio
import threading
from collections.abc import Callable
from email import policy
from email.message import EmailMessage

import pytest

from lukowski_project_memory.modules.mail import cursors
from lukowski_project_memory.modules.mail.content import (
    UnsupportedAttachment,
    attachment_text,
    attachments,
    body_text,
    header_value,
    parse,
)
from lukowski_project_memory.modules.mail.cursors import Cursors, InvalidCursor
from lukowski_project_memory.modules.mail.imap import ImapBackend, MailLimit, Session


def test_mime_depth_and_part_count_are_bounded() -> None:
    def multipart(children: list[EmailMessage]) -> EmailMessage:
        msg = EmailMessage(policy=policy.SMTP)
        msg.make_mixed()
        for child in children:
            msg.attach(child)
        return msg

    plain = EmailMessage(policy=policy.SMTP)
    plain.set_content("synthetic")
    too_deep = plain
    for _ in range(8):
        too_deep = multipart([too_deep])
    with pytest.raises(MailLimit):
        parse(too_deep.as_bytes())
    with pytest.raises(MailLimit):
        parse(multipart([plain] * 64).as_bytes())


@pytest.mark.parametrize(
    "headers",
    [
        b"Content-Type: text/html\r\n\r\n<script>synthetic</script>",
        b"Content-Type: text/plain\r\nContent-Transfer-Encoding: base64\r\n\r\n%%%%",
        b"Content-Type: text/plain; charset=utf-7\r\n\r\nsynthetic",
        b"Content-Type: text/plain\r\n\r\nsynthetic\x00payload",
        b"Content-Type: invalid-type\r\n\r\nsynthetic",
    ],
)
def test_attachment_policy_rejects_malformed_and_unsafe_content(headers: bytes) -> None:
    with pytest.raises(UnsupportedAttachment):
        attachment_text(parse(headers))


def test_html_and_embedded_message_are_not_rendered_or_followed() -> None:
    message = parse(
        b"Content-Type: multipart/mixed; boundary=example\r\n\r\n"
        b"--example\r\nContent-Type: text/html\r\n\r\n"
        b'<p>visible</p><iframe src="https://synthetic.invalid">hidden</iframe>\r\n'
        b"--example\r\nContent-Type: message/rfc822\r\n\r\n"
        b"Subject: nested\r\n\r\nnested disclosure\r\n--example--\r\n"
    )
    assert body_text(message) == "visible"


def test_cursor_expires_and_is_bound_to_query_actor_and_operation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cursors.time, "time", lambda: 1000)
    signer = Cursors(b"synthetic-cursor-test-material")
    binding = signer.binding("actor", "query", False)
    start = signer.start(12, 100)
    token = signer.encode(start, binding)
    assert signer.decode(token, binding) == start
    for altered in (
        signer.binding("other actor", "query", False),
        signer.binding("actor", "altered query", False),
        signer.binding("actor", "query", True),
    ):
        with pytest.raises(InvalidCursor):
            signer.decode(token, altered)
    monkeypatch.setattr(cursors.time, "time", lambda: 1300)
    with pytest.raises(InvalidCursor):
        signer.decode(token, binding)


def test_cancellation_keeps_worker_slot_until_blocking_io_stops(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release = threading.Event()
    entered = 0

    def fake_run(_: ImapBackend, operation: Callable[[Session], int]) -> int:
        nonlocal entered
        entered += 1
        if not release.wait(3):
            raise TimeoutError
        return 7

    async def run() -> None:
        backend = ImapBackend("synthetic", "synthetic", "mail.example.invalid")
        first = asyncio.create_task(backend.run(lambda _: 7))
        second = asyncio.create_task(backend.run(lambda _: 7))
        third = None
        try:
            async with asyncio.timeout(1):
                while entered < 2:
                    await asyncio.sleep(0.01)
            first.cancel()
            with pytest.raises(asyncio.CancelledError):
                await first
            third = asyncio.create_task(backend.run(lambda _: 7))
            await asyncio.sleep(0.06)
            assert entered == 2 and not third.done()
            release.set()
            assert await second == 7
            assert await third == 7
            assert entered == 3
        finally:
            release.set()
            await backend.aclose()

    monkeypatch.setattr(ImapBackend, "_run", fake_run)
    asyncio.run(asyncio.wait_for(run(), 5))


@pytest.mark.parametrize(
    "value", [b":[ '@;::=?,>*[", b"(<a>?=[)\t\t:*", b"%@[)a", b"=41=?utf-8?b?@[\t"]
)
def test_malformed_address_headers_do_not_crash(value: bytes) -> None:
    message = parse(b"From: " + value + b"\r\nSubject: ok\r\n\r\n", headers_only=True)
    assert header_value(message, "From")
    assert header_value(message, "Subject") == "ok"


def test_malformed_content_headers_do_not_crash() -> None:
    value = b".:=?utf-8?q?)*:>*>;iso-8859-1*"
    message = parse(b"Content-Type: " + value + b"\r\nContent-Disposition: " + value + b"\r\n\r\nx")
    body_text(message)
    attachments(message)
    with pytest.raises(UnsupportedAttachment):
        attachment_text(message)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            b"Content-Type: multipart/alternative; boundary=a\r\n\r\n--a\r\n"
            b"Content-Type: multipart/related; boundary=b\r\n\r\n--b\r\n"
            b"Content-Type: text/html\r\n\r\n<p>visible</p>\r\n--b--\r\n--a--\r\n",
            "visible",
        ),
        (
            b"Content-Type: multipart/alternative; boundary=a\r\n\r\n--a\r\n"
            b"Content-Type: text/plain\r\n\r\n \r\n--a\r\n"
            b"Content-Type: text/html\r\n\r\n<p>visible</p>\r\n--a--\r\n",
            "visible",
        ),
        (
            b"Content-Type: text/html\r\n\r\n<head><title>hidden</title><body>visible",
            "visible",
        ),
        (b"Content-Type: text/html\r\n\r\n<h3>One</h3>Two<hr>Three", "One\nTwo\nThree"),
        (b"Content-Type: text/plain; charset=iso-8859-15\r\n\r\nM\xfcller 5 \xa4", "Müller 5 €"),
    ],
)
def test_common_mail_bodies_are_extracted(raw: bytes, expected: str) -> None:
    assert body_text(parse(raw)) == expected
