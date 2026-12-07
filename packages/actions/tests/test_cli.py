"""python -m releasegate_actions: draft every package of an envelope file."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from releasegate_actions.__main__ import draft_file, main
from releasegate_core.drafts import DraftActionsResult
from releasegate_core.envelope import Envelope

from .conftest import configuration_mismatch, open_note, ready_verdict


def envelope_file(tmp_path: Path, entries: list[dict[str, object]]) -> Path:
    path = tmp_path / "envelopes.json"
    path.write_text(json.dumps({"packages": entries}), encoding="utf-8")
    return path


def entry(package: str, *envelopes: Envelope) -> dict[str, object]:
    return {
        "project_id": "ALPHA",
        "package_id": package,
        "envelopes": [e.model_dump(mode="json") for e in envelopes],
    }


def test_each_package_gets_its_draft_actions_envelope(tmp_path: Path) -> None:
    source = envelope_file(
        tmp_path,
        [
            entry("SWGR-A", configuration_mismatch(), open_note()),
            entry("SWGR-B", ready_verdict(package="SWGR-B")),
        ],
    )
    out = tmp_path / "drafts" / "alpha.json"
    assert main([str(source), "--out", str(out)]) == 0
    document = json.loads(out.read_text(encoding="utf-8"))
    assert document["synthetic_data"] is True
    assert [p["package_id"] for p in document["packages"]] == ["SWGR-A", "SWGR-B"]
    first, second = (p["drafts"] for p in document["packages"])
    assert first["tool"] == "draft_actions"
    result = DraftActionsResult.model_validate(second["result"])
    assert result.drafts == []
    assert "only by assess_package" in result.withheld[0]


def test_an_entry_whose_envelopes_name_another_package_is_refused() -> None:
    with pytest.raises(ValueError, match="holds envelopes for ALPHA/SWGR-B"):
        draft_file({"packages": [entry("SWGR-A", ready_verdict(package="SWGR-B"))]})


def test_a_bad_file_exits_non_zero(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "broken.json"
    source.write_text("{not json", encoding="utf-8")
    assert main([str(source)]) == 1
    assert "cannot draft from" in capsys.readouterr().err


def test_without_out_it_writes_to_stdout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = envelope_file(tmp_path, [entry("SWGR-A", configuration_mismatch())])
    assert main([str(source)]) == 0
    assert json.loads(capsys.readouterr().out)["packages"][0]["package_id"] == "SWGR-A"
