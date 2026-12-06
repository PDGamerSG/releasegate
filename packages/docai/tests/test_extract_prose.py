"""Running text of letters and emails: paragraphs, sentences and cited values."""

from __future__ import annotations

import hashlib
import re

from releasegate_docai.extract.prose import Prose, pdf_pages, sentence_spans
from releasegate_docai.grounding import is_grounded_in
from releasegate_docai.mail import parse_mail
from releasegate_docai.pages import read_pdf

from .conftest import document, text_pdf


def _sentences(text: str) -> list[str]:
    return [text[a:b] for a, b in sentence_spans(text)]


def test_sentences_end_at_full_stops_but_not_after_abbreviations() -> None:
    assert _sentences("Quote No. Q-1 is attached. Lead time approx. 20 weeks ARO.") == [
        "Quote No. Q-1 is attached.",
        "Lead time approx. 20 weeks ARO.",
    ]
    assert _sentences("Total USD 1,250.00, FCA factory. Transit 5 days") == [
        "Total USD 1,250.00, FCA factory.",
        "Transit 5 days",
    ]
    assert _sentences("Lead time 12 weeks from receipt of PO. Valid 30 days.") == [
        "Lead time 12 weeks from receipt of PO.",
        "Valid 30 days.",
    ]


def test_a_wrapped_pdf_paragraph_is_one_passage_and_cites_across_lines() -> None:
    data = document("DELTA/GEN-D105/DEL-D105.pdf")
    pages = read_pdf(data)
    prose = Prose.from_pages(pages, doc_id="doc_d", sha256=hashlib.sha256(data).hexdigest())
    hits = prose.find(
        re.compile(r"delegate to (?P<name>[A-Z][a-z]+ [A-Z][a-z]+), Project Engineer")
    )
    assert len(hits) == 1
    value = prose.keep_hit("Project Engineer", hits[0], "role", 0)
    assert value is not None
    assert value.evidence.quote.endswith("Project Engineer")
    assert is_grounded_in(value.evidence, pages)


def test_a_value_the_page_does_not_print_is_dropped() -> None:
    data = text_pdf(["Lead time: 20 weeks ARO."])
    pages = read_pdf(data)
    prose = Prose.from_pages(pages, doc_id="doc_x", sha256=hashlib.sha256(data).hexdigest())
    assert prose.keep(21, "21 weeks", prose.passages[0], "lead_time") is None
    assert [(i.field, i.reason) for i in prose.issues] == [("lead_time", "not_grounded")]


def test_email_prose_reads_only_the_new_text_and_cites_the_body() -> None:
    message = parse_mail(document("ALPHA/SWGR-B/swgr-b-early-release-2.eml"), doc_id="doc_e")
    prose = Prose.from_mail(message)
    assert all("Could the" not in p.text for p in prose.body)  # the quoted request
    hits = prose.find(re.compile(r"sections (?P<s>1-2)"), prose.body)
    assert len(hits) == 1
    value = prose.keep_hit("1-2", hits[0], "sections", "s")
    assert value is not None
    assert value.evidence.locator == "body"
    assert value.evidence.quote == "1-2"
    start = message.body.text.index("sections 1-2")
    assert message.body.in_new_text(start, start + len("sections 1-2"))
    sent = prose.sent("signed_at")
    assert sent is not None
    assert sent.evidence.locator == "header:date"
    assert sent.evidence.quote == "Mon, 30 Nov 2026 15:05:00 +0530"
    sender = prose.header("from", "Wren Yardley", "signer_name")
    assert sender is not None
    assert sender.evidence.locator == "header:from"


def test_unreadable_and_scanned_pdfs_give_an_issue() -> None:
    unreadable = pdf_pages(b"not a pdf", doc_id="doc_x", file_name="x.pdf")
    assert not isinstance(unreadable, list)
    assert unreadable.reason == "unreadable"
    blank = text_pdf([])
    scan = pdf_pages(blank, doc_id="doc_x", file_name="scan.pdf")
    assert not isinstance(scan, list)
    assert scan.reason == "no_text_layer"
