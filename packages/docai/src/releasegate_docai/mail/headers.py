"""Header values: dates with their time zones, addresses, message ids and subjects.

These functions are shared by the ``.eml`` and ``.msg`` readers, so both formats give the
same answer for the same header text.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from email.errors import HeaderParseError
from email.header import decode_header, make_header
from email.message import Message
from email.utils import getaddresses, parsedate_to_datetime

from releasegate_core.records import ExtractionIssue
from releasegate_docai.mail.models import MailAddress

_FOLD = re.compile(r"\r?\n(?=[ \t])")
_SURROGATE = re.compile(r"[\udc80-\udcff]")
_MESSAGE_ID = re.compile(r"<\s*([^<>\s]+?)\s*>")
_BARE_ID = re.compile(r"^[^<>\s@]+@[^<>\s@]+$")
_REPLY_PREFIX = re.compile(
    r"^\s*(?:re|fw|fwd|aw|wg|sv|vs|antw|tr|rv)\s*(?:\[\d+\]|\(\d+\))?\s*[:：]\s*",  # noqa: RUF001 - the full-width colon of CJK mail clients
    re.IGNORECASE,
)
"""``Re:``, ``FW:``, ``Fwd:``, ``RE[2]:`` and their German, Nordic, Dutch, French and
Spanish forms."""
_TAG_PREFIX = re.compile(r"^\s*\[[^\]]{1,40}\]\s*")
"""A bracketed tag such as ``[EXTERNAL]`` that a mail gateway adds."""


def unfold(value: str) -> str:
    """A header value on one line (RFC 5322 §2.2.3), trimmed.

    Raw 8-bit bytes in a header (not allowed, but common) reach Python as surrogate
    escapes; they are decoded as UTF-8 here so the value is printable text.
    """
    if _SURROGATE.search(value):
        value = value.encode("utf-8", "surrogateescape").decode("utf-8", "replace")
    return _FOLD.sub("", value).strip()


def decode_words(value: str) -> str:
    """Decode RFC 2047 encoded words (``=?utf-8?q?...?=``); text that is not encoded is kept."""
    try:
        return str(make_header(decode_header(value)))
    except (HeaderParseError, LookupError, UnicodeDecodeError, ValueError):
        return value


def raw_headers(message: Message) -> dict[str, str]:
    """The first value of each header, keyed in lower case, unfolded and decoded."""
    values: dict[str, str] = {}
    for name, value in message.raw_items():
        key = name.lower()
        if key not in values:
            values[key] = decode_words(unfold(str(value)))
    return values


@dataclass(frozen=True)
class DateReading:
    """A ``Date`` header read without guessing.

    ``value`` is set only when the header names its UTC offset (or a zone that RFC 5322
    defines, such as ``GMT`` or ``EST``). Otherwise ``reason`` says why it is missing.
    """

    value: datetime | None
    reason: str | None = None
    """``missing``, ``no_timezone`` or ``unreadable``."""


def read_date(text: str | None) -> DateReading:
    """Read a ``Date`` header, keeping the offset it was written with.

    RFC 5322 dates come first; an ISO 8601 date (some export tools write one) is the
    fallback. A date with no zone, the ``-0000`` "unknown zone" marker or a zone name that
    is not defined (``IST`` could be India, Israel or Ireland) is ``no_timezone``.
    """
    if text is None or not text.strip():
        return DateReading(None, "missing")
    value = text.strip()
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError, OverflowError):
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            return DateReading(None, "unreadable")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return DateReading(None, "no_timezone")
    return DateReading(parsed)


def read_addresses(text: str | None) -> list[MailAddress]:
    """Addresses in a ``From``, ``To`` or ``Cc`` value; malformed entries are skipped."""
    if text is None or not text.strip():
        return []
    addresses: list[MailAddress] = []
    for name, address in getaddresses([unfold(text)]):
        if not address or "@" not in address:
            continue
        display = decode_words(name).strip() or None
        addresses.append(MailAddress(address=address.strip(), name=display))
    return addresses


def read_message_ids(text: str | None) -> list[str]:
    """Message ids in a ``References`` or ``In-Reply-To`` value, without angle brackets.

    Comments and other text around the ids (some clients append "(John's message of ...)")
    are ignored. A bare ``local@domain`` without brackets is accepted too.
    """
    if text is None:
        return []
    value = unfold(text)
    ids = _MESSAGE_ID.findall(value)
    if ids:
        return list(dict.fromkeys(ids))
    return [value] if _BARE_ID.match(value) else []


def read_message_id(text: str | None) -> str | None:
    ids = read_message_ids(text)
    return ids[0] if ids else None


def _strip_prefixes(subject: str) -> tuple[str, bool]:
    """The subject without leading prefixes and tags, and whether a reply prefix was among them."""
    value = subject
    replied = False
    while True:
        reply = _REPLY_PREFIX.match(value)
        tag = None if reply else _TAG_PREFIX.match(value)
        match = reply or tag
        if match is None:
            return value, replied
        replied = replied or reply is not None
        value = value[match.end() :]


def has_reply_prefix(subject: str | None) -> bool:
    """True when the subject says it answers or forwards another message (``Re:``, ``FW:``)."""
    return _strip_prefixes(subject or "")[1]


def thread_subject(subject: str | None) -> str:
    """A subject with reply and forward prefixes and ``[tags]`` removed, for grouping.

    ``"RE: Fwd: [EXTERNAL] SWGR-B release"`` and ``"SWGR-B release"`` give the same value.
    """
    return " ".join(_strip_prefixes(subject or "")[0].split()).casefold()


@dataclass(frozen=True)
class HeaderFields:
    """The message fields that come from headers, with the issues met reading them."""

    message_id: str | None
    in_reply_to: str | None
    references: list[str]
    subject: str | None
    sender: MailAddress | None
    to: list[MailAddress]
    cc: list[MailAddress]
    sent: datetime | None
    issues: list[ExtractionIssue]


def read_header_fields(headers: Mapping[str, str], doc_id: str) -> HeaderFields:
    """Read the fields of a message from its header text (keys in lower case).

    A missing or unreadable ``Date``, ``Message-ID`` or ``From`` is an issue on that field;
    the field stays empty.
    """
    issues: list[ExtractionIssue] = []
    date = read_date(headers.get("date"))
    if date.reason is not None:
        issues.append(_issue(doc_id, "date", date.reason, headers.get("date")))
    message_id = read_message_id(headers.get("message-id"))
    if message_id is None:
        issues.append(_issue(doc_id, "message_id", "missing", headers.get("message-id")))
    senders = read_addresses(headers.get("from"))
    if not senders:
        issues.append(_issue(doc_id, "from", "missing", headers.get("from")))
    return HeaderFields(
        message_id=message_id,
        in_reply_to=read_message_id(headers.get("in-reply-to")),
        references=read_message_ids(headers.get("references")),
        subject=headers.get("subject"),
        sender=senders[0] if senders else None,
        to=read_addresses(headers.get("to")),
        cc=read_addresses(headers.get("cc")),
        sent=date.value,
        issues=issues,
    )


def _issue(doc_id: str, field: str, reason: str, detail: str | None) -> ExtractionIssue:
    return ExtractionIssue(doc_id=doc_id, field=field, reason=reason, detail=detail or None)


__all__ = [
    "DateReading",
    "HeaderFields",
    "decode_words",
    "has_reply_prefix",
    "raw_headers",
    "read_addresses",
    "read_date",
    "read_header_fields",
    "read_message_id",
    "read_message_ids",
    "thread_subject",
    "unfold",
]
