"""RFC 5322 / MIME messages (``.eml``), read with the standard library.

The standard library parser (``email.policy.default``) is lenient: it records defects
instead of raising. Header values are read from the raw header text and decoded here, so
a malformed header degrades to an issue on that one field instead of failing the whole
message.
"""

from __future__ import annotations

import email
import hashlib
from email import policy
from email.message import EmailMessage, Message

from releasegate_core.ids import content_id
from releasegate_core.records import ExtractionIssue
from releasegate_docai.mail.headers import raw_headers, read_header_fields
from releasegate_docai.mail.html_text import html_to_text
from releasegate_docai.mail.models import (
    BodySource,
    MailAttachment,
    MailBody,
    MailError,
    MailFormat,
    MailMessage,
    NestedReader,
)
from releasegate_docai.mail.quotes import new_spans

CITED_HEADERS = (
    "message-id",
    "date",
    "from",
    "to",
    "cc",
    "subject",
    "in-reply-to",
    "references",
)
"""Headers kept verbatim on the message, so that they can be quoted in a citation."""
_MAIL_HEADERS = frozenset({"from", "date", "message-id", "subject", "to"})


def _part_text(part: Message) -> tuple[str, str | None]:
    """The decoded text of a part and, if its charset was unknown, that charset's name."""
    payload = part.get_payload(decode=True)
    data = payload if isinstance(payload, bytes) else b""
    charset = part.get_content_charset() or "us-ascii"
    try:
        text = data.decode(charset, errors="replace")
        unknown = None
    except LookupError:
        text = data.decode("utf-8", errors="replace")
        unknown = charset
    return text.replace("\r\n", "\n").replace("\r", "\n"), unknown


def read_body(message: EmailMessage, doc_id: str) -> tuple[MailBody, list[ExtractionIssue]]:
    """The body text: ``text/plain`` when there is one, else text from ``text/html``."""
    part = message.get_body(preferencelist=("plain", "html"))
    if part is None:
        missing = ExtractionIssue(doc_id=doc_id, field="body", reason="missing")
        return MailBody(source=BodySource.NONE), [missing]
    issues: list[ExtractionIssue] = []
    text, unknown = _part_text(part)
    if unknown is not None:
        issues.append(
            ExtractionIssue(
                doc_id=doc_id,
                field="body",
                reason="unknown_charset",
                detail=f"charset {unknown!r} is unknown; read as UTF-8 with replacements",
            )
        )
    source = BodySource.PLAIN
    if part.get_content_subtype() == "html":
        source = BodySource.HTML
        text = html_to_text(text)
    if not text.strip():
        issues.append(ExtractionIssue(doc_id=doc_id, field="body", reason="empty"))
    return MailBody(source=source, text=text, new_spans=new_spans(text)), issues


def _attachments(
    message: EmailMessage, doc_id: str, depth: int, nested: NestedReader
) -> tuple[list[MailAttachment], list[ExtractionIssue]]:
    """Every attachment, linked to this message; attached messages are parsed too."""
    found: list[MailAttachment] = []
    issues: list[ExtractionIssue] = []
    for part in message.iter_attachments():
        content_type = part.get_content_type()
        if content_type == "message/rfc822":
            inner = part.get_payload(0) if part.is_multipart() else None
            raw = inner.as_bytes() if isinstance(inner, Message) else b""
        else:
            payload = part.get_payload(decode=True)
            raw = payload if isinstance(payload, bytes) else b""
        name = part.get_filename()
        attached, issue = nested(raw, name, content_type, depth + 1, doc_id)
        if issue is not None:
            issues.append(issue)
        found.append(
            MailAttachment(
                parent_doc_id=doc_id,
                file_name=name,
                content_type=content_type,
                sha256=hashlib.sha256(raw).hexdigest(),
                size=len(raw),
                data=raw,
                message=attached,
            )
        )
    return found, issues


def parse(
    data: bytes,
    *,
    file_name: str | None,
    doc_id: str | None,
    depth: int,
    parent: str | None,
    nested: NestedReader,
) -> MailMessage:
    """Read an ``.eml`` file; :func:`releasegate_docai.mail.parse_eml` is the public entry.

    Raises :class:`MailError` when the bytes carry none of the headers an email has.
    """
    sha256 = hashlib.sha256(data).hexdigest()
    doc_id = doc_id or content_id(sha256)
    message = email.message_from_bytes(data, policy=policy.default)
    headers = raw_headers(message)
    if not _MAIL_HEADERS & headers.keys():
        raise MailError("not an email message: no From, Date, Message-ID, Subject or To header")
    fields = read_header_fields(headers, doc_id)
    body, body_issues = read_body(message, doc_id)
    attachments, attachment_issues = _attachments(message, doc_id, depth, nested)
    return MailMessage(
        doc_id=doc_id,
        sha256=sha256,
        format=MailFormat.EML,
        file_name=file_name,
        message_id=fields.message_id,
        in_reply_to=fields.in_reply_to,
        references=fields.references,
        subject=fields.subject,
        sender=fields.sender,
        to=fields.to,
        cc=fields.cc,
        sent=fields.sent,
        headers={k: v for k, v in headers.items() if k in CITED_HEADERS},
        body=body,
        synthetic_data=headers.get("x-synthetic-data", "").strip().lower() == "true",
        issues=[*fields.issues, *body_issues, *attachment_issues],
        attachments=attachments,
        parent_id=parent,
    )


__all__ = ["CITED_HEADERS", "parse", "read_body"]
