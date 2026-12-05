"""The web app's weekly brief and evidence packets match what the actions package writes.

``just views-export`` writes ``apps/web/src/preview/brief.json`` and the printable packets
under ``apps/web/public/packets``. The brief must parse, and every packet in the index must
exist and print the digest the index records.
"""

from __future__ import annotations

import json
from pathlib import Path

from releasegate_actions.views_export import BriefSnapshot, PacketEntry

WEB = Path(__file__).resolve().parents[1] / "apps" / "web"
PACKETS = WEB / "public" / "packets"


def _brief() -> BriefSnapshot:
    text = (WEB / "src" / "preview" / "brief.json").read_text(encoding="utf-8")
    return BriefSnapshot.model_validate_json(text)


def _index() -> list[PacketEntry]:
    rows = json.loads((PACKETS / "index.json").read_text(encoding="utf-8"))
    return [PacketEntry.model_validate(r) for r in rows]


def test_the_brief_parses_and_is_marked_synthetic() -> None:
    snapshot = _brief()
    assert snapshot.brief.synthetic_data
    assert snapshot.text.startswith("Weekly release briefing")
    assert "SYNTHETIC DATA" in snapshot.text


def test_every_package_in_the_brief_has_a_packet_with_its_run() -> None:
    runs = {(p.project_id, p.package_id): p.run_id for p in _brief().brief.packages}
    packets = {(e.project_id, e.package_id): e.run_id for e in _index()}
    assert packets == runs


def test_every_packet_prints_its_digest_and_status() -> None:
    for entry in _index():
        page = (PACKETS / entry.file).read_text(encoding="utf-8")
        assert entry.verdict_sha256 in page
        assert entry.run_id in page
        assert "Synthetic data" in page
