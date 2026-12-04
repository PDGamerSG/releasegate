"""Outlook items (``.msg``), read with python-oxmsg.

An Outlook item that arrived over SMTP keeps the internet headers it came with
(``PidTagTransportMessageHeaders``). Those are read exactly like an ``.eml`` file's, so
the ``Date`` keeps its original UTC offset and both formats give the same fields.

An item that never crossed SMTP (a draft, or mail inside one Exchange organization) has
no such headers. Its fields then come from MAPI properties, and ``headers`` holds those
property values so that a citation can still quote them. Its date comes from
``PidTagClientSubmitTime``, which Outlook stores in UTC, so it is exact; it is shown in
UTC because the sender's own offset is not recorded.
"""

from __future__ import annotations

import email
import hashlib
from dataclasses import dataclass
from datetime import datetime
from email import policy
from email.utils import format_datetime, formataddr

from oxmsg import Message

from releasegate_core.ids import content_id
from releasegate_core.records import ExtractionIssue
from releasegate_docai.mail.eml import CITED_HEADERS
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

OLE_MAGIC = bytes.fromhex("d0cf11e0a1b11ae1")
"""First bytes of a Compound File Binary container, which ``.msg`` files are."""

PID_TRANSPORT_MESSAGE_HEADERS = 0x007D
PID_SUBJECT = 0x0037
PID_SENDER_NAME = 0x0C1A
PID_SENDER_EMAIL_ADDRESS = 0x0C1F
PID_SENDER_SMTP_ADDRESS = 0x5D01
PID_CLIENT_SUBMIT_TIME = 0x0039
PID_INTERNET_MESSAGE_ID = 0x1035
PID_INTERNET_REFERENCES = 0x1039
PID_IN_REPLY_TO_ID = 0x1042
PID_RECIPIENT_TYPE = 0x0C15
RECIPIENT_TO = 1
RECIPIENT_CC = 2


@dataclass(frozen=True, slots=True)
class OutlookRecipient:
    address: str
    name: str = ""
    kind: int | None = None
    """``PidTagRecipientType``: 1 for To, 2 for Cc, 3 for Bcc."""


@dataclass(frozen=True, slots=True)
class OutlookAttachment:
    data: bytes | None
    """``None`` when the attachment is a link or an embedded item, not a stored file."""
    file_name: str | None = None
    mime_type: str | None = None


@dataclass(frozen=True, slots=True)
class OutlookItem:
    """The MAPI properties this reader uses, read once from the compound file."""

    transport_headers: str | None = None
    subject: str | None = None
    sender_name: str | None = None
    sender_address: str | None = None
    submitted: datetime | None = None
    """``PidTagClientSubmitTime``, in UTC."""
    message_id: str | None = None
    in_reply_to: str | None = None
    references: str | None = None
    body: str | None = None
    html_body: str | None = None
    recipients: tuple[OutlookRecipient, ...] = ()
    attachments: tuple[OutlookAttachment, ...] = ()


def load_item(data: bytes) -> OutlookItem:
    """Open the bytes as an Outlook item, or raise :class:`MailError`."""
    if not data.startswith(OLE_MAGIC):
        raise MailError("not an Outlook item: the file is not a compound file")
    try:
        message = Message.load(data)
        props = message.properties
        return OutlookItem(
            transport_headers=props.str_prop_value(PID_TRANSPORT_MESSAGE_HEADERS),
            subject=props.str_prop_value(PID_SUBJECT),
            sender_name=props.str_prop_value(PID_SENDER_NAME),
            sender_address=props.str_prop_value(PID_SENDER_SMTP_ADDRESS)
            or props.str_prop_value(PID_SENDER_EMAIL_ADDRESS),
            submitted=props.date_prop_value(PID_CLIENT_SUBMIT_TIME),
            message_id=props.str_prop_value(PID_INTERNET_MESSAGE_ID),
            in_reply_to=props.str_prop_value(PID_IN_REPLY_TO_ID),
            references=props.str_prop_value(PID_INTERNET_REFERENCES),
            body=message.body,
            html_body=message.html_body,
            recipients=tuple(
                OutlookRecipient(
                    address=recipient.email_address,
                    name=recipient.name,
                    kind=recipient.properties.int_prop_value(PID_RECIPIENT_TYPE),
                )
                for recipient in message.recipients
            ),
            attachments=tuple(
                OutlookAttachment(
                    data=attachment.file_bytes,
                    file_name=attachment.file_name,
                    mime_type=attachment.mime_type,
                )
                for attachment in message.attachments
            ),
        )
    except Exception as error:  # the reader raises many types on a damaged container
        raise MailError(f"not a readable Outlook item: {error}") from error


