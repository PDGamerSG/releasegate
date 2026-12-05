"""Vendor scorecard: counts of documents, each one cited, and never a score."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from releasegate_graph.insights import (
    SignalKey,
    VendorScorecard,
    VendorSignal,
    vendor_exposure,
    vendor_scorecard,
)
from releasegate_graph.model import EdgeType, Graph, GraphBuilder, NodeLabel, PropValue
from releasegate_graph.project import vendor_id

ACME = "vendor:acme"
BOLT = "vendor:bolt"


def _po_doc(
    b: GraphBuilder, doc: str, order: str, revision: str, package: str, **props: PropValue
) -> None:
    fields: dict[str, PropValue] = {
        "project": "X",
        "package": package,
        "file": f"{doc}.pdf",
        "sha256": f"sha-{doc}",
        "doc_type": "purchase_order",
        "po_number": order.rsplit("/", 1)[-1],
        "revision": revision,
        "revision_quote": f"Rev. {revision}",
        "po_status": "active",
        "status_quote": "Active",
        "executed": True,
        "executed_quote": "Executed",
    }
    fields.update(props)
    b.node(f"doc:{doc}", NodeLabel.DOCUMENT, f"{doc}.pdf", **fields)
    b.edge(f"doc:{doc}", EdgeType.REVISION_OF, order, revision=revision)


def _filed(b: GraphBuilder, doc: str, package: str, doc_type: str) -> None:
    b.node(
        f"doc:{doc}",
        NodeLabel.DOCUMENT,
        f"{doc}.pdf",
        project="X",
        package=package,
        file=f"{doc}.pdf",
        sha256=f"sha-{doc}",
        doc_type=doc_type,
    )
    b.edge(f"doc:{doc}", EdgeType.FILED_UNDER, f"package:X/{package}")


def _graph() -> Graph:
    """Project X.

    * P1 is ordered only from Acme: order 1 has revisions 0, 1 (with a copy), 2 on hold
      and unsigned; review comments and a submittal are filed under P1.
    * P2 is ordered from Acme and from Bolt, so its review comments count for neither.
    * P3 is ordered from Bolt and from an order whose supplier could not be read.
    """
    b = GraphBuilder()
    b.node("project:X", NodeLabel.PROJECT, "X", project="X")
    for tag in ("P1", "P2", "P3"):
        b.node(f"package:X/{tag}", NodeLabel.PACKAGE, tag, project="X", package=tag)
    b.node(ACME, NodeLabel.VENDOR, "Acme Switchgear")
    b.node(BOLT, NodeLabel.VENDOR, "Bolt Transformers")
    orders = {"1": ("P1", ACME), "2": ("P2", ACME), "3": ("P2", BOLT), "4": ("P3", BOLT)}
    for number, (tag, vendor) in orders.items():
        order = f"po:X/PO-{number}"
        b.node(order, NodeLabel.PURCHASE_ORDER, f"PO-{number}", project="X", package=tag)
        b.edge(order, EdgeType.SUPPLIED_BY, vendor)
        b.edge(order, EdgeType.ORDERED_FOR, f"package:X/{tag}")
    b.node("po:X/PO-5", NodeLabel.PURCHASE_ORDER, "PO-5", project="X", package="P3")
    b.edge("po:X/PO-5", EdgeType.ORDERED_FOR, "package:X/P3")

    _po_doc(b, "po1-r0", "po:X/PO-1", "0", "P1")
    _po_doc(b, "po1-r1", "po:X/PO-1", "1", "P1")
    _po_doc(b, "po1-r1-copy", "po:X/PO-1", "1", "P1")
    _po_doc(
        b,
        "po1-r2",
        "po:X/PO-1",
        "2",
        "P1",
        po_status="on_hold",
        status_quote="ON HOLD",
        executed=False,
        executed_quote="Not executed",
    )
    _po_doc(b, "po2-r0", "po:X/PO-2", "0", "P2", po_status="cancelled", status_quote="CANCELLED")
    _po_doc(b, "po3-rA", "po:X/PO-3", "A", "P2")
    _po_doc(b, "po4-r1", "po:X/PO-4", "1", "P3")

    _filed(b, "p1-comments", "P1", "review_comments")
    _filed(b, "p1-submittal", "P1", "submittal")
    _filed(b, "p1-quote", "P1", "quote")
    _filed(b, "p2-comments", "P2", "review_comments")
    _filed(b, "p3-comments", "P3", "review_comments")
    return b.build()


@pytest.fixture(scope="module")
def cards() -> dict[str, VendorScorecard]:
    return {c.vendor_id: c for c in vendor_scorecard(_graph())}


def signal(card: VendorScorecard, key: SignalKey) -> VendorSignal:
    [found] = [s for s in card.signals if s.key is key]
    return found


def files(card: VendorScorecard, key: SignalKey) -> list[str]:
    return [d.file for d in signal(card, key).documents]


def test_every_vendor_has_every_signal_in_a_fixed_order(cards: dict[str, VendorScorecard]) -> None:
    for card in cards.values():
        assert [s.key for s in card.signals] == list(SignalKey)


def test_revisions_after_the_first_on_file_are_reissues_and_copies_count_once(
    cards: dict[str, VendorScorecard],
) -> None:
    acme = cards[ACME]
    assert files(acme, SignalKey.PO_REISSUE) == ["po1-r1-copy.pdf", "po1-r2.pdf"]
    assert [d.quote for d in signal(acme, SignalKey.PO_REISSUE).documents] == ["Rev. 1", "Rev. 2"]


def test_an_order_whose_first_revision_on_file_is_not_zero_has_no_reissue(
    cards: dict[str, VendorScorecard],
) -> None:
    assert signal(cards[BOLT], SignalKey.PO_REISSUE).count == 0


def test_holds_cancellations_and_missing_signatures_cite_the_printed_text(
    cards: dict[str, VendorScorecard],
) -> None:
    acme = cards[ACME]
    [hold] = signal(acme, SignalKey.PO_HOLD).documents
    assert (hold.file, hold.quote, hold.sha256) == ("po1-r2.pdf", "ON HOLD", "sha-po1-r2")
    [cancelled] = signal(acme, SignalKey.PO_CANCELLED).documents
    assert (cancelled.po_number, cancelled.quote) == ("PO-2", "CANCELLED")
    [unsigned] = signal(acme, SignalKey.PO_UNSIGNED).documents
    assert (unsigned.revision, unsigned.quote) == ("2", "Not executed")


def test_package_documents_count_only_where_the_vendor_is_the_only_supplier(
    cards: dict[str, VendorScorecard],
) -> None:
    acme, bolt = cards[ACME], cards[BOLT]
    assert files(acme, SignalKey.REVIEW_COMMENTS) == ["p1-comments.pdf"]
    assert files(acme, SignalKey.SUBMITTAL) == ["p1-submittal.pdf"]
    assert acme.packages == ["X/P1", "X/P2"]
    assert acme.shared_packages == ["X/P2"]
    assert signal(bolt, SignalKey.REVIEW_COMMENTS).count == 0
    assert bolt.shared_packages == ["X/P2", "X/P3"]


def test_no_signal_means_a_count_of_zero_with_no_documents(
    cards: dict[str, VendorScorecard],
) -> None:
    bolt = cards[BOLT]
    for key in (SignalKey.PO_HOLD, SignalKey.PO_CANCELLED, SignalKey.PO_UNSIGNED):
        assert signal(bolt, key) == VendorSignal(key=key, count=0, documents=[])


def test_a_count_that_differs_from_its_documents_is_refused() -> None:
    with pytest.raises(ValidationError, match="count 2 but 0 documents"):
        VendorSignal(key=SignalKey.PO_HOLD, count=2, documents=[])


def test_the_scorecard_carries_no_score() -> None:
    fields = set(VendorScorecard.model_fields) | set(VendorSignal.model_fields)
    assert not {f for f in fields if any(w in f for w in ("score", "risk", "rank", "weight"))}


def test_alpha_thornbury_reissues_are_the_swgr_a_revisions(alpha: Graph) -> None:
    cards = {c.vendor_id: c for c in vendor_scorecard(alpha)}
    thornbury = cards[vendor_id("Thornbury Cross Energy Apparatus")]
    reissues = signal(thornbury, SignalKey.PO_REISSUE).documents
    assert [(d.po_number, d.revision, d.quote) for d in reissues] == [
        ("PO-ALPHA-1001", "1", "1"),
        ("PO-ALPHA-1001", "2", "2"),
        ("PO-ALPHA-1001", "3", "3"),
    ]
    assert files(thornbury, SignalKey.REVIEW_COMMENTS) == [
        "262300-003_RevA_comments.pdf",
        "262300-004_RevA_comments.pdf",
    ]


def test_every_cited_document_is_on_the_graph_with_its_own_text(alpha_beta: Graph) -> None:
    nodes = {n.id: n for n in alpha_beta.nodes}
    quote_of = {
        SignalKey.PO_REISSUE: "revision_quote",
        SignalKey.PO_HOLD: "status_quote",
        SignalKey.PO_CANCELLED: "status_quote",
        SignalKey.PO_UNSIGNED: "executed_quote",
    }
    for card in vendor_scorecard(alpha_beta):
        for item in card.signals:
            for doc in item.documents:
                node = nodes[doc.doc_id]
                assert node.label is NodeLabel.DOCUMENT
                assert doc.sha256 == node.props["sha256"]
                if item.key in quote_of:
                    assert doc.quote == node.props[quote_of[item.key]]


def test_scorecard_and_exposure_agree_on_vendors_and_orders(alpha_beta: Graph) -> None:
    exposure = {(r.vendor_id, r.orders, tuple(r.projects)) for r in vendor_exposure(alpha_beta)}
    cards = {(c.vendor_id, c.orders, tuple(c.projects)) for c in vendor_scorecard(alpha_beta)}
    assert cards == exposure
