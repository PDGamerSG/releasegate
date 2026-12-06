"""The web app's drafts snapshot is draft_actions output that still meets the contract.

``apps/web/src/preview/drafts.json`` is written by ``just drafts-export`` from the preview
envelopes. The drafts page shows it when no API is configured, so it must parse as
``draft_actions`` envelopes, stay labelled synthetic, never claim to be sent, and show
every citation's quote in the text a person approves.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from releasegate_core.drafts import DraftActionsResult
from releasegate_core.enums import DraftKind, EnvelopeStatus, ToolName
from releasegate_core.envelope import Envelope

PREVIEW = Path(__file__).resolve().parents[1] / "apps" / "web" / "src" / "preview"
SNAPSHOT = PREVIEW / "drafts.json"
ENGINE = PREVIEW / "engine" / "alpha.json"


def _packages() -> list[dict[str, Any]]:
    return json.loads(SNAPSHOT.read_text(encoding="utf-8"))["packages"]


def test_the_snapshot_covers_every_preview_package() -> None:
    tags = [p["package_id"] for p in _packages()]
    assert sorted(tags) == ["GEN-1", "SWBD-1", "SWGR-A", "SWGR-B", "UPS-1", "XFMR-2"]


@pytest.mark.parametrize("entry", _packages(), ids=lambda p: p["package_id"])
def test_each_entry_is_a_synthetic_draft_actions_envelope(entry: dict[str, Any]) -> None:
    envelope = Envelope.model_validate(entry["drafts"])
    assert envelope.tool is ToolName.DRAFT_ACTIONS
    assert envelope.status is EnvelopeStatus.OK
    assert envelope.package_id == entry["package_id"]
    assert envelope.synthetic_data is True
    result = DraftActionsResult.model_validate(envelope.result)
    assert result.drafts
    for draft in result.drafts:
        assert draft.status == "draft"
        assert draft.body.startswith("DRAFT. Not sent.")
        for citation in draft.citations:
            assert f'"{citation.quote}"' in draft.body


def test_release_letters_come_only_from_the_ready_packages() -> None:
    ready = {"ready", "ready_partial"}
    engine = json.loads(ENGINE.read_text(encoding="utf-8"))
    status = {p["package_id"]: p["readiness"]["status"] for p in engine["packages"]}
    for package in _packages():
        result = DraftActionsResult.model_validate(package["drafts"]["result"])
        letter = any(d.kind is DraftKind.RELEASE_LETTER for d in result.drafts)
        if status[package["package_id"]] not in ready:
            assert not letter, package["package_id"]
        elif not letter:
            # A ready package's letter is held back only with the reason stated, for
            # example a quote whose validity has lapsed.
            assert any(w.startswith("Release letter withheld: ") for w in result.withheld)
