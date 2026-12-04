"""Label and value pairs from tables, mapped to the release-critical catalog."""

from __future__ import annotations

import json
from pathlib import Path
from typing import cast

from releasegate_core.catalog import load_catalog
from releasegate_core.enums import PackageType
from releasegate_docai.table_pairs import attribute_pairs, label_pairs
from releasegate_docai.tables import extract_tables

ROOT = Path(__file__).resolve().parents[3]
SYNTHETIC = ROOT / "data" / "synthetic"
PREFIX_TYPES = {
    "SWGR": PackageType.SWITCHGEAR,
    "SWBD": PackageType.SWITCHBOARD,
    "XFMR": PackageType.TRANSFORMER,
    "GEN": PackageType.GENERATOR,
    "UPS": PackageType.UPS,
    "ATS": PackageType.ATS,
    "PDU": PackageType.PDU,
}


def native_po_and_submittal_labels() -> list[dict[str, object]]:
    docs: list[dict[str, object]] = []
    for project in ("ALPHA", "BETA"):
        labels = json.loads((ROOT / "data" / "labels" / f"{project}.json").read_text())
        for scenario in labels["scenarios"]:
            for doc in scenario["documents"]:
                if doc["copy_kind"] == "native" and doc["doc_type"] in {
                    "purchase_order",
                    "submittal",
                }:
                    docs.append(doc)
    return docs


def test_po_header_pairs_keep_label_and_value_cells() -> None:
    path = SYNTHETIC / "ALPHA" / "SWGR-A" / "PO-ALPHA-1001_rev3.pdf"
    pairs = {p.label.text: p.value.text for p in label_pairs(extract_tables(path.read_bytes()))}
    assert pairs["PO Number"] == "PO-ALPHA-1001"
    assert pairs["Revision"] == "3"
    assert pairs["Status"] == "Executed"
    assert pairs["Main bus ampacity"] == "4000 A"


def test_shared_labels_map_to_every_candidate_and_unknown_labels_to_none() -> None:
    path = SYNTHETIC / "ALPHA" / "SWGR-A" / "PO-ALPHA-1001_rev3.pdf"
    catalog = load_catalog(PackageType.SWITCHGEAR)
    found = attribute_pairs(extract_tables(path.read_bytes()), catalog)
    by_label = {a.pair.label.text: a.keys for a in found}
    assert by_label["Main bus ampacity"] == ("main_bus_ampacity",)
    assert by_label["PO Number"] == ()


def test_attribute_labels_of_both_layouts_reach_the_catalog() -> None:
    expected = found = 0
    missing: list[str] = []
    for doc in native_po_and_submittal_labels():
        path = SYNTHETIC / str(doc["path"])
        tag = str(doc["path"]).split("/")[1]
        catalog = load_catalog(PREFIX_TYPES[tag.split("-")[0]])
        facts = cast(dict[str, str], doc["facts"])
        wanted = {k.split(".", 1)[1] for k in facts if k.startswith("attribute.")}
        keys = {
            k for a in attribute_pairs(extract_tables(path.read_bytes()), catalog) for k in a.keys
        }
        expected += len(wanted)
        found += len(wanted & keys)
        missing += [f"{path.name}:{k}" for k in sorted(wanted - keys)]
    assert expected > 500
    assert not missing, missing
