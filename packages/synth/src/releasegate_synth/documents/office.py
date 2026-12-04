"""Deterministic office files: spreadsheets and email messages.

Office formats embed timestamps (zip entry times, document creation dates, email Date
headers). Synthetic documents must hash the same on every run, so every timestamp here is
fixed or taken from the scenario.
"""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Sequence
from datetime import datetime
from email.message import EmailMessage
from email.utils import format_datetime, formataddr
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from releasegate_synth.registry import SyntheticPerson

FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)

SYNTHETIC_EMAIL_FOOTER = (
    "--\nSYNTHETIC MESSAGE generated for ReleaseGate evaluation. All names are fictional."
)


_CREATED = re.compile(rb"<dcterms:created [^>]*>([^<]*)</dcterms:created>")
_MODIFIED = re.compile(rb"(<dcterms:modified [^>]*>)[^<]*(</dcterms:modified>)")


def _pin_modified(core: bytes) -> bytes:
    """Set the modified time to the created time. openpyxl stamps the save time."""
    created = _CREATED.search(core)
    if created is None:
        return core
    return _MODIFIED.sub(lambda m: m.group(1) + created.group(1) + m.group(2), core)


def normalize_zip(data: bytes) -> bytes:
    """Rewrite a zip archive (xlsx, docx) with fixed entry times, order and modified date."""
    source = zipfile.ZipFile(io.BytesIO(data))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as target:
        for name in sorted(source.namelist(), key=lambda n: (n != "[Content_Types].xml", n)):
            info = zipfile.ZipInfo(name, date_time=FIXED_ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            content = source.read(name)
            if name == "docProps/core.xml":
                content = _pin_modified(content)
            target.writestr(info, content)
    return out.getvalue()


class Attachment(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    filename: Annotated[str, Field(min_length=1)]
    content: bytes
    mime_type: Literal["application/pdf", "image/jpeg", "application/octet-stream"] = (
        "application/pdf"
    )


class EmailSpec(BaseModel):
    """One email message. Addresses always use the reserved ``.example`` domain."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    synthetic: Literal[True] = True
    message_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9._-]+$")]
    """Local part of the Message-ID; the sender's domain is appended."""
    sent: AwareDatetime
    sender: SyntheticPerson
    to: Annotated[tuple[SyntheticPerson, ...], Field(min_length=1)]
    cc: tuple[SyntheticPerson, ...] = ()
    subject: Annotated[str, Field(min_length=1)]
    body: Annotated[str, Field(min_length=1)]
    in_reply_to: str | None = None
    """Full Message-ID of the message this one answers."""
    references: tuple[str, ...] = ()
    attachments: tuple[Attachment, ...] = ()

    @property
    def full_message_id(self) -> str:
        domain = self.sender.email.split("@", 1)[1]
        return f"<{self.message_id}@{domain}>"


def _address(person: SyntheticPerson) -> str:
    return formataddr((person.name, person.email))


def render_eml(spec: EmailSpec) -> bytes:
    """An RFC 5322 message that the Python standard library can parse back."""
    message = EmailMessage()
    message["Message-ID"] = spec.full_message_id
    message["Date"] = format_datetime(spec.sent)
    message["From"] = _address(spec.sender)
    message["To"] = ", ".join(_address(p) for p in spec.to)
    if spec.cc:
        message["Cc"] = ", ".join(_address(p) for p in spec.cc)
    message["Subject"] = spec.subject
    if spec.in_reply_to is not None:
        message["In-Reply-To"] = spec.in_reply_to
    references: Sequence[str] = spec.references or ((spec.in_reply_to,) if spec.in_reply_to else ())
    if references:
        message["References"] = " ".join(references)
    message["X-Synthetic-Data"] = "true"
    message.set_content(f"{spec.body.rstrip()}\n\n{SYNTHETIC_EMAIL_FOOTER}\n")
    for attachment in spec.attachments:
        main, sub = attachment.mime_type.split("/", 1)
        message.add_attachment(
            attachment.content, maintype=main, subtype=sub, filename=attachment.filename
        )
    if message.is_multipart():
        message.set_boundary(f"=_boundary_{spec.message_id}")
    return message.as_bytes()


def at(year: int, month: int, day: int, hour: int, minute: int, zone: str) -> datetime:
    """A timezone-aware datetime, for readable scenario code."""
    from zoneinfo import ZoneInfo

    return datetime(year, month, day, hour, minute, tzinfo=ZoneInfo(zone))
