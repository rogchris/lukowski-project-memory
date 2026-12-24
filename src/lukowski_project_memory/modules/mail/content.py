"""Extract bounded data from untrusted MIME without rendering or fetching content."""

import re
import unicodedata
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from html.parser import HTMLParser

from .imap import MailLimit, MailUnavailable

MAX_PARTS = 64
MAX_DEPTH = 8
MAX_ATTACHMENT = 64 * 1024
_HIDDEN = {"script", "style", "head", "template", "iframe", "object", "svg", "math"}
_BLOCK = set(
    "address article blockquote br dd div dl dt footer h1 h2 h3 h4 h5 h6 header hr li main ol p "
    "pre section table td th tr ul".split()
)
# Untrusted charset labels cannot select arbitrary Python codecs.
_CHARSETS = {"utf-8", "ascii", "us-ascii", "iso-8859-1", "iso-8859-15", "windows-1252"}


class _TolerantPolicy(policy.EmailPolicy):
    """Keep the raw value when the standard parser crashes on a malformed header."""

    def header_fetch_parse(self, name: str, value: str) -> str:
        try:
            return super().header_fetch_parse(name, value)
        except Exception:
            return "".join(value.splitlines())


_POLICY = _TolerantPolicy()


class UnsupportedAttachment(Exception):
    """The selected attachment is outside the text-only policy."""


class HtmlText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hidden: list[str] = []
        self.fragments: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "body" and self.hidden == ["head"]:
            # HTML allows the closing head tag to be omitted.
            self.hidden.clear()
        if tag in _HIDDEN:
            self.hidden.append(tag)
        elif not self.hidden and tag in _BLOCK:
            self.fragments.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self.hidden and tag == self.hidden[-1]:
            self.hidden.pop()
        elif not self.hidden and tag in _BLOCK:
            self.fragments.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.fragments.append(data)


def clean(text: str, *, multiline: bool = True) -> str:
    allowed = "\t\n\r" if multiline else ""
    return (
        "".join(
            char if char in allowed or not unicodedata.category(char).startswith("C") else " "
            for char in text
        )
        .replace("\r\n", "\n")
        .replace("\r", "\n")
    )


def parse(raw: bytes, *, headers_only: bool = False) -> EmailMessage:
    parts = 0

    def factory(*args, **kwargs) -> EmailMessage:
        nonlocal parts
        parts += 1
        if parts > MAX_PARTS:
            raise MailLimit
        return EmailMessage(*args, **kwargs)

    try:
        message = BytesParser(_class=factory, policy=_POLICY).parsebytes(
            raw,
            headersonly=headers_only,
        )
        if not headers_only:
            _check_depth(message, 1)
        return message
    except (ValueError, RecursionError):
        raise MailUnavailable from None


def _check_depth(part: EmailMessage, depth: int) -> None:
    if depth > MAX_DEPTH:
        raise MailLimit
    for child in part.iter_parts():
        _check_depth(child, depth + 1)


def header_value(message: EmailMessage, name: str) -> str:
    return clean(", ".join(str(item) for item in message.get_all(name, [])), multiline=False)


def attachments(message: EmailMessage) -> list[tuple[str, EmailMessage]]:
    found = []

    def visit(part: EmailMessage, path: str) -> None:
        explicit = part.get_content_disposition() == "attachment" or part.get_filename()
        if explicit or (
            not part.is_multipart() and part.get_content_type() not in ("text/plain", "text/html")
        ):
            found.append((path, part))
        elif part.get_content_maintype() == "multipart":
            for index, child in enumerate(part.iter_parts(), 1):
                visit(child, f"{path}.{index}" if path else str(index))

    if (
        message.get_content_maintype() == "multipart"
        and not message.get_filename()
        and (message.get_content_disposition() != "attachment")
    ):
        for index, child in enumerate(message.iter_parts(), 1):
            visit(child, str(index))
    else:
        visit(message, "1")
    return found


def _decode(part: EmailMessage, *, strict: bool = False) -> str:
    payload = part.get_payload(decode=True)
    if not isinstance(payload, bytes):
        raise UnsupportedAttachment
    charset = part.get_content_charset() or ("ascii" if strict else "utf-8")
    if strict:
        if part.defects:
            raise UnsupportedAttachment
        if len(payload) > MAX_ATTACHMENT:
            raise MailLimit
        if charset.lower() not in _CHARSETS:
            raise UnsupportedAttachment
        try:
            text = payload.decode(charset)
        except UnicodeError:
            raise UnsupportedAttachment from None
        if clean(text) != text.replace("\r\n", "\n").replace("\r", "\n"):
            raise UnsupportedAttachment
        return clean(text)

    if charset.lower() not in _CHARSETS:
        charset = "utf-8"
    return clean(payload.decode(charset, errors="replace"))


def body_text(message: EmailMessage) -> str:
    def extract(part: EmailMessage) -> str:
        if part.get_content_disposition() == "attachment" or part.get_filename():
            return ""
        mime = part.get_content_type()
        if mime == "multipart/alternative":
            children = list(part.iter_parts())
            for content_type in ("text/plain", "text/html"):
                for child in children:
                    if child.get_content_type() == content_type:
                        text = extract(child)
                        if text.strip():
                            return text
            # HTML with inline images is commonly nested in multipart/related.
            for child in children:
                if child.get_content_maintype() == "multipart":
                    text = extract(child)
                    if text.strip():
                        return text
            return ""
        if part.get_content_maintype() == "multipart":
            return "\n".join(filter(None, (extract(child) for child in part.iter_parts())))
        if mime == "text/plain":
            return _decode(part)
        if mime == "text/html":
            parser = HtmlText()
            parser.feed(_decode(part))
            parser.close()
            return "".join(parser.fragments)
        return ""

    return re.sub(r"\n{3,}", "\n\n", extract(message)).strip()


def attachment_text(part: EmailMessage) -> str:
    declaration = part["Content-Type"]
    if (
        declaration is None
        or not hasattr(declaration, "defects")
        or declaration.defects
        or declaration.maintype != "text"
        or declaration.subtype != "plain"
        or len(part.get_all("Content-Type")) != 1
        or len(part.get_all("Content-Transfer-Encoding", [])) > 1
        or part.get("Content-Transfer-Encoding", "").lower()
        not in {
            "",
            "7bit",
            "8bit",
            "base64",
            "quoted-printable",
        }
    ):
        raise UnsupportedAttachment
    return _decode(part, strict=True)


def safe_filename(value: str | None) -> str:
    name = clean(value or "", multiline=False).replace("\\", "/").rsplit("/", 1)[-1].strip()
    return name[:120] if name not in ("", ".", "..") else "attachment"
