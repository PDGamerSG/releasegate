"""Golden envelopes: fixed JSON documents that must keep validating unchanged.

``spec_section8_example.json`` is the SPEC §8 example. Only its placeholders were
replaced: the elided ``sha256`` values with real digests and ``run_01J...`` with a full
ULID, because the contract requires both to be well formed.
"""

import json
from pathlib import Path

import pytest

from releasegate_core.enums import EnvelopeStatus, Role, RuleStatus, ToolName
from releasegate_core.envelope import Envelope

GOLDEN = Path(__file__).parent / "golden"
FILES = sorted(GOLDEN.glob("*.json"))


@pytest.mark.parametrize("path", FILES, ids=[p.stem for p in FILES])
def test_golden_envelope_validates_and_round_trips(path: Path) -> None:
    raw = json.loads(path.read_text())
    envelope = Envelope.model_validate(raw)
    again = Envelope.model_validate_json(envelope.to_json())
    assert again == envelope
    assert again.model_dump(mode="json")["schema"] == raw["schema"]


def test_spec_section8_example_semantics() -> None:
    envelope = Envelope.model_validate_json((GOLDEN / "spec_section8_example.json").read_text())
    assert envelope.tool is ToolName.CHECK_RELEASE_READINESS
    assert envelope.status is EnvelopeStatus.BLOCKED
    assert envelope.synthetic_data is True
    assert envelope.as_of.utcoffset() is not None
    (finding,) = envelope.findings
    assert finding.rule == "R5"
    assert finding.status is RuleStatus.FAIL
    assert [e.quote for e in finding.evidence] == [
        "Main breaker 4000AF/4000AT",
        "MAIN: 3200AF/3200AT",
    ]
    assert envelope.handoff is not None
    assert envelope.handoff.role is Role.ENGINEER_OF_RECORD


def test_window_golden_names_the_supplier_question() -> None:
    envelope = Envelope.model_validate_json((GOLDEN / "window_needs_human.json").read_text())
    assert envelope.handoff is not None
    assert envelope.handoff.role is Role.SUPPLIER
    assert envelope.handoff.question is not None
    assert "lead time" in envelope.handoff.question
