"""Projection of synthetic Project Alpha, checked against what its documents print."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from releasegate_graph.model import EdgeType, Graph, NodeLabel
from releasegate_graph.project import (
    document_id,
    package_id,
    po_id,
    project_folder,
    project_id,
    vendor_id,
)

SYNTHETIC = Path(__file__).resolve().parents[3] / "data" / "synthetic"


def names(graph: Graph, label: NodeLabel) -> set[str]:
    return {n.name for n in graph.of_label(label)}


def test_alpha_has_one_project_and_its_six_package_folders(alpha: Graph) -> None:
    assert names(alpha, NodeLabel.PROJECT) == {"Alpha"}
    assert names(alpha, NodeLabel.PACKAGE) == {
        "GEN-1",
        "SWBD-1",
        "SWGR-A",
        "SWGR-B",
        "UPS-1",
        "XFMR-2",
    }
    has = {e.target for e in alpha.of_type(EdgeType.HAS_PACKAGE)}
    assert has == {package_id("ALPHA", n) for n in names(alpha, NodeLabel.PACKAGE)}


def test_every_manifest_file_is_a_document_filed_under_its_folder(alpha: Graph) -> None:
    manifest = json.loads((SYNTHETIC / "ALPHA" / "manifest.json").read_text())
    shas = {f["sha256"] for f in manifest["files"]}
    assert {n.id for n in alpha.of_label(NodeLabel.DOCUMENT)} == {document_id(s) for s in shas}
    filed = {(e.source, e.target) for e in alpha.of_type(EdgeType.FILED_UNDER)}
    for f in manifest["files"]:
        folder = f["path"].split("/")[0]
        target = project_id("ALPHA") if folder == "project" else package_id("ALPHA", folder)
        assert (document_id(f["sha256"]), target) in filed


def test_byte_identical_copies_are_one_document_with_both_paths(alpha: Graph) -> None:
    copies = [n for n in alpha.of_label(NodeLabel.DOCUMENT) if n.props.get("copies") == 2]
    assert len(copies) == 1
    paths = copies[0].props["paths"]
    assert isinstance(paths, list)
    assert sorted(paths) == ["UPS-1/PO-ALPHA-1012_rev1.pdf", "UPS-1/PO1012 revised delivery.pdf"]


def test_swgr_a_purchase_order_revisions_chain_back_to_rev_0(alpha: Graph) -> None:
    order = po_id("ALPHA", "PO-ALPHA-1001")
    revisions = {
        e.source: str(e.props["revision"])
        for e in alpha.of_type(EdgeType.REVISION_OF)
        if e.target == order
    }
    assert sorted(revisions.values()) == ["0", "1", "2", "3"]
    by_revision = {rev: doc for doc, rev in revisions.items()}
    chain = {(e.source, e.target) for e in alpha.of_type(EdgeType.SUPERSEDES)}
    for later, earlier in (("3", "2"), ("2", "1"), ("1", "0")):
        assert (by_revision[later], by_revision[earlier]) in chain
    rev3 = alpha.node(by_revision["3"])
    assert rev3 is not None
    assert rev3.props["po_status"] == "active"
    assert rev3.props["executed"] is True
    assert rev3.props["total_value"] == "1268500.00"


def test_status_and_signature_keep_the_text_they_were_read_from(alpha: Graph) -> None:
    """A hold or a missing signature can be cited from the graph without the PDF."""
    revisions = [alpha.node(e.source) for e in alpha.of_type(EdgeType.REVISION_OF)]
    assert revisions
    for doc in revisions:
        assert doc is not None
        assert doc.props["status_quote"] == "Executed"
        assert doc.props["executed_quote"] == "Executed"


def test_purchase_orders_name_their_vendor_and_package(alpha: Graph) -> None:
    order = po_id("ALPHA", "PO-ALPHA-1001")
    supplied = {(e.source, e.target) for e in alpha.of_type(EdgeType.SUPPLIED_BY)}
    assert (order, vendor_id("Thornbury Cross Energy Apparatus")) in supplied
    ordered = {(e.source, e.target) for e in alpha.of_type(EdgeType.ORDERED_FOR)}
    assert (order, package_id("ALPHA", "SWGR-A")) in ordered
    assert len(alpha.of_label(NodeLabel.PURCHASE_ORDER)) == 6


def test_email_senders_recipients_and_replies(alpha: Graph) -> None:
    emails = [n for n in alpha.of_label(NodeLabel.DOCUMENT) if n.props.get("format") == "eml"]
    assert len(emails) == 6
    senders = {e.target for e in alpha.of_type(EdgeType.SENT)}
    assert senders == {n.id for n in emails}
    for edge in alpha.of_type(EdgeType.SENT_TO):
        assert alpha.node(edge.target) is not None
    replies = alpha.of_type(EdgeType.REPLIES_TO)
    assert replies
    email_ids = {n.id for n in emails}
    assert all(e.source in email_ids and e.target in email_ids for e in replies)


def test_people_carry_only_their_address_and_domain(alpha: Graph) -> None:
    for person in alpha.of_label(NodeLabel.PERSON):
        address = person.props["address"]
        assert isinstance(address, str)
        assert "@" in address
        assert set(person.props) == {"address", "domain", "synthetic"}


def test_unreadable_files_stay_unknown_and_create_no_records(tmp_path: Path) -> None:
    folder = tmp_path / "TEST"
    (folder / "PKG-1").mkdir(parents=True)
    junk = b"%PDF-1.7 this is not a readable PDF"
    junk_sha = hashlib.sha256(junk).hexdigest()
    (folder / "PKG-1" / "scan.pdf").write_bytes(junk)
    email = SYNTHETIC / "ALPHA" / "GEN-1"
    source = next(email.glob("*.eml"))
    shutil.copy(source, folder / "PKG-1" / source.name)
    files = [
        {"path": "PKG-1/scan.pdf", "sha256": junk_sha, "bytes": len(junk)},
        {
            "path": f"PKG-1/{source.name}",
            "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "bytes": source.stat().st_size,
        },
    ]
    manifest = {
        "schema": "releasegate-manifest/1",
        "project": "TEST",
        "synthetic": True,
        "as_of": "2026-12-07",
        "files": files,
    }
    (folder / "manifest.json").write_text(json.dumps(manifest))
    graph = project_folder(folder)
    scan = graph.node(document_id(junk_sha))
    assert scan is not None
    assert scan.props["doc_type"] == "unknown"
    assert graph.of_label(NodeLabel.PURCHASE_ORDER) == []
    assert graph.of_type(EdgeType.SENT)
