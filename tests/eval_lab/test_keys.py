from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from eval.keys import (
    KEY_SCHEMA,
    AnswerKey,
    DateRange,
    dump_key,
    key_files,
    key_path,
    load_key,
    write_key,
)
from releasegate_core.enums import DecisionStatus, Role, RuleId

SHA = "a" * 64


def key_data(**changes: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "schema": KEY_SCHEMA,
        "synthetic": True,
        "project": "ALPHA",
        "package_tag": "SWGR-A",
        "as_of": "2026-12-07",
        "expected_status": "blocked",
        "failing_rules": ["R5"],
        "handoff_role": "buyer",
        "release_date_range": {"earliest": "2027-01-04", "latest": "2027-01-08"},
        "rationale": "PO Rev 3 raises the main bus after Rev B was approved at 3200 A.",
        "author": "author-a",
        "written_on": "2026-12-04",
        "documents": [{"path": "ALPHA/SWGR-A/T-0158.pdf", "sha256": SHA}],
    }
    data.update(changes)
    return data


def test_a_blocked_key_round_trips(tmp_path: Path) -> None:
    key = AnswerKey.model_validate(key_data())
    assert key.case_id == "ALPHA/SWGR-A"
    assert key.failing_rules == [RuleId.R5]
    assert key.handoff_role is Role.BUYER
    path = write_key(tmp_path, key)
    assert path == key_path(tmp_path, "ALPHA", "SWGR-A")
    assert load_key(path) == key
    assert key_files(tmp_path) == [path]


def test_dumped_keys_are_canonical() -> None:
    key = AnswerKey.model_validate(key_data())
    text = dump_key(key)
    assert text.endswith("}\n")
    assert text.index('"schema"') < text.index('"project"') < text.index('"documents"')
    assert dump_key(AnswerKey.model_validate_json(text)) == text


def test_ready_keys_have_no_failing_rules_or_handoff() -> None:
    ready = key_data(expected_status="ready", failing_rules=[], handoff_role=None)
    assert AnswerKey.model_validate(ready).expected_status is DecisionStatus.READY
    with pytest.raises(ValidationError, match="no failing or unresolved"):
        AnswerKey.model_validate(ready | {"unresolved_rules": ["R10"]})
    with pytest.raises(ValidationError, match="no hand-off"):
        AnswerKey.model_validate(ready | {"handoff_role": "buyer"})


def test_blocked_keys_name_a_failing_rule_and_a_role() -> None:
    with pytest.raises(ValidationError, match="at least one failing rule"):
        AnswerKey.model_validate(key_data(failing_rules=[]))
    with pytest.raises(ValidationError, match="names the hand-off role"):
        AnswerKey.model_validate(key_data(handoff_role=None))


def test_needs_human_keys_name_an_unresolved_rule_and_no_failing_one() -> None:
    base = key_data(expected_status="needs_human", failing_rules=[], unresolved_rules=["R3"])
    assert AnswerKey.model_validate(base).unresolved_rules == [RuleId.R3]
    with pytest.raises(ValidationError, match="use blocked"):
        AnswerKey.model_validate(base | {"failing_rules": ["R5"]})
    with pytest.raises(ValidationError, match="at least one unresolved rule"):
        AnswerKey.model_validate(base | {"unresolved_rules": []})


def test_rule_lists_are_unique_and_disjoint() -> None:
    with pytest.raises(ValidationError, match="twice"):
        AnswerKey.model_validate(key_data(failing_rules=["R5", "R5"]))
    with pytest.raises(ValidationError, match="both fail and be unresolved"):
        AnswerKey.model_validate(key_data(unresolved_rules=["R5"]))


def test_documents_belong_to_the_project_and_are_listed_once() -> None:
    other = [{"path": "BETA/SWBD-B1/x.pdf", "sha256": SHA}]
    with pytest.raises(ValidationError, match="under ALPHA/"):
        AnswerKey.model_validate(key_data(documents=other))
    twice = [{"path": "ALPHA/SWGR-A/T-0158.pdf", "sha256": SHA}] * 2
    with pytest.raises(ValidationError, match="file twice"):
        AnswerKey.model_validate(key_data(documents=twice))
    with pytest.raises(ValidationError):
        AnswerKey.model_validate(key_data(documents=[]))


def test_unknown_fields_and_bad_values_are_rejected() -> None:
    with pytest.raises(ValidationError):
        AnswerKey.model_validate(key_data(decision_notes="extra"))
    with pytest.raises(ValidationError):
        AnswerKey.model_validate(key_data(expected_status="probably_ready"))
    with pytest.raises(ValidationError):
        AnswerKey.model_validate(key_data(author="Author A"))
    with pytest.raises(ValidationError):
        AnswerKey.model_validate(key_data(synthetic=False))


def test_date_ranges_are_ordered_and_inclusive() -> None:
    window = DateRange(earliest=date(2027, 1, 4), latest=date(2027, 1, 8))
    assert window.contains(date(2027, 1, 4))
    assert window.contains(date(2027, 1, 8))
    assert not window.contains(date(2027, 1, 9))
    with pytest.raises(ValidationError, match="before earliest"):
        DateRange(earliest=date(2027, 1, 8), latest=date(2027, 1, 4))
