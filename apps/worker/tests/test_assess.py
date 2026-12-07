"""``assess_package`` on synthetic Project Alpha's switchgear package SWGR-A.

The expectations are read from the Alpha documents: purchase order Rev 3 raises the
main bus, breaker frame and trip from 3200 A to 4000 A after submittal Rev B was approved
at 3200 A. Nothing here reads data/answer_keys or eval.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from pymupdf import open as open_pdf

from releasegate_actions.engine import draft_actions
from releasegate_core.drafts import DraftRequest
from releasegate_core.enums import EnvelopeStatus, ToolName
from releasegate_core.policy import load_policy
from releasegate_docai.ingest import InputFile, PackageTypeError
from releasegate_schedule.priority import rank_release_priority
from releasegate_worker.assess import PackageAssessment, assess_package

ROOT = Path(__file__).resolve().parents[3]
ALPHA = ROOT / "data" / "synthetic" / "ALPHA"
POLICY = load_policy(ROOT / "policies" / "alpha.yaml", relative_to=ROOT)
AS_OF = datetime(2026, 12, 7, 3, 30, tzinfo=UTC)


def _files(*leave_out: str) -> list[InputFile]:
    paths = sorted((ALPHA / "project").iterdir()) + sorted((ALPHA / "SWGR-A").iterdir())
    return [
        InputFile(name=p.name, data=p.read_bytes())
        for p in paths
        if not any(part in p.name for part in leave_out)
    ]


def _assess(files: list[InputFile], package_id: str = "SWGR-A") -> PackageAssessment:
    return assess_package(
        files,
        project_id="ALPHA",
        package_id=package_id,
        as_of=AS_OF,
        policy=POLICY,
        synthetic_data=True,
    )


def test_a_po_that_matches_the_approved_submittal_is_ready() -> None:
    result = _assess(_files("rev3"))
    assert result.decision is EnvelopeStatus.READY
    assert result.readiness.tool is ToolName.CHECK_RELEASE_READINESS
    assert result.configuration.tool is ToolName.MATCH_CONFIGURATION
    assert result.window is not None
    assert result.window.tool is ToolName.COMPUTE_RELEASE_WINDOW
    assert result.ingest.tool is ToolName.INGEST_DOCUMENTS
    assert result.synthetic_data is True
    assert result.model_cost_usd == 0
    assert result.timing_ms > 0


@pytest.mark.parametrize("use_older_date", [True, False])
def test_priority_rejects_ready_verdict_from_different_inputs(use_older_date: bool) -> None:
    october = datetime(2026, 10, 1, 12, tzinfo=UTC)
    old = assess_package(
        _files("rev3"),
        project_id="ALPHA",
        package_id="SWGR-A",
        as_of=october if use_older_date else AS_OF,
        policy=POLICY,
        synthetic_data=True,
    )
    current = _assess(_files())
    assert old.decision is EnvelopeStatus.READY
    assert current.decision is EnvelopeStatus.BLOCKED
    assert current.window is not None

    ranked = rank_release_priority([old.readiness, current.window])

    assert ranked.status is EnvelopeStatus.NEEDS_HUMAN
    assert ranked.handoff is not None
    assert "assess_package" in ranked.handoff.evidence_needed
    assert "ALPHA/SWGR-A" in ranked.handoff.evidence_needed
    [row] = ranked.result["rows"]
    assert row["status"] == "needs_human"
    assert row["next_action"].startswith("Rerun assess_package")


def _firm_quote() -> InputFile:
    with open_pdf(ALPHA / "SWGR-A" / "Q-SG-2231.pdf") as pdf:
        for page in pdf:
            for region in page.search_for("2026-07-10"):
                page.add_redact_annot(region, text="2027-07-10", fontsize=8)
            page.apply_redactions()
        return InputFile(name="Q-SG-2231.pdf", data=pdf.tobytes())


def test_priority_and_drafts_use_a_verdict_and_window_from_the_same_inputs() -> None:
    current = _assess([*_files("rev3", "Q-SG-2231"), _firm_quote()])
    assert current.window is not None
    ranked = rank_release_priority([current.readiness, current.window])
    [row] = ranked.result["rows"]
    assert row["status"] == "ready"
    assert row["next_action"].startswith("Release to manufacture")
    assert current.drafts is not None
    assert any(d["kind"] == "release_letter" for d in current.drafts.result["drafts"])


@pytest.mark.parametrize("include_window", [False, True], ids=["missing", "mismatched"])
def test_release_letter_requires_a_window_from_the_same_assessment(include_window: bool) -> None:
    quote = _firm_quote()
    ready = _assess([*_files("rev3", "Q-SG-2231"), quote])
    assert ready.decision is EnvelopeStatus.READY
    envelopes = [ready.readiness]
    if include_window:
        different = _assess([*_files("Q-SG-2231"), quote])
        assert different.window is not None
        assert different.window.status is EnvelopeStatus.OK
        assert different.window.as_of == ready.readiness.as_of
        assert different.readiness.result["input_hash"] != ready.readiness.result["input_hash"]
        envelopes.append(different.window)

    drafts = draft_actions(DraftRequest(envelopes=envelopes), verified_assessment=True)

    assert all(d["kind"] != "release_letter" for d in drafts.result["drafts"])
    assert drafts.result["withheld"]
    assert "same assessment" in drafts.result["withheld"][0]
    assert drafts.handoff is not None
    assert "assess_package" in drafts.handoff.evidence_needed


def test_expired_quote_puts_reconfirmation_before_release_and_cites_the_quote() -> None:
    current = _assess(_files("rev3"))
    assert current.decision is EnvelopeStatus.READY
    assert current.window is not None
    priority = rank_release_priority([current.readiness, current.window])
    [row] = priority.result["rows"]

    assert row["next_action"] == "Reconfirm the quoted lead time with the supplier"
    assert row["status"] == "needs_human"
    assert row["owner_role"] == "buyer"
    assert row["latest_release"] is None
    assert row["slack_days"] is None
    assert current.window.result["latest_release"] == "2026-12-16"
    assert current.drafts is not None
    assert current.drafts.handoff == current.window.handoff
    assert "no longer confirmed" in current.drafts.result["withheld"][0]
    drafts = current.drafts.result["drafts"]
    assert all(d["kind"] != "release_letter" for d in drafts)
    finding = next(f for f in current.window.findings if f.code == "quote_expired")
    [validity] = finding.evidence
    assert validity.model_dump(mode="json") in row["evidence"]
    assert any(validity.model_dump(mode="json") in d["citations"] for d in drafts)


def test_a_later_po_that_raises_the_rating_blocks_with_both_sides_cited() -> None:
    result = _assess(_files())
    assert result.decision is EnvelopeStatus.BLOCKED
    failing = [f for f in result.readiness.findings if f.status.value == "fail"]
    assert {f.rule for f in failing} == {"R5"}
    quotes = {e.quote for f in failing for e in f.evidence}
    assert any("4000" in q for q in quotes)
    assert any("3200" in q for q in quotes)
    assert {h.role.value for h in result.readiness.handoffs} == {"engineer_of_record"}
    assert result.drafts is not None
    kinds = {d["kind"] for d in result.drafts.result["drafts"]}
    assert "resubmittal_request" in kinds
    assert "release_letter" not in kinds


def test_without_the_reviewed_submittal_it_asks_a_person() -> None:
    result = _assess(_files("rev3", "reviewed", "RT-SWGR"))
    assert result.decision is EnvelopeStatus.NEEDS_HUMAN
    assert result.readiness.handoffs
    assert all(h.role.value == "document_controller" for h in result.readiness.handoffs)


def test_an_unreadable_file_is_listed_and_never_makes_a_package_ready() -> None:
    files = [*_files("rev3"), InputFile(name="document.pdf", data=b"%PDF-1.4 not a real pdf")]
    result = _assess(files)
    assert result.decision is not EnvelopeStatus.READY
    assert any(u.file_name == "document.pdf" for u in result.unknown) or any(
        i.doc_id for i in result.issues
    )


def test_a_policy_for_another_project_is_refused() -> None:
    with pytest.raises(ValueError, match="ALPHA"):
        assess_package(
            _files("rev3"), project_id="BETA", package_id="SWGR-A", as_of=AS_OF, policy=POLICY
        )


def test_a_package_of_no_known_type_is_refused() -> None:
    with pytest.raises(PackageTypeError):
        _assess([InputFile(name="note.eml", data=b"Subject: hello\n\nhello\n")], "PKG-9")