def _addresses(item: OutlookItem, kind: int) -> str | None:
    printed = [
        formataddr((recipient.name, recipient.address))
        for recipient in item.recipients
        if "@" in recipient.address and recipient.kind == kind
    ]
    return ", ".join(printed) or None


def item_headers(item: OutlookItem) -> dict[str, str]:
    """Header values for the item: its transport headers when it has them, else values
    taken from its MAPI properties under the same header names."""
    if item.transport_headers and item.transport_headers.strip():
        parsed = email.message_from_string(item.transport_headers, policy=policy.default)
        return raw_headers(parsed)
    sent = item.submitted
    sender = item.sender_address
    values = {
        "message-id": item.message_id,
        "date": format_datetime(sent) if sent is not None and sent.tzinfo is not None else None,
        "from": formataddr((item.sender_name or "", sender)) if sender and "@" in sender else None,
        "to": _addresses(item, RECIPIENT_TO),
        "cc": _addresses(item, RECIPIENT_CC),
        "subject": item.subject,
        "in-reply-to": item.in_reply_to,
        "references": item.references,
    }
    return {key: value for key, value in values.items() if value}


def item_body(item: OutlookItem, doc_id: str) -> tuple[MailBody, list[ExtractionIssue]]:
    """The plain body when the item has one, else text from the HTML body."""
    text = (item.body or "").replace("\r\n", "\n").replace("\r", "\n")
    source = BodySource.PLAIN
    if not text.strip() and item.html_body:
        text = html_to_text(item.html_body)
        source = BodySource.HTML
    if not text.strip():
        empty = ExtractionIssue(doc_id=doc_id, field="body", reason="missing")
        return MailBody(source=BodySource.NONE), [empty]
    return MailBody(source=source, text=text, new_spans=new_spans(text)), []


def _attachments(
    item: OutlookItem, doc_id: str, depth: int, nested: NestedReader
) -> tuple[list[MailAttachment], list[ExtractionIssue]]:
    found: list[MailAttachment] = []
    issues: list[ExtractionIssue] = []
    for attachment in item.attachments:
        raw = attachment.data
        if raw is None:
            issues.append(
                ExtractionIssue(
                    doc_id=doc_id,
                    field="attachments",
                    reason="not_by_value",
                    detail=f"{attachment.file_name or 'an attachment'} is linked or embedded, "
                    "not stored as a file",
                )
            )
            continue
        content_type = attachment.mime_type or "application/octet-stream"
        attached, issue = nested(raw, attachment.file_name, content_type, depth + 1, doc_id)
        if issue is not None:
            issues.append(issue)
        found.append(
            MailAttachment(
                parent_doc_id=doc_id,
                file_name=attachment.file_name,
                content_type=content_type,
                sha256=hashlib.sha256(raw).hexdigest(),
                size=len(raw),
                data=raw,
                message=attached,
            )
        )
    return found, issues


def from_item(
    item: OutlookItem,
    data: bytes,
    *,
    file_name: str | None,
    doc_id: str | None,
    depth: int,
    parent: str | None,
    nested: NestedReader,
) -> MailMessage:
    """Build the message from an opened Outlook item and the file's bytes."""
    sha256 = hashlib.sha256(data).hexdigest()
    doc_id = doc_id or content_id(sha256)
    headers = item_headers(item)
    fields = read_header_fields(headers, doc_id)
    body, body_issues = item_body(item, doc_id)
    attachments, attachment_issues = _attachments(item, doc_id, depth, nested)
    return MailMessage(
        doc_id=doc_id,
        sha256=sha256,
        format=MailFormat.MSG,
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


def parse(
    data: bytes,
    *,
    file_name: str | None,
    doc_id: str | None,
    depth: int,
    parent: str | None,
    nested: NestedReader,
) -> MailMessage:
    """Read an ``.msg`` file; :func:`releasegate_docai.mail.parse_msg` is the public entry."""
    item = load_item(data)
    return from_item(
        item, data, file_name=file_name, doc_id=doc_id, depth=depth, parent=parent, nested=nested
    )


__all__ = [
    "OLE_MAGIC",
    "OutlookAttachment",
    "OutlookItem",
    "OutlookRecipient",
    "from_item",
    "item_body",
    "item_headers",
    "parse",
]
