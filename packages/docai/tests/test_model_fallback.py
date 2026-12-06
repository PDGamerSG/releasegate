"""Exercise missing fields through ingestion, with only the model transport faked."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from releasegate_core.enums import (
    ClockBasis,
    Disposition,
    EnvelopeStatus,
    PackageType,
    RuleStatus,
    WeekType,
)
from releasegate_core.envelope import Envelope
from releasegate_core.policy import load_policy
from releasegate_core.records import PackageRecords
from releasegate_docai.extract.fallback import ExtractionFallback
from releasegate_docai.extract.po import read_purchase_order
from releasegate_docai.grounding import is_grounded_in
from releasegate_docai.ingest import IngestedDocuments, InputFile, folder_files, ingest_documents
from releasegate_docai.llm.cassettes import Cassette, RawResponse, request_key
from releasegate_docai.llm.client import ModelClient, Transport
from releasegate_docai.pages import read_pdf
from releasegate_rules.readiness import check_release_readiness

from .conftest import DATA, text_pdf
from .test_llm_client import Clock, FakeTransport, client

AS_OF = datetime(2026, 12, 7, tzinfo=UTC)
ORDER = [
    "Purchase Order",
    "Procurement reference | PO-991",
    "Revision: 2",
    "Issue date: 2026-10-01",
    "Commercial state | Executed",
    "Contract sum | USD 800,000",
]
QUOTE = [
    "Quotation",
    "Quote no.: Q-7731",
    "Fabrication allowance (weeks): 30-36",
    "Time basis: working weeks",
    "Clock start: release to manufacture",
]


def span(text: str, page: int = 1) -> dict[str, Any]:
    return {"text": text, "page": page}


class ExtractionTransport(FakeTransport):
    def __init__(self, **answers: Any) -> None:
        super().__init__()
        self.answers = answers

    def send(self, params: dict[str, Any]) -> RawResponse:
        schema = params["output_config"]["format"]["schema"]
        fields = schema["properties"]
        self.text = json.dumps(
            {field: self.answers[field] for field in fields if field in self.answers}
        )
        return super().send(params)


def reply(**fields: Any) -> ExtractionTransport:
    return ExtractionTransport(**fields)


def ingest(
    data: bytes, model: ModelClient | None = None, *, name: str = "supplier.pdf"
) -> IngestedDocuments:
    return ingest_documents(
        [InputFile(name, data)],
        project_id="ALPHA",
        package_id="UPS-1",
        as_of=AS_OF,
        synthetic_data=True,
        llm_client=model,
    )


def readiness(records: PackageRecords, *, commercial_required: bool = True) -> Envelope:
    policy = load_policy(Path("policies/alpha.yaml"))
    if not commercial_required:
        policy = policy.model_copy(
            update={
                "commercial": policy.commercial.model_copy(
                    update={"require_confirmed_price": False}
                )
            }
        )
    return check_release_readiness(records, policy)


def ups_with_quote(data: bytes, model: ModelClient) -> IngestedDocuments:
    files = [
        item for item in folder_files(DATA / "ALPHA", "UPS-1") if item.name != "Q-UPS-0418.pdf"
    ]
    files.append(InputFile("supplier.pdf", data))
    return ingest_documents(
        files,
        project_id="ALPHA",
        package_id="UPS-1",
        as_of=AS_OF,
        synthetic_data=True,
        llm_client=model,
    )


def test_recovers_po_identity_and_keeps_deterministic_revision(tmp_path: Path) -> None:
    transport = reply(
        po_number=span("PO-991"),
        total_value=span(ORDER[5]),
        status=span(ORDER[4]),
        executed=span(ORDER[4]),
    )
    data = text_pdf(ORDER)
    result = ingest(data, client(tmp_path, "live", transport)).result
    (order,) = result.records.po_revisions
    assert order.po_number.value == "PO-991"
    assert order.po_number.evidence.quote == "PO-991"
    assert order.po_number.evidence.page == 1
    assert order.po_number.evidence.bbox is not None
    assert order.po_number.evidence.method == "model_extracted"
    assert is_grounded_in(order.po_number.evidence, read_pdf(data))
    assert order.po_number.confidence < order.revision.confidence
    assert order.revision.value == "2"
    assert order.revision_date is not None
    assert order.revision_date.value.isoformat() == "2026-10-01"
    assert order.total_value is not None
    assert order.total_value.value == 800_000
    assert order.total_value.unit == "USD"
    assert order.executed is not None
    assert order.executed.value is True
    assert order.status is not None
    assert order.status.value == "active"
    schema = transport.sent[0]["output_config"]["format"]["schema"]
    assert set(schema["properties"]) == {"po_number"}
    assert (
        "Procurement reference | PO-991" in transport.sent[0]["messages"][0]["content"][0]["text"]
    )


@pytest.mark.parametrize(("printed", "page"), [("PO-9910", 1), ("PO-991", 2)])
def test_drops_invented_order_number_or_page(tmp_path: Path, printed: str, page: int) -> None:
    transport = reply(po_number=span(printed, page))
    result = ingest(text_pdf(ORDER), client(tmp_path, "live", transport)).result
    assert not result.records.po_revisions
    assert any(i.field == "po_number" and i.reason == "not_grounded" for i in result.issues)
    verdict = readiness(result.records, commercial_required=False)
    assert verdict.status is EnvelopeStatus.NEEDS_HUMAN
    assert any(f.rule == "R1" and f.status is RuleStatus.UNRESOLVED for f in verdict.findings)


def test_grounding_report_counts_invented_configuration_value(tmp_path: Path) -> None:
    model = client(tmp_path, "live", reply(input_voltage=span("490 V")))
    fallback = ExtractionFallback.configured(model)
    result = read_purchase_order(
        text_pdf(["Purchase Order", "PO No.: PO-991", "Revision: 2", "Mains | 480 V"]),
        doc_id="po",
        sha256="a" * 64,
        package_type=PackageType.UPS,
        fallback=fallback,
    )
    assert result.record is not None
    assert "input_voltage" not in result.record.attributes
    assert result.report.proposed["attributes.input_voltage"] == 1
    assert result.report.dropped["attributes.input_voltage"] == 1


def test_recovers_quote_range_basis_and_week_type(tmp_path: Path) -> None:
    transport = reply(
        lead_time=span(QUOTE[2]),
        week_type=span(QUOTE[3]),
        clock_basis=span(QUOTE[4]),
    )
    result = ingest(text_pdf(QUOTE), client(tmp_path, "live", transport)).result
    (quote,) = result.records.quotes
    assert quote.lead_time_min_weeks
    assert quote.lead_time_min_weeks.value == 30
    assert quote.lead_time_max_weeks
    assert quote.lead_time_max_weeks.value == 36
    assert quote.clock_basis
    assert quote.clock_basis.value is ClockBasis.FROM_RELEASE
    assert quote.week_type
    assert quote.week_type.value is WeekType.WORKING
    assert quote.supplier_question is None
    assert quote.ambiguities == []
    assert quote.clock_basis.evidence.quote == QUOTE[4]


def test_recovers_a_quote_without_a_deterministic_record(tmp_path: Path) -> None:
    data = text_pdf([QUOTE[0], *QUOTE[2:]])
    assert ingest(data, client(tmp_path, "replay")).result.records.quotes == []
    model = client(
        tmp_path,
        "live",
        reply(lead_time=span(QUOTE[2]), week_type=span(QUOTE[3]), clock_basis=span(QUOTE[4])),
    )
    (quote,) = ingest(data, model).result.records.quotes
    assert quote.lead_time_max_weeks is not None
    assert quote.lead_time_max_weeks.value == 36


def test_ambiguous_quote_keeps_supplier_handoff(tmp_path: Path) -> None:
    # SPEC §18.8. The document names two possible clock triggers.
    lines = [
        "Quotation",
        "Quote no.: Q-7731",
        "Lead time: 30-36 working weeks after PO or after release to manufacture.",
    ]
    transport = reply(clock_basis=span("after PO"))
    result = ups_with_quote(text_pdf(lines), client(tmp_path, "live", transport)).result
    (quote,) = result.records.quotes
    assert quote.clock_basis is None
    assert quote.ambiguities
    verdict = readiness(result.records)
    assert verdict.status is EnvelopeStatus.NEEDS_HUMAN
    assert any(h.role == "supplier" and h.question for h in verdict.handoffs)


@pytest.mark.parametrize(
    "model_lines",
    [
        QUOTE,
        [*QUOTE[:2], "Lead time: 30-36 weeks after release to manufacture.", QUOTE[3]],
    ],
)
def test_quote_confidence_uses_model_provenance(tmp_path: Path, model_lines: list[str]) -> None:
    deterministic = text_pdf(
        [
            "Quotation",
            "Quote No.: Q-7731",
            "Lead time: 30-36 working weeks after release to manufacture.",
        ]
    )
    model_layout = text_pdf(model_lines)
    base = readiness(ups_with_quote(deterministic, client(tmp_path, "replay")).result.records)
    model = client(
        tmp_path,
        "live",
        reply(
            lead_time=span(QUOTE[2]),
            week_type=span(QUOTE[3]),
            clock_basis=span(QUOTE[4]),
        ),
    )
    recovered = readiness(ups_with_quote(model_layout, model).result.records)
    assert base.status is recovered.status is EnvelopeStatus.READY
    assert recovered.confidence is not None
    assert base.confidence is not None
    assert recovered.confidence < base.confidence
    assert "model_extracted" in recovered.confidence_basis


def test_quote_cannot_use_validity_as_lead_time(tmp_path: Path) -> None:
    validity = "Offer validity (weeks): 4"
    data = text_pdf([*QUOTE[:2], validity, *QUOTE[3:]])
    model = client(
        tmp_path,
        "live",
        reply(
            lead_time=span(validity),
            week_type=span(QUOTE[3]),
            clock_basis=span(QUOTE[4]),
        ),
    )
    result = ups_with_quote(data, model).result
    assert result.records.quotes[0].lead_time_max_weeks is None
    verdict = readiness(result.records)
    assert verdict.status is EnvelopeStatus.NEEDS_HUMAN
    assert any(f.code == "R10.lead_time_basis_unstated" for f in verdict.findings)


def test_recovers_transmittal_reference_and_stamp_bound_to_rev_b(tmp_path: Path) -> None:
    # SPEC §18.4. The document mentions Rev C, but the stamp explicitly names Rev B.
    data = text_pdf(
        [
            "Document Transmittal",
            "Ref: T-091",
            "Forwarding target | 263353-991",
            "Forwarding issue | C",
            "Review stamp",
            "Review target | 263353-991",
            "Reviewed issue | B",
            "Review outcome: Approved",
            "Checked by | Ada Example",
            "Capacity | Engineer of Record",
            "Completed | 2026-10-04",
        ]
    )
    transport = reply(
        submittal_number=span("263353-991"),
        revision=span("C"),
        applies_to_revision=span("Reviewed issue | B"),
        disposition=span("Review outcome: Approved"),
        reviewer_name=span("Ada Example"),
        reviewer_role=span("Engineer of Record"),
        stamp_date=span("2026-10-04"),
    )
    result = ingest(data, client(tmp_path, "live", transport)).result.records
    (transmittal,) = result.transmittals
    (stamp,) = result.stamps
    assert transmittal.revision
    assert transmittal.revision.value == "C"
    assert stamp.applies_to_revision
    assert stamp.applies_to_revision.value == "B"
    assert stamp.disposition
    assert stamp.disposition.value is Disposition.APPROVED
    assert stamp.disposition.evidence.method == "model_extracted"
    assert stamp.stamp_date
    assert stamp.stamp_date.value.isoformat() == "2026-10-04"


def test_unmarked_stamp_option_cannot_become_approval(tmp_path: Path) -> None:
    # SPEC §18.10. A stamp with no readable selection is missing decisive evidence.
    transport = reply(disposition=span("Approved"))
    data = text_pdf(["Shop Drawing Submittal", "Review stamp", "[ ] Approved", "[ ] Rejected"])
    result = ingest(data, client(tmp_path, "live", transport)).result
    assert all(s.disposition is None for s in result.records.stamps)
    assert any(i.field == "stamp.disposition" and i.reason == "not_grounded" for i in result.issues)
    assert readiness(result.records, commercial_required=False).status is EnvelopeStatus.NEEDS_HUMAN


def test_invented_transmittal_disposition_requires_review(tmp_path: Path) -> None:
    files = folder_files(DATA / "ALPHA", "UPS-1")
    files.append(
        InputFile(
            "transmittal.pdf",
            text_pdf(
                [
                    "Document Transmittal",
                    "Ref: T-091",
                    "Revision C was forwarded.",
                ]
            ),
        )
    )
    model = client(tmp_path, "live", reply(disposition=span("Transmittal disposition: Approved")))
    result = ingest_documents(
        files,
        project_id="ALPHA",
        package_id="UPS-1",
        as_of=AS_OF,
        synthetic_data=True,
        llm_client=model,
    ).result
    verdict = readiness(result.records)
    assert verdict.status is EnvelopeStatus.NEEDS_HUMAN
    assert any(
        f.code == "R10.extraction_issue" and "transmittal.disposition" in f.detail
        for f in verdict.findings
    )


class TimedOut:
    def send(self, params: dict[str, Any]) -> RawResponse:
        raise TimeoutError("model timed out")


@pytest.mark.parametrize("transport", [TimedOut(), FakeTransport("invalid JSON")])
def test_model_failure_leaves_records_and_decision_unchanged(
    tmp_path: Path, transport: Transport
) -> None:
    data = text_pdf(ORDER)
    baseline = ingest(data, client(tmp_path, "replay")).result
    model = ModelClient(client(tmp_path, "live").settings, transport=transport)
    run = ingest(data, model)
    assert run.result.records == baseline.records
    assert (
        readiness(run.result.records, commercial_required=False).status
        is EnvelopeStatus.NEEDS_HUMAN
    )
    # A billed reply with invalid JSON still has usage. A transport timeout has no tokens.
    assert run.envelope.model_usage == model.meter.records
    (usage,) = run.envelope.model_usage
    if isinstance(transport, FakeTransport):
        assert usage.input_tokens == 1500
    else:
        assert (usage.input_tokens, usage.output_tokens, usage.cost_usd) == (0, 0, 0.0)


def test_replay_without_a_matching_cassette_is_a_byte_identical_no_op(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport = reply(po_number=span("PO-991"))
    data = text_pdf(ORDER)
    monkeypatch.setenv("RG_LLM_MODE", "replay")
    monkeypatch.setenv("RG_CASSETTE_DIR", str(tmp_path))
    default = ingest(data)
    explicit = ingest(data, client(tmp_path, "replay", transport))
    assert explicit.result.model_dump_json() == default.result.model_dump_json()
    assert explicit.envelope.model_usage == []
    assert transport.sent == []
    assert not explicit.result.records.po_revisions


def test_billed_extraction_and_matching_offline_replay(tmp_path: Path) -> None:
    transport = reply(po_number=span("PO-991"))
    live = client(tmp_path, "live", transport)
    data = text_pdf(ORDER)
    result = ingest(data, live)
    usage = result.envelope.model_usage
    assert usage == result.result.model_usage == live.meter.records
    assert usage
    for call in usage:
        assert call.model == "claude-sonnet-5-5"
        assert (call.input_tokens, call.output_tokens) == (1500, 200)
        assert call.cost_usd > 0
        assert call.latency_ms == 250
        assert call.prompt_id == "extract_missing_fields"
    for params in transport.sent.copy():
        live.store.save(
            Cassette(key=request_key(params), response=transport.send(params), latency_ms=250)
        )
    offline = ModelClient(client(tmp_path, "replay").settings, transport=TimedOut(), clock=Clock())
    replayed = ingest(data, offline)
    assert replayed.result.records.po_revisions[0].po_number.value == "PO-991"
    assert replayed.envelope.model_usage[0].cached is True
    assert replayed.result.records == result.result.records
    assert replayed.envelope.model_usage == offline.meter.records


def test_context_leaves_out_unknown_and_requested_fields(tmp_path: Path) -> None:
    transport = reply()
    ingest(text_pdf(QUOTE), client(tmp_path, "live", transport))
    (params,) = transport.sent
    payload = json.loads(params["messages"][0]["content"][0]["text"])
    requested = set(params["output_config"]["format"]["schema"]["properties"])
    assert "lead_time" in requested
    assert payload["known"] == {"quote_number": "Q-7731"}
