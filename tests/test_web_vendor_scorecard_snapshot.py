"""The web app's vendor scorecard snapshot meets the scorecard contract.

``apps/web/public/graph/index.json`` is written by ``just graph-export``. The vendors page
shows its ``scorecard`` when no API is configured, so every card must parse as a
:class:`VendorScorecard`, agree with the vendor exposure in the same file, and cite only
documents of the project snapshots, with the same sha256 and the same printed text.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

from releasegate_graph.insights import SignalKey, VendorScorecard

GRAPH = Path(__file__).resolve().parents[1] / "apps" / "web" / "public" / "graph"

QUOTE_PROP = {
    SignalKey.PO_REISSUE: "revision_quote",
    SignalKey.PO_HOLD: "status_quote",
    SignalKey.PO_CANCELLED: "status_quote",
    SignalKey.PO_UNSIGNED: "executed_quote",
}


def _index() -> dict[str, Any]:
    return json.loads((GRAPH / "index.json").read_text(encoding="utf-8"))


@cache
def _documents(project: str) -> dict[str, dict[str, Any]]:
    graph = json.loads((GRAPH / f"{project}.json").read_text(encoding="utf-8"))
    return {n["id"]: n for n in graph["nodes"] if n["label"] == "Document"}


def _cards() -> list[VendorScorecard]:
    return [VendorScorecard.model_validate(c) for c in _index()["scorecard"]]


def test_every_vendor_of_the_snapshot_has_a_scorecard() -> None:
    exposure = {(v["vendor_id"], v["orders"], tuple(v["projects"])) for v in _index()["vendors"]}
    cards = {(c.vendor_id, c.orders, tuple(c.projects)) for c in _cards()}
    assert cards == exposure


def test_every_card_lists_every_signal_once() -> None:
    for card in _cards():
        assert [s.key for s in card.signals] == list(SignalKey)


def test_every_cited_document_is_in_its_project_snapshot_with_its_text() -> None:
    cited = 0
    for card in _cards():
        for signal in card.signals:
            for doc in signal.documents:
                assert doc.project is not None
                node = _documents(doc.project)[doc.doc_id]
                assert node["props"]["sha256"] == doc.sha256
                if signal.key in QUOTE_PROP:
                    assert doc.quote == node["props"][QUOTE_PROP[signal.key]]
                cited += 1
    assert cited > 0
