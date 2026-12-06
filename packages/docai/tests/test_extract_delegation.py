"""Delegations of authority from signed letters and out-of-office emails: delegator,
delegate, delegated role, dates, package types, actions, value limit and reference, each
cited where it is printed, and no delegation when the wording cannot be read exactly.
"""

from __future__ import annotations

import hashlib
from datetime import date
from decimal import Decimal
from email.message import EmailMessage
from email.policy import SMTP
from typing import Any

from releasegate_core.enums import AuthorityAction, PackageType, Role
from releasegate_core.records import Delegation, Grounded
from releasegate_docai.extract.delegation import DelegationExtraction, read_delegation
from releasegate_docai.grounding import is_grounded_in
from releasegate_docai.mail import parse_mail
from releasegate_docai.pages import read_pdf

from .conftest import document, text_pdf


def _read(data: bytes, file_name: str | None = None) -> DelegationExtraction:
    return read_delegation(
        data, doc_id="doc_d", sha256=hashlib.sha256(data).hexdigest(), file_name=file_name
    )


def _only(extraction: DelegationExtraction) -> Delegation:
    assert len(extraction.delegations) == 1, extraction.issues
    return extraction.delegations[0]


def _cited(delegation: Delegation) -> list[Grounded[Any]]:
    values = (
        delegation.from_person,
        delegation.to_person,
        delegation.role,
        delegation.start_date,
        delegation.end_date,
        delegation.value_limit,
        delegation.scope,
        delegation.reference,
    )
    return [v for v in values if v is not None]


def _email(body: str, subject: str = "Delegation of authority while away") -> bytes:
    message = EmailMessage(policy=SMTP)
    message["Message-ID"] = "<del-1@pennerley.example>"
    message["Date"] = "Wed, 03 Jun 2026 16:42:00 +0530"
    message["From"] = "Farah Ugarte <f.ugarte@pennerley.example>"
    message["To"] = "Jovana Ugarte <j.ugarte@pennerley.example>"
    message["Subject"] = subject
    message.set_content(body)
    return message.as_bytes()


def test_delta_letter_reads_every_field_with_citations() -> None:
    data = document("DELTA/GEN-D105/DEL-D105.pdf")
    delegation = _only(_read(data, "DEL-D105.pdf"))
    assert delegation.from_person.value == "Carys Lindqvist"
    assert delegation.to_person.value == "Tamsin Deverell"
    assert delegation.role is not None
    assert delegation.role.value is Role.ENGINEER_OF_RECORD  # "acting as", not the delegate's
    assert delegation.start_date is not None
    assert delegation.end_date is not None
    assert (delegation.start_date.value, delegation.end_date.value) == (
        date(2026, 6, 3),
        date(2026, 6, 16),
    )
    assert delegation.start_date.evidence.quote == "June 3, 2026"
    assert delegation.package_types == [PackageType.GENERATOR]
    assert delegation.actions == [AuthorityAction.APPROVE_SUBMITTAL]
    assert delegation.value_limit is not None
    assert delegation.value_limit.value == Decimal(1_444_000)
    assert delegation.value_limit.evidence.quote == "USD 1,444,000"
    assert delegation.reference is not None
    assert delegation.reference.value == "DEL-D105"
    pages = read_pdf(data)
    for value in _cited(delegation):
        assert value.evidence.sha256 == hashlib.sha256(data).hexdigest()
        assert value.evidence.page == 1
        assert is_grounded_in(value.evidence, pages), value.evidence.quote
    assert delegation.package_types_evidence is not None
    assert is_grounded_in(delegation.package_types_evidence, pages)


def test_delta_owner_letter_delegates_early_release_for_two_package_types() -> None:
    data = document("DELTA/ATS-D108/OWN-DEL-D108.pdf")
    delegation = _only(_read(data, "OWN-DEL-D108.pdf"))
    assert (delegation.from_person.value, delegation.to_person.value) == (
        "Yusuf Zielinski",
        "Rhea Ravindran",
    )
    assert delegation.role is not None
    assert delegation.role.value is Role.OWNER_REPRESENTATIVE
    assert delegation.package_types == [PackageType.SWITCHGEAR, PackageType.SWITCHBOARD]
    assert delegation.actions == [AuthorityAction.EARLY_RELEASE]
    assert delegation.scope is not None
    assert delegation.scope.value == "authorize early or partial release"
    assert delegation.value_limit is not None
    assert delegation.value_limit.value == Decimal(198_000)  # printed across two lines
    assert delegation.end_date is not None
    assert delegation.end_date.value == date(2026, 12, 11)
    pages = read_pdf(data)
    assert all(is_grounded_in(v.evidence, pages) for v in _cited(delegation))


