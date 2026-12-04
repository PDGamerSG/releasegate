"""The document classifier: format, cues, the grounded model fallback, and abstention."""

from __future__ import annotations

from email.message import EmailMessage
from pathlib import Path
from typing import Any, cast

import pymupdf
import pytest

from releasegate_core.enums import DocType
from releasegate_docai.classify import ACCEPT, Classifier, cue_confidence
from releasegate_docai.llm.cassettes import RawResponse
from releasegate_docai.llm.client import LlmSettings, ModelClient
from releasegate_docai.llm.prices import TokenCounts
from releasegate_docai.llm.prompts import PromptRegistry

from .conftest import document


def pdf(*lines: str) -> bytes:
    doc = cast(Any, pymupdf.open())
    page = doc.new_page()
    for number, line in enumerate(lines):
        page.insert_text((72, 72 + 16 * number), line, fontsize=10)
    data: bytes = doc.tobytes()
    doc.close()
    return data


def eml(subject: str, body: str) -> bytes:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = "a@example.example"
    message["To"] = "b@example.example"
    message.set_content(body)
    return message.as_bytes()


class Replies:
    def __init__(self, text: str) -> None:
        self.text = text
        self.sent = 0

    def send(self, params: dict[str, Any]) -> RawResponse:
        self.sent += 1
        return RawResponse(
            model=params["model"],
            text=self.text,
            stop_reason="end_turn",
            tokens=TokenCounts(input_tokens=900, output_tokens=40),
        )


def with_model(tmp_path: Path, reply: str) -> tuple[Classifier, Replies]:
    transport = Replies(reply)
    settings = LlmSettings(llm_mode="live", cassette_dir=tmp_path)
    client = ModelClient(settings, transport=transport)
    return Classifier(client, PromptRegistry().get("classify")), transport


VAGUE = pdf("Northwind site office", "Notes from the walk on 3 May", "Bring the drawings.")


def test_schedules_are_recognized_by_format() -> None:
    classifier = Classifier()
    xer = classifier.classify("ALPHA.xer", document("ALPHA/project/ALPHA_schedule.xer"))
    assert (xer.doc_type, xer.method, xer.confidence) == (DocType.SCHEDULE, "format", 1.0)
    xml = classifier.classify("plan.xml", b'<Project xmlns="http://schemas.microsoft.com/project">')
    assert xml.doc_type is DocType.SCHEDULE


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        (("Supplier Ltd", "PURCHASE ORDER", "PO Number 77 Revision 0"), DocType.PURCHASE_ORDER),
        (("LETTER OF TRANSMITTAL", "Transmittal No. 9", "For approval"), DocType.TRANSMITTAL),
        (("TECHNICAL DATA SUBMITTAL", "Submittal No. 1", "Sheet index"), DocType.SUBMITTAL),
        (
            ("SUBMITTAL REVIEW COMMENTS", "No. Sheet Comment Contractor response"),
            DocType.REVIEW_COMMENTS,
        ),
        (("QUOTATION", "Quote No. Q-1", "Valid until 2026-01-01"), DocType.QUOTE),
        (("ADDENDUM NO. 4", "This addendum modifies the Contract Documents."), DocType.ADDENDUM),
        (("REQUEST FOR INFORMATION", "RFI 12"), DocType.RFI),
    ],
)
def test_headings_and_vocabulary_decide_the_type(lines: tuple[str, ...], expected: DocType) -> None:
    result = Classifier().classify("file.pdf", pdf(*lines))
    assert result.doc_type is expected
    assert result.method == "cues"
    assert result.confidence >= ACCEPT
    assert result.evidence


def test_an_email_is_an_email_unless_it_authorizes_or_delegates() -> None:
    classifier = Classifier()
    request = classifier.classify(
        "a.eml", eml("UPS-1 early release", "Could the Owner release the UPS early?")
    )
    assert request.doc_type is DocType.EMAIL
    authorization = classifier.classify(
        "b.eml",
        eml(
            "Re: UPS-1 early release",
            "You are authorized to release the UPS to manufacture. This authorization is "
            "valid until 1 March.\n\nOn Mon, 1 Feb 2027 at 10:00, Jo <jo@x.example> wrote:\n"
            "> Could the Owner release the UPS early?",
        ),
    )
    assert authorization.doc_type is DocType.EARLY_RELEASE
    delegation = classifier.classify(
        "c.eml",
        eml(
            "Delegation of authority while away",
            "While I'm away Sam has my sign-off to approve shop drawings.",
        ),
    )
    assert delegation.doc_type is DocType.DELEGATION


