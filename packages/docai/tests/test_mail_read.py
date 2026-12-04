from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.policy import SMTP
from pathlib import Path

import pytest

from releasegate_docai.mail import (
    MAX_ATTACHMENT_DEPTH,
    BodySource,
    MailError,
    MailFormat,
    parse_eml,
    parse_mail,
    parse_msg,
)
from releasegate_docai.mail import msg as outlook
from releasegate_docai.mail.read import _nested  # pyright: ignore[reportPrivateUsage]

from .conftest import DATA, document

SYNTHETIC_EMAILS = sorted(DATA.rglob("*.eml"))


def _email(body: str = "Release approved.", **headers: str) -> EmailMessage:
    message = EmailMessage(policy=SMTP)
    defaults = {
        "Message-ID": "<m1@varrowby.example>",
        "Date": "Tue, 01 Dec 2026 14:10:00 +0530",
        "From": "Orla Ugarte <o.ugarte@varrowby.example>",
        "To": "Bram Eskildsen <b.eskildsen@pennerley.example>",
        "Subject": "SWGR-B release",
    }
    given = {name.replace("_", "-"): value for name, value in headers.items()}
    for name, value in {**defaults, **given}.items():
        message[name] = value
    message.set_content(body)
    return message


def test_a_synthetic_reply_is_read_with_headers_and_new_text() -> None:
    message = parse_eml(
        document("ALPHA/SWBD-1/swbd-1-comment-1-2.eml"), file_name="swbd-1-comment-1-2.eml"
    )
    assert message.format is MailFormat.EML
    assert message.message_id == (
        "alpha-swbd-1-swbd-1-comment-1-2@aldermoor-consulting-engineers.example"
    )
    assert message.in_reply_to == (
        "alpha-swbd-1-swbd-1-comment-1-1@glenwarrick-delivery-group.example"
    )
    assert message.sender is not None
    assert message.sender.name == "Bram Zielinski"
    assert message.sent == datetime(2026, 8, 24, 3, 40, tzinfo=UTC)
    assert message.sent is not None
    assert message.sent.utcoffset() == timedelta(hours=5, minutes=30)
    assert message.synthetic_data is True
    assert message.body.source is BodySource.PLAIN
    assert "The comment remains open." in message.body.new_text
    assert "trip unit is adjustable" in message.body.text
    assert "trip unit is adjustable" not in message.body.new_text
    assert message.headers["subject"] == "Re: SWBD-1 comment 1, main breaker trip"
    assert message.issues == []


def test_doc_id_is_the_content_id_unless_given() -> None:
    data = _email().as_bytes()
    digest = hashlib.sha256(data).hexdigest()
    assert parse_eml(data).sha256 == digest
    assert parse_eml(data).doc_id == parse_eml(data).doc_id
    assert parse_eml(data, doc_id="doc_given").doc_id == "doc_given"


@pytest.mark.parametrize("path", SYNTHETIC_EMAILS, ids=lambda p: p.name)
def test_every_synthetic_email_reads_without_issues(path: Path) -> None:
    message = parse_mail(path.read_bytes(), file_name=path.name)
    assert message.issues == []
    assert message.sent is not None
    assert message.synthetic_data is True
    assert message.body.new_spans, "every synthetic message says something new"
    for start, end in message.body.new_spans:
        chunk = message.body.text[start:end]
        assert not any(line.lstrip().startswith(">") for line in chunk.splitlines())
        assert "SYNTHETIC MESSAGE generated" not in chunk
        assert " wrote:" not in chunk


def test_a_date_without_a_zone_is_an_issue() -> None:
    message = parse_eml(_email(Date="Tue, 01 Dec 2026 14:10:00").as_bytes())
    assert message.sent is None
    assert [(i.field, i.reason) for i in message.issues] == [("date", "no_timezone")]


def test_an_html_only_body_is_converted_and_its_quote_marked() -> None:
    message = EmailMessage(policy=SMTP)
    message["From"] = "o.ugarte@varrowby.example"
    message["Date"] = "Tue, 01 Dec 2026 14:10:00 +0000"
    message["Message-ID"] = "<h1@varrowby.example>"
    message.set_content(
        "<p>Comment 1 remains open.</p><blockquote>Close comment 1?</blockquote>",
        subtype="html",
    )
    parsed = parse_eml(message.as_bytes())
    assert parsed.body.source is BodySource.HTML
    assert parsed.body.new_text == "Comment 1 remains open."


def test_bytes_that_are_not_an_email_are_rejected() -> None:
    with pytest.raises(MailError):
        parse_eml(b"%PDF-1.7 not a message")
    with pytest.raises(MailError):
        parse_msg(b"%PDF-1.7 not a message")
    with pytest.raises(MailError):
        parse_msg(outlook.OLE_MAGIC + b"\x00" * 600)


