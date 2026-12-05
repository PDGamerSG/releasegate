"""Early or partial release authorizations from emails and letters, every value cited."""

from __future__ import annotations

import hashlib
from datetime import date
from email.message import EmailMessage
from email.policy import SMTP
from pathlib import Path

import pytest

from releasegate_core.enums import Role
from releasegate_core.records import ReleaseAuthorization
from releasegate_docai.extract.early_release import (
    EarlyReleaseExtraction,
    read_early_release,
    sections_in,
)

from .conftest import DATA, document, text_pdf

DEV_EMAILS = sorted(
    p for p in DATA.glob("*/*/*early-release*.eml") if p.parts[-3] != "ZETA"
)


def _read(data: bytes, name: str = "release.eml") -> EarlyReleaseExtraction:
    return read_early_release(
        data, doc_id="doc_release", sha256=hashlib.sha256(data).hexdigest(), file_name=name
    )


def _email(body: str, *, sender: str | None = "Wren Yardley <w.yardley@owner.example>") -> bytes:
    message = EmailMessage(policy=SMTP)
    message["Message-ID"] = "<rel-1@owner.example>"
    message["Date"] = "Mon, 30 Nov 2026 15:05:00 +0530"
    if sender is not None:
        message["From"] = sender
    message["To"] = "Wren Deverell <w.deverell@contractor.example>"
    message["Subject"] = "SWGR-B early release"
    message.set_content(body)
    return message.as_bytes()


def _only(result: EarlyReleaseExtraction) -> ReleaseAuthorization:
    assert len(result.authorizations) == 1, [i.detail for i in result.issues]
    return result.authorizations[0]


def test_alpha_swgr_b_release_reads_every_field_with_citations() -> None:
    data = document("ALPHA/SWGR-B/swgr-b-early-release-2.eml")
    release = _only(_read(data))
    assert release.package_tag is not None
    assert release.package_tag.value == "SWGR-B"
    assert release.scope_text.value == "sections 1-2"
    assert release.sections == [1, 2]
    assert release.signer_name is not None
    assert release.signer_name.value == "Wren Yardley"
    assert release.signer_role is not None
    assert release.signer_role.value is Role.OWNER_REPRESENTATIVE
    assert release.signer_role.evidence.quote == "Owner's Representative"
    assert release.signed_date is not None
    assert release.signed_date.value == date(2026, 11, 30)
    assert release.valid_from is not None
    assert release.valid_until is not None
    assert (release.valid_from.value, release.valid_until.value) == (
        date(2026, 12, 1),
        date(2027, 1, 15),
    )
    assert release.valid_from.evidence.quote == "December 1, 2026"


@pytest.mark.parametrize("path", DEV_EMAILS, ids=[p.name for p in DEV_EMAILS])
def test_requests_are_not_authorizations_and_replies_are(path: Path) -> None:
    result = _read(path.read_bytes(), path.name)
    if path.stem.endswith("-1") and "Please proceed" not in path.read_text():
        assert result.authorizations == []
        assert [i.reason for i in result.issues] == ["not_an_authorization"]
    else:
        release = _only(result)
        assert release.package_tag is not None
        assert release.package_tag.value.lower() in path.name
        assert release.valid_from is not None
        assert release.valid_until is not None


def test_a_component_scope_keeps_its_words_and_drops_a_repeated_only() -> None:
    data = document("BETA/UPS-B1/ups-b1-early-release-1.eml")
    release = _only(_read(data))
    assert release.scope_text.value == "power modules and battery cabinets"
    assert release.sections is None
    assert release.signer_role is not None
    assert release.signer_role.value is Role.PROJECT_MANAGER  # R9 decides if that may sign


def test_a_question_is_never_an_authorization() -> None:
    body = "Could you release sections 1-2 of SWGR-B to manufacture? We need it by Friday."
    result = _read(_email(body))
    assert result.authorizations == []


def test_a_signature_names_the_signer_when_there_is_no_sender() -> None:
    body = (
        "The Owner authorizes early release of SWGR-B, limited to sections 1 and 2, for the "
        "period 2026-12-01 to 2027-01-15. Release is at the Contractor's risk.\n\n"
        "Regards,\nWren Yardley\nOwner's Representative\n"
    )
    release = _only(_read(_email(body, sender=None)))
    assert release.signer_name is not None
    assert release.signer_name.value == "Wren Yardley"
    assert release.signer_name.evidence.locator == "body"
    assert release.sections == [1, 2]


def test_an_unsigned_release_keeps_no_signer() -> None:
    body = (
        "Please proceed with fabrication of sections 1-2 only for SWGR-B. This authorization "
        "is valid from 2026-12-01 to 2027-01-15.\n\nRegards,\n"
    )
    result = _read(_email(body, sender=None))
    release = _only(result)
    assert release.signer_name is None
    assert "signer_name" in {i.field for i in result.issues}


def test_a_letter_is_read_like_an_email() -> None:
    data = text_pdf(
        [
            "EARLY RELEASE AUTHORIZATION",
            "On behalf of the Owner, you are authorized to release sections 1-2 of SWGR-B to",
            "manufacture, effective December 1, 2026 through January 15, 2027.",
        ]
    )
    release = _only(_read(data, "release.pdf"))
    assert release.scope_text.value == "sections 1-2"
    assert release.scope_text.evidence.page == 1


@pytest.mark.parametrize(
    ("scope", "sections"),
    [
        ("sections 1-2", [1, 2]),
        ("sections 1 and 2", [1, 2]),
        ("section 3", [3]),
        ("sections 2 to 4", [2, 3, 4]),
        ("two sections", None),
        ("sections as needed", None),
    ],
)
def test_sections_are_read_only_when_numbered_exactly(
    scope: str, sections: list[int] | None
) -> None:
    assert sections_in(scope) == sections
