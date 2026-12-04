"""Parsed email messages: headers, body text and the issues met while reading them.

A :class:`MailMessage` is what the ``.eml`` and ``.msg`` readers return. It is a parse
result, not a domain record: extractors read it and produce records from
:mod:`releasegate_core.records`, citing the message by its ``doc_id`` and ``sha256``.

Values that could not be read are ``None`` and come with an :class:`ExtractionIssue`,
never with a guess. A ``Date`` header without a time zone, for example, leaves ``sent``
empty, because picking a zone would shift the message by hours and could reorder a
thread or move a delegation window.
"""

from __future__ import annotations

from collections.abc import Callable
from email.utils import formataddr
from enum import StrEnum
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from releasegate_core.records import ExtractionIssue

_SHA256 = r"^[0-9a-f]{64}$"


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class MailError(ValueError):
    """A file could not be read as an email message."""


class MailFormat(StrEnum):
    EML = "eml"
    """RFC 5322 / MIME, as saved by most mail clients."""
    MSG = "msg"
    """Outlook item: a Compound File Binary container of MAPI properties."""


class BodySource(StrEnum):
    """Which part of the message the body text was read from."""

    PLAIN = "text/plain"
    HTML = "text/html"
    """Converted to text; quoted ``<blockquote>`` content is prefixed with ``>``."""
    NONE = "none"


class MailAddress(_Frozen):
    address: Annotated[str, Field(min_length=1)]
    """The address as printed, for example ``b.zielinski@aldermoor.example``."""
    name: str | None = None
    """The display name, decoded from RFC 2047 when encoded."""

    @property
    def display(self) -> str:
        return formataddr((self.name or "", self.address))


class MailBody(_Frozen):
    """The body text of one message.

    ``text`` is the decoded body with ``\\n`` line ends. Citations into the body use the
    locator ``body`` and quote this text verbatim.
    """

    source: BodySource
    text: str = ""
    new_spans: list[tuple[int, int]] = Field(default_factory=list[tuple[int, int]])
    """Character ranges of ``text`` written in this message: quoted replies, forwarded
    headers and signatures are outside them. Citations may only point inside a span."""

    @property
    def new_text(self) -> str:
        """The new text, span by span, separated by blank lines."""
        return "\n\n".join(self.text[a:b] for a, b in self.new_spans)

    def in_new_text(self, start: int, end: int) -> bool:
        """Whether the range ``[start, end)`` of ``text`` lies inside one new span."""
        return any(a <= start and end <= b for a, b in self.new_spans)


class MailMessage(_Frozen):
    """One email message read from a file."""

    doc_id: Annotated[str, Field(min_length=1)]
    sha256: Annotated[str, Field(pattern=_SHA256)]
    format: MailFormat
    file_name: str | None = None
    message_id: str | None = None
    """``Message-ID`` without angle brackets."""
    in_reply_to: str | None = None
    """The message this one answers (``In-Reply-To``), without angle brackets."""
    references: list[str] = Field(default_factory=list[str])
    """``References``, oldest first, without angle brackets."""
    subject: str | None = None
    sender: MailAddress | None = None
    to: list[MailAddress] = Field(default_factory=list[MailAddress])
    cc: list[MailAddress] = Field(default_factory=list[MailAddress])
    sent: AwareDatetime | None = None
    """The ``Date`` header with its original UTC offset. ``None`` when it is missing,
    unreadable or has no time zone; an issue says which."""
    headers: dict[str, str] = Field(default_factory=dict[str, str])
    """Unfolded header values as printed, keyed by lower-case name. Header citations quote
    these (locator ``header:<name>``)."""
    body: MailBody
    synthetic_data: bool = False
    """The message carries ``X-Synthetic-Data: true``."""
    issues: list[ExtractionIssue] = Field(default_factory=list[ExtractionIssue])
    attachments: list[MailAttachment] = Field(default_factory=lambda: list[MailAttachment]())
    parent_id: str | None = None
    """``doc_id`` of the message this one was attached to, for an attached message."""


class MailAttachment(_Frozen):
    """A file attached to a message, linked to its parent. Routed by the pipeline."""

    parent_doc_id: Annotated[str, Field(min_length=1)]
    file_name: str | None = None
    content_type: str
    sha256: Annotated[str, Field(pattern=_SHA256)]
    size: Annotated[int, Field(ge=0)]
    data: bytes = Field(repr=False, exclude=True)
    message: MailMessage | None = None
    """The parsed message, when the attachment is itself an email."""


type NestedReader = Callable[
    [bytes, str | None, str, int, str], tuple[MailMessage | None, ExtractionIssue | None]
]
"""Reads an attachment that may itself be a message: ``(data, file_name, content_type,
depth, parent_doc_id)`` to the parsed message (or ``None``) and an issue, if any."""


__all__ = [
    "BodySource",
    "MailAddress",
    "MailAttachment",
    "MailBody",
    "MailError",
    "MailFormat",
    "MailMessage",
    "NestedReader",
]


MailMessage.model_rebuild()