def test_attachments_are_linked_and_attached_messages_parsed() -> None:
    inner = _email("Comment 1 is closed.", Message_ID="<inner@aldermoor.example>")
    outer = _email("Forwarding the closure.", Message_ID="<outer@varrowby.example>")
    outer.add_attachment(
        b"%PDF-1.7 fake", maintype="application", subtype="pdf", filename="RT-SWGR-B.pdf"
    )
    outer.add_attachment(inner, filename="closure.eml")

    message = parse_eml(outer.as_bytes(), doc_id="doc_outer")
    pdf, attached = message.attachments
    assert pdf.parent_doc_id == "doc_outer"
    assert pdf.file_name == "RT-SWGR-B.pdf"
    assert pdf.content_type == "application/pdf"
    assert pdf.data == b"%PDF-1.7 fake"
    assert pdf.sha256 == hashlib.sha256(b"%PDF-1.7 fake").hexdigest()
    assert pdf.message is None
    assert attached.content_type == "message/rfc822"
    assert attached.message is not None
    assert attached.message.message_id == "inner@aldermoor.example"
    assert attached.message.parent_id == "doc_outer"
    assert attached.message.body.new_text == "Comment 1 is closed."
    assert message.issues == []


def test_nesting_deeper_than_the_limit_is_reported_not_followed() -> None:
    data = _email().as_bytes()
    found, issue = _nested(data, "deep.eml", "message/rfc822", MAX_ATTACHMENT_DEPTH + 1, "doc_p")
    assert found is None
    assert issue is not None
    assert issue.reason == "too_deep"
    assert issue.doc_id == "doc_p"


def test_an_attachment_that_is_not_a_message_is_left_to_the_pipeline() -> None:
    assert _nested(b"PK\x03\x04", "matrix.xlsx", "application/zip", 1, "doc_p") == (None, None)


def test_an_outlook_item_with_transport_headers_reads_like_an_eml() -> None:
    headers = (
        "Message-ID: <m9@varrowby.example>\r\n"
        "Date: Tue, 01 Dec 2026 14:10:00 -0700\r\n"
        "From: Orla Ugarte <o.ugarte@varrowby.example>\r\n"
        "Subject: RE: SWGR-B release\r\n"
        "In-Reply-To: <m1@varrowby.example>\r\n"
        "X-Synthetic-Data: true\r\n"
    )
    item = outlook.OutlookItem(
        transport_headers=headers,
        body="Hold the release.\r\n\r\n-----Original Message-----\r\nRelease approved.",
    )
    message = outlook.from_item(
        item, b"item", file_name="x.msg", doc_id="doc_msg", depth=0, parent=None, nested=_nested
    )
    assert message.format is MailFormat.MSG
    assert message.sent is not None
    assert message.sent.utcoffset() == timedelta(hours=-7)
    assert message.in_reply_to == "m1@varrowby.example"
    assert message.synthetic_data is True
    assert message.body.new_text == "Hold the release."


def test_an_outlook_item_without_headers_uses_its_properties() -> None:
    item = outlook.OutlookItem(
        subject="SWGR-B release",
        sender_name="Orla Ugarte",
        sender_address="o.ugarte@varrowby.example",
        submitted=datetime(2026, 12, 1, 8, 40, tzinfo=UTC),
        message_id="<m2@varrowby.example>",
        html_body="<p>Release approved.</p>",
        recipients=(
            outlook.OutlookRecipient("b.e@pennerley.example", "Bram", outlook.RECIPIENT_TO),
            outlook.OutlookRecipient("t.e@varrowby.example", "Tamsin", outlook.RECIPIENT_CC),
            outlook.OutlookRecipient("/O=EXCHANGE/CN=X", "Internal", outlook.RECIPIENT_TO),
        ),
        attachments=(outlook.OutlookAttachment(data=None, file_name="link.url"),),
    )
    message = outlook.from_item(
        item, b"item", file_name="x.msg", doc_id="doc_msg", depth=0, parent=None, nested=_nested
    )
    assert message.sent == datetime(2026, 12, 1, 8, 40, tzinfo=UTC)
    assert message.sender is not None
    assert message.sender.address == "o.ugarte@varrowby.example"
    assert [a.address for a in message.to] == ["b.e@pennerley.example"]
    assert [a.address for a in message.cc] == ["t.e@varrowby.example"]
    assert message.body.source is BodySource.HTML
    assert message.body.new_text == "Release approved."
    assert message.headers["subject"] == "SWGR-B release"
    assert [(i.field, i.reason) for i in message.issues] == [("attachments", "not_by_value")]
