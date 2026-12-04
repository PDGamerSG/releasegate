import hashlib
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from releasegate_core.enums import AuthorityAction, Disposition, DocType, PackageType, Role
from releasegate_core.evidence import Evidence
from releasegate_core.records import (
    AuthorityEntry,
    Delegation,
    Grounded,
    PackageRecords,
    PoRevision,
    PoStatus,
    Quote,
    Readability,
    ReleaseAuthorization,
    ReviewNote,
    SourceDocument,
    Stamp,
)

SHA = hashlib.sha256(b"po rev 3").hexdigest()


def cite(quote: str, page: int = 1) -> Evidence:
    return Evidence(doc_id="po-r3", sha256=SHA, page=page, quote=quote)


def test_grounded_value_keeps_its_citation_and_unit() -> None:
    value = Grounded[Decimal](value=Decimal(4000), unit="A", evidence=cite("4000AF"))
    assert value.value == Decimal(4000)
    assert value.evidence.quote == "4000AF"


def test_grounded_value_cannot_exist_without_evidence() -> None:
    with pytest.raises(ValidationError):
        Grounded[str].model_validate({"value": "3200 A"})


def test_grounded_confidence_is_bounded() -> None:
    with pytest.raises(ValidationError):
        Grounded[str](value="x", evidence=cite("x"), confidence=1.5)


def test_po_revision_leaves_unreadable_execution_as_none() -> None:
    revision = PoRevision(
        doc_id="po-r3",
        po_number=Grounded[str](value="PO-ALPHA-1001", evidence=cite("PO-ALPHA-1001")),
        revision=Grounded[str](value="3", evidence=cite("Revision 3")),
        status=Grounded[PoStatus](value=PoStatus.ACTIVE, evidence=cite("Status: Active")),
    )
    assert revision.executed is None
    assert revision.attributes == {}


def test_records_are_frozen() -> None:
    stamp = Stamp(doc_id="t-0158", readability=Readability.UNREADABLE)
    with pytest.raises(ValidationError):
        stamp.readability = Readability.CLEAR  # type: ignore[misc]


def test_review_note_must_name_the_policy_basis_of_its_blocking_flag() -> None:
    with pytest.raises(ValidationError):
        ReviewNote(
            doc_id="c-1",
            note_number="1",
            text=Grounded[str](value="Provide SCCR label", evidence=cite("Provide SCCR label")),
            blocking=True,
            classification_basis="",
        )


def test_package_records_round_trip_through_json() -> None:
    records = PackageRecords(
        project_id="ALPHA",
        package_id="SWGR-A",
        package_type=PackageType.SWITCHGEAR,
        as_of=datetime(2026, 12, 7, tzinfo=UTC),
        synthetic_data=True,
        documents=[SourceDocument(doc_id="po-r3", sha256=SHA, doc_type=DocType.PURCHASE_ORDER)],
        stamps=[
            Stamp(
                doc_id="t-0158",
                disposition=Grounded[Disposition](
                    value=Disposition.APPROVED_AS_NOTED, evidence=cite("APPROVED AS NOTED")
                ),
                reviewer_role=Grounded[Role](
                    value=Role.ENGINEER_OF_RECORD, evidence=cite("Engineer of Record")
                ),
                stamp_date=Grounded[date](value=date(2026, 9, 14), evidence=cite("2026-09-14")),
            )
        ],
        quotes=[Quote(doc_id="q-1", ambiguities=["weeks"])],
    )
    restored = PackageRecords.model_validate_json(records.model_dump_json())
    assert restored == records
    assert restored.document("po-r3") is not None
    assert restored.document("missing") is None


def test_package_records_need_an_aware_as_of() -> None:
    with pytest.raises(ValidationError):
        PackageRecords(
            project_id="ALPHA",
            package_id="SWGR-A",
            package_type=PackageType.SWITCHGEAR,
            as_of=datetime(2026, 12, 7),
            synthetic_data=True,
        )


def test_authority_rows_and_delegations_carry_actions_and_windows() -> None:
    entry = AuthorityEntry(
        doc_id="matrix",
        person_name=Grounded[str](value="Bram Zielinski", evidence=cite("Bram Zielinski")),
        role=Grounded[Role](value=Role.ENGINEER_OF_RECORD, evidence=cite("engineer of record")),
        actions=[AuthorityAction.APPROVE_SUBMITTAL],
        actions_evidence=cite("Approve submittals: Y"),
        end_date=Grounded[date](value=date(2026, 12, 31), evidence=cite("2026-12-31")),
    )
    assert entry.actions == [AuthorityAction.APPROVE_SUBMITTAL]
    assert entry.end_date is not None
    delegation = Delegation(
        doc_id="del-d105",
        from_person=Grounded[str](value="Carys Lindqvist", evidence=cite("Carys Lindqvist")),
        to_person=Grounded[str](value="Tamsin Deverell", evidence=cite("Tamsin Deverell")),
        reference=Grounded[str](value="DEL-D105", evidence=cite("DEL-D105")),
        timezone="America/Chicago",
    )
    assert delegation.actions == []


def test_release_authorization_send_time_must_be_aware() -> None:
    scope = Grounded[str](value="sections 1 and 2", evidence=cite("sections 1 and 2"))
    with pytest.raises(ValidationError):
        ReleaseAuthorization.model_validate(
            {
                "doc_id": "email",
                "scope_text": scope.model_dump(),
                "signed_at": {
                    "value": "2026-11-24T10:15:00",
                    "evidence": cite("Sent 10:15").model_dump(),
                },
            }
        )
    signed = datetime(2026, 11, 24, 16, 15, tzinfo=UTC)
    authorization = ReleaseAuthorization(
        doc_id="email",
        scope_text=scope,
        signed_at=Grounded[datetime](value=signed, evidence=cite("Sent 10:15")),
    )
    assert authorization.signed_at is not None