def test_an_out_of_office_email_is_read_from_its_headers_body_and_signature() -> None:
    data = _email(
        "All,\n\nI'm out from June 6, 2026 to June 19, 2026. While I'm away Jovana Ugarte has "
        "my sign-off to approve shop drawings and submittals for ups packages on Project "
        "Epsilon, up to a value of USD 86,404,000 per order.\n\nThanks,\nFarah Ugarte\n"
        "Engineer of Record, Pennerley Design Engineers\n",
        subject="Delegation of authority while away (DEL-E111)",
    )
    delegation = _only(_read(data, "DEL-E111.eml"))
    assert delegation.from_person.value == "Farah Ugarte"
    assert delegation.from_person.evidence.locator == "header:from"
    assert delegation.to_person.value == "Jovana Ugarte"
    assert delegation.to_person.evidence.locator == "body"
    assert delegation.role is not None
    assert delegation.role.value is Role.ENGINEER_OF_RECORD
    assert delegation.role.evidence.quote == "Engineer of Record"
    assert delegation.package_types == [PackageType.UPS]
    assert delegation.value_limit is not None
    assert delegation.value_limit.value == Decimal(86_404_000)
    assert delegation.reference is not None
    assert delegation.reference.evidence.locator == "header:subject"
    assert delegation.reference.value == "DEL-E111"
    message = parse_mail(data, doc_id="doc_d")
    body = message.body.text
    for value in _cited(delegation):
        if value.evidence.locator == "body":
            start = body.index(value.evidence.quote)
            assert message.body.in_new_text(start, start + len(value.evidence.quote))


def test_the_delegator_title_is_the_role_when_no_acting_role_is_stated() -> None:
    data = text_pdf(
        [
            "I, Orla Ugarte, Project Manager, delegate to Dev Lindqvist, Buyer,",
            "my authority to approve change orders for all packages.",
            "This delegation is effective from 2026-03-02 through 2026-03-20.",
            "No value limit applies. This delegation may be revoked at any time.",
        ]
    )
    extraction = _read(data, "letter.pdf")
    delegation = _only(extraction)
    assert delegation.role is not None
    assert delegation.role.value is Role.PROJECT_MANAGER
    assert delegation.package_types == []
    assert delegation.package_types_evidence is not None
    assert delegation.actions == [AuthorityAction.APPROVE_CHANGE_ORDER]
    assert delegation.value_limit is None


def test_missing_dates_and_limit_are_issues_not_defaults() -> None:
    data = text_pdf(["I, Orla Ugarte, Project Manager, delegate to Dev Lindqvist, Buyer,"])
    extraction = _read(data, "letter.pdf")
    delegation = _only(extraction)
    assert delegation.start_date is None
    assert delegation.end_date is None
    assert delegation.value_limit is None
    reasons = {(i.field, i.reason) for i in extraction.issues}
    assert {
        ("start_date", "missing"),
        ("value_limit", "not_stated"),
        ("package_types", "not_stated"),
        ("scope", "missing"),
    } <= reasons


def test_an_unknown_package_word_gives_no_delegation() -> None:
    data = text_pdf(
        [
            "I, Orla Ugarte, Project Manager, delegate to Dev Lindqvist,",
            "my authority to approve shop drawings for chiller packages.",
            "Effective from 2026-03-02 through 2026-03-20.",
        ]
    )
    extraction = _read(data, "letter.pdf")
    assert extraction.delegations == []
    assert ("package_types", "unknown_package_type") in {
        (i.field, i.reason) for i in extraction.issues
    }


def test_a_letter_signed_by_someone_else_gives_no_delegation() -> None:
    data = text_pdf(
        [
            "I, Orla Ugarte, Project Manager, delegate to Dev Lindqvist,",
            "my authority to approve shop drawings for ups packages.",
            "/s/ Bram Eskildsen Project Manager",
        ]
    )
    extraction = _read(data, "letter.pdf")
    assert extraction.delegations == []
    assert ("from_person", "conflicting") in {(i.field, i.reason) for i in extraction.issues}


def test_a_revocation_is_not_read_as_a_delegation() -> None:
    data = text_pdf(
        [
            "I hereby revoke the delegation to Dev Lindqvist dated 2026-03-02.",
            "I, Orla Ugarte, Project Manager, delegate to Dev Lindqvist,",
        ]
    )
    extraction = _read(data, "letter.pdf")
    assert extraction.delegations == []
    assert ("delegation", "revocation") in {(i.field, i.reason) for i in extraction.issues}


def test_a_document_that_delegates_nothing_gives_an_issue() -> None:
    extraction = _read(document("DELTA/XFMR-D110/SQ-4870.pdf"), "SQ-4870.pdf")
    assert extraction.delegations == []
    assert ("delegation", "not_a_delegation") in {(i.field, i.reason) for i in extraction.issues}


def test_an_unknown_file_gives_an_issue() -> None:
    extraction = _read(b"PK\x03\x04 a workbook", "matrix.xlsx")
    assert extraction.delegations == []
    assert [(i.field, i.reason) for i in extraction.issues] == [("document", "unreadable")]
