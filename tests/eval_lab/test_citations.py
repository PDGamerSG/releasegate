"""The citation check opens the cited file by hash and finds the quote where it is cited."""

from __future__ import annotations

from pathlib import Path

import pytest
from reportlab.pdfgen.canvas import Canvas

from eval.citations import citation_found, manifest_index
from releasegate_core.enums import EvidenceKind
from releasegate_core.evidence import Evidence

ROOT = Path(__file__).resolve().parents[2]
DOCUMENTS = ROOT / "data" / "synthetic"


@pytest.fixture(scope="module")
def index() -> dict[str, Path]:
    return manifest_index(DOCUMENTS)


def _sha(index: dict[str, Path], name: str) -> str:
    return next(sha for sha, path in index.items() if path.name == name)


def _cite(index: dict[str, Path], name: str, quote: str, **where: object) -> Evidence:
    return Evidence.model_validate(
        {"doc_id": name, "sha256": _sha(index, name), "quote": quote} | where
    )


def test_a_pdf_quote_is_found_on_its_page(index: dict[str, Path]) -> None:
    assert citation_found(_cite(index, "PO-ALPHA-1001_rev3.pdf", "PO-ALPHA-1001", page=1), index)
    wrong = _cite(index, "PO-ALPHA-1001_rev3.pdf", "PO-ALPHA-9999", page=1)
    assert citation_found(wrong, index) is False


def test_a_pdf_quote_outside_its_box_is_not_found(index: dict[str, Path]) -> None:
    far = _cite(
        index, "PO-ALPHA-1001_rev3.pdf", "PO-ALPHA-1001", page=1, bbox=(0.0, 700.0, 20.0, 710.0)
    )
    assert citation_found(far, index) is False


def test_a_spreadsheet_quote_is_found_in_its_row(index: dict[str, Path]) -> None:
    name = "ALPHA_authority_matrix_rev0.xlsx"
    assert citation_found(_cite(index, name, "Issued 2026-03-16", row=3), index)
    assert citation_found(_cite(index, name, "Issued 2026-03-16", row=40), index) is False


def test_a_schedule_quote_is_found_only_in_its_field(tmp_path: Path) -> None:
    path = tmp_path / "schedule.xer"
    path.write_bytes(
        b"ERMHDR\r\n%T\tTASK\r\n%F\ttask_name\ttask_code\r\n"
        b"%R\tSWGR-A required on site\tSWGR-A-1007\r\n%E\r\n"
    )
    digest = "a" * 64
    index = {digest: path}
    location = {"sheet": "TASK", "row": 4, "column": "task_name"}
    assert citation_found(_cite(index, path.name, "SWGR-A", **location), index) is True
    assert citation_found(_cite(index, path.name, "SWGR-A-1007", **location), index) is False


def test_a_model_number_swapped_from_another_page_is_stopped(tmp_path: Path) -> None:
    path = tmp_path / "synthetic-gear.pdf"
    pdf = Canvas(str(path), invariant=True)
    pdf.drawString(72, 720, "SYNTHETIC DATA: Model RGX-804")
    pdf.showPage()
    pdf.drawString(72, 720, "SYNTHETIC DATA: Model RGY-619")
    pdf.save()
    index = {"a" * 64: path}
    assert citation_found(_cite(index, path.name, "RGX-804", page=1), index) is True
    assert citation_found(_cite(index, path.name, "RGY-619", page=2), index) is True
    assert citation_found(_cite(index, path.name, "RGY-619", page=1), index) is False


def test_an_email_quote_is_found_in_its_body(index: dict[str, Path]) -> None:
    name = "gen-1-comment-1-1.eml"
    found = _cite(index, name, "moves the vent 3 m from the generator air intake", locator="body")
    assert citation_found(found, index)


def test_an_email_date_is_found_in_its_header(index: dict[str, Path]) -> None:
    name = "gen-1-comment-1-2.eml"
    found = _cite(index, name, "Wed, 08 Jul 2026 16:45:00 +0530", locator="header:date")
    assert citation_found(found, index)
    wrong = _cite(index, name, "Thu, 09 Jul 2026 16:45:00 +0530", locator="header:date")
    assert citation_found(wrong, index) is False


def test_policy_citations_and_unknown_files_are_not_checked(index: dict[str, Path]) -> None:
    policy = Evidence(kind=EvidenceKind.POLICY, source="policies/alpha.yaml", quote="x")
    assert citation_found(policy, index) is None
    unknown = Evidence(doc_id="x", sha256="f" * 64, page=1, quote="x")
    assert citation_found(unknown, index) is None


def test_every_citation_the_web_brief_shows_is_printed_where_it_is_cited(
    index: dict[str, Path],
) -> None:
    from releasegate_actions.views_export import BriefSnapshot

    path = ROOT / "apps" / "web" / "src" / "preview" / "brief.json"
    brief = BriefSnapshot.model_validate_json(path.read_text(encoding="utf-8")).brief
    cited = [e for p in brief.packages for f in p.findings for e in f.evidence]
    cited += [e for p in brief.packages if p.window for e in p.window.citations]
    results = [citation_found(e, index) for e in cited]
    checked = [r for r in results if r is not None]
    assert len(checked) >= 40
    assert all(checked)
