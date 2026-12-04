"""Entry points: read an ``.eml`` or ``.msg`` file, and the messages attached to it."""

from __future__ import annotations

from releasegate_core.records import ExtractionIssue
from releasegate_docai.mail import eml, msg
from releasegate_docai.mail.models import MailError, MailMessage

MAX_ATTACHMENT_DEPTH = 5
"""Attached messages are read this deep; deeper nesting is reported, not followed."""

_MESSAGE_TYPES = frozenset({"message/rfc822", "application/vnd.ms-outlook"})


def _is_outlook(data: bytes, file_name: str | None, content_type: str | None) -> bool:
    """An Outlook item: a compound file named ``.msg`` or typed as Outlook. A compound file
    alone is not enough, because legacy Word and Excel files are compound files too."""
    if not data.startswith(msg.OLE_MAGIC):
        return False
    return (file_name or "").lower().endswith(".msg") or content_type in _MESSAGE_TYPES


def _is_message(data: bytes, file_name: str | None, content_type: str) -> bool:
    name = (file_name or "").lower()
    return (
        content_type in _MESSAGE_TYPES
        or name.endswith((".eml", ".msg"))
        or _is_outlook(data, file_name, content_type)
    )


def _nested(
    data: bytes, file_name: str | None, content_type: str, depth: int, parent: str
) -> tuple[MailMessage | None, ExtractionIssue | None]:
    if not _is_message(data, file_name, content_type):
        return None, None
    if depth > MAX_ATTACHMENT_DEPTH:
        return None, ExtractionIssue(
            doc_id=parent,
            field="attachments",
            reason="too_deep",
            detail=f"{file_name or 'an attached message'} is nested more than "
            f"{MAX_ATTACHMENT_DEPTH} messages deep",
        )
    try:
        return _read(data, file_name, None, depth, parent, content_type), None
    except MailError as error:
        return None, ExtractionIssue(
            doc_id=parent,
            field="attachments",
            reason="unreadable_message",
            detail=f"{file_name or 'an attached message'}: {error}",
        )


def _read(
    data: bytes,
    file_name: str | None,
    doc_id: str | None,
    depth: int,
    parent: str | None,
    content_type: str | None = None,
) -> MailMessage:
    reader = msg.parse if _is_outlook(data, file_name, content_type) else eml.parse
    return reader(
        data, file_name=file_name, doc_id=doc_id, depth=depth, parent=parent, nested=_nested
    )


def parse_eml(
    data: bytes, *, file_name: str | None = None, doc_id: str | None = None
) -> MailMessage:
    """Read an ``.eml`` file.

    ``doc_id`` defaults to the content id of the bytes (``doc_`` plus the sha256 prefix),
    so the same message always gets the same id. Raises :class:`MailError` when the bytes
    carry none of the headers an email has. Attachments are extracted, each linked to its
    parent, and attached messages (``.eml`` or ``.msg``) are parsed too.
    """
    return eml.parse(data, file_name=file_name, doc_id=doc_id, depth=0, parent=None, nested=_nested)


def parse_msg(
    data: bytes, *, file_name: str | None = None, doc_id: str | None = None
) -> MailMessage:
    """Read an Outlook ``.msg`` file; raises :class:`MailError` when it is not one."""
    return msg.parse(data, file_name=file_name, doc_id=doc_id, depth=0, parent=None, nested=_nested)


def parse_mail(
    data: bytes, *, file_name: str | None = None, doc_id: str | None = None
) -> MailMessage:
    """Read either format: an Outlook compound file as ``.msg``, anything else as ``.eml``."""
    if data.startswith(msg.OLE_MAGIC):
        return parse_msg(data, file_name=file_name, doc_id=doc_id)
    return parse_eml(data, file_name=file_name, doc_id=doc_id)


__all__ = ["MAX_ATTACHMENT_DEPTH", "parse_eml", "parse_mail", "parse_msg"]