def test_quoted_text_in_a_reply_does_not_decide_the_type() -> None:
    reply = eml(
        "Re: release",
        "Noted, thanks.\n\nOn Mon, 1 Feb 2027 at 10:00, Jo <jo@x.example> wrote:\n"
        "> You are authorized to release the UPS to manufacture.",
    )
    assert Classifier().classify("r.eml", reply).doc_type is DocType.EMAIL


@pytest.mark.parametrize(
    ("name", "data"),
    [("photo.jpg", b"\xff\xd8\xff\xe0 not decoded"), ("scan.pdf", pdf()), ("broken.pdf", b"%PDF")],
)
def test_a_file_without_readable_text_is_unknown(name: str, data: bytes) -> None:
    result = Classifier().classify(name, data)
    assert result.doc_type is DocType.UNKNOWN
    assert result.reason is not None
    assert "readable text" in result.reason


def test_weak_cues_without_a_model_give_unknown_never_a_forced_type() -> None:
    result = Classifier().classify("notes.pdf", VAGUE)
    assert result.doc_type is DocType.UNKNOWN
    assert result.confidence < ACCEPT


def test_confidence_grows_with_strength_and_lead() -> None:
    assert cue_confidence(2, 0) == 0
    assert cue_confidence(8, 0) == 1
    assert cue_confidence(8, 8) == 0.5
    assert cue_confidence(4, 0) < cue_confidence(8, 0)


def test_the_model_answer_is_kept_only_when_its_quote_is_in_the_text(tmp_path: Path) -> None:
    grounded, transport = with_model(
        tmp_path, '{"doc_type": "email", "evidence": "Notes from the walk"}'
    )
    result = grounded.classify("notes.pdf", VAGUE)
    assert (result.doc_type, result.method, result.confidence) == (DocType.EMAIL, "model", 0.65)
    assert result.usage is not None
    assert result.usage.prompt_id == "classify"
    assert transport.sent == 1
    invented, _ = with_model(tmp_path, '{"doc_type": "quote", "evidence": "QUOTATION Q-77"}')
    refused = invented.classify("notes.pdf", VAGUE)
    assert refused.doc_type is DocType.UNKNOWN
    assert refused.reason == "the model's evidence is not in the document text"
    assert refused.usage is not None


def test_the_model_is_not_asked_when_the_cues_are_strong(tmp_path: Path) -> None:
    classifier, transport = with_model(tmp_path, '{"doc_type": "quote", "evidence": "x"}')
    result = classifier.classify("po.pdf", pdf("PURCHASE ORDER", "PO Number 1"))
    assert result.doc_type is DocType.PURCHASE_ORDER
    assert transport.sent == 0


@pytest.mark.parametrize(
    "reply", ['{"doc_type": "unknown", "evidence": "Notes"}', "not json", '{"doc_type": "x"}']
)
def test_an_unusable_model_answer_gives_unknown(tmp_path: Path, reply: str) -> None:
    classifier, _ = with_model(tmp_path, reply)
    assert classifier.classify("notes.pdf", VAGUE).doc_type is DocType.UNKNOWN


def test_replay_without_a_recording_gives_unknown(tmp_path: Path) -> None:
    client = ModelClient(LlmSettings(llm_mode="replay", cassette_dir=tmp_path))
    classifier = Classifier(client, PromptRegistry().get("classify"))
    result = classifier.classify("notes.pdf", VAGUE)
    assert result.doc_type is DocType.UNKNOWN
    assert result.reason is not None
    assert "RG_LLM_MODE=record" in result.reason


def test_a_model_client_needs_the_prompt() -> None:
    with pytest.raises(ValueError, match="both"):
        Classifier(ModelClient(LlmSettings()))
