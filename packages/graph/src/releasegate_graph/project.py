"""Project a document folder into the evidence graph.

The input is a project folder with a ``releasegate-manifest/1`` manifest, the way the
synthetic projects are stored and the way an upload is filed: one folder per equipment
package and a ``project`` folder for project-wide documents. Labels and answer keys sit
in other folders and are never read.

Everything on the graph is read by product code that already exists:

* the deterministic classifier gives each document its type (no model is called);
* the purchase order extractor gives PO numbers, revisions, status, execution and the
  supplier, each value grounded in the document;
* the email reader gives senders, recipients, reply links and attachments.

A value the readers could not ground is left off the graph rather than guessed.
"""

from __future__ import annotations

import json
import logging
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from releasegate_core.records import PoRevision
from releasegate_docai.classify import Classification, Classifier
from releasegate_docai.extract.po import normalize_revision, read_purchase_order
from releasegate_docai.mail import MailMessage, build_threads, parse_mail
from releasegate_graph.model import EdgeType, Graph, GraphBuilder, NodeLabel, merge

log = logging.getLogger(__name__)

MANIFEST = "manifest.json"
PROJECT_FOLDER = "project"
EMAIL_SUFFIXES = {".eml", ".msg"}


def project_id(project: str) -> str:
    return f"project:{project}"


def package_id(project: str, tag: str) -> str:
    return f"package:{project}/{tag}"


def document_id(sha256: str) -> str:
    return f"doc:{sha256}"


def po_id(project: str, number: str) -> str:
    return f"po:{project}/{number}"


def vendor_id(name: str) -> str:
    return "vendor:" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def person_id(address: str) -> str:
    return f"person:{address.strip().lower()}"


@dataclass(frozen=True, slots=True)
class ManifestFile:
    path: str
    sha256: str
    bytes: int

    @property
    def folder(self) -> str:
        return self.path.split("/", 1)[0] if "/" in self.path else PROJECT_FOLDER

    @property
    def package(self) -> str | None:
        return None if self.folder == PROJECT_FOLDER else self.folder

    @property
    def name(self) -> str:
        return self.path.rsplit("/", 1)[-1]

    @property
    def suffix(self) -> str:
        return Path(self.name).suffix.lower()


@dataclass(frozen=True, slots=True)
class Manifest:
    project: str
    as_of: str | None
    synthetic: bool
    files: tuple[ManifestFile, ...]


def read_manifest(folder: Path) -> Manifest:
    raw: dict[str, Any] = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    files: list[dict[str, Any]] = raw["files"]
    return Manifest(
        project=str(raw["project"]),
        as_of=str(raw["as_of"]) if raw.get("as_of") else None,
        synthetic=bool(raw.get("synthetic", False)),
        files=tuple(
            ManifestFile(path=str(f["path"]), sha256=str(f["sha256"]), bytes=int(f["bytes"]))
            for f in files
        ),
    )


@dataclass(slots=True)
class _PoDoc:
    node: str
    record: PoRevision


@dataclass(slots=True)
class _Projection:
    builder: GraphBuilder
    project: str
    pos: dict[str, list[_PoDoc]] = field(default_factory=lambda: defaultdict(list[_PoDoc]))
    messages: list[MailMessage] = field(default_factory=list[MailMessage])


def _classify(classifier: Classifier, file: ManifestFile, data: bytes) -> Classification | None:
    try:
        return classifier.classify(file.name, data)
    except Exception as error:  # a document the classifier cannot open stays unclassified
        log.warning("classify failed", extra={"sha256": file.sha256, "error": type(error).__name__})
        return None


def _revision_key(revision: str) -> tuple[int, int, str]:
    """Numbers before letters, each in natural order: 0, 1, 2, then A, B."""
    return (0, int(revision), "") if revision.isdigit() else (1, 0, revision)


def _add_po(p: _Projection, file: ManifestFile, node: str, data: bytes) -> dict[str, Any]:
    try:
        extraction = read_purchase_order(data, doc_id=node, sha256=file.sha256)
    except Exception as error:
        log.warning("PO read failed", extra={"sha256": file.sha256, "error": type(error).__name__})
        return {}
    record = extraction.record
    if record is None:
        return {"po_unread": True}
    number = record.po_number.value
    revision = normalize_revision(record.revision.value)
    order = p.builder.node(
        po_id(p.project, number),
        NodeLabel.PURCHASE_ORDER,
        number,
        project=p.project,
        package=file.package,
        synthetic=True,
    )
    p.builder.edge(node, EdgeType.REVISION_OF, order, revision=revision)
    if file.package:
        p.builder.edge(order, EdgeType.ORDERED_FOR, package_id(p.project, file.package))
    if record.supplier_name is not None:
        vendor = record.supplier_name.value.strip()
        vid = p.builder.node(vendor_id(vendor), NodeLabel.VENDOR, vendor, synthetic=True)
        p.builder.edge(order, EdgeType.SUPPLIED_BY, vid, quote=record.supplier_name.evidence.quote)
    p.pos[number].append(_PoDoc(node=node, record=record))
    props: dict[str, Any] = {
        "po_number": number,
        "revision": revision,
        "revision_quote": record.revision.evidence.quote,
    }
    if record.revision_date is not None:
        props["revision_date"] = record.revision_date.value.isoformat()
    if record.status is not None:
        props["po_status"] = record.status.value.value
    if record.executed is not None:
        props["executed"] = record.executed.value
    if record.total_value is not None:
        props["total_value"] = str(record.total_value.value)
    if record.package_tag is not None:
        props["printed_tag"] = record.package_tag.value
    return props


def _link_revisions(p: _Projection) -> None:
    """Supersession between PO revision documents.

    A revision that names the one it supersedes is linked as ``stated``. The others are
    linked to the previous revision number as ``revision_order``. Copies of the same
    revision are never linked to each other.
    """
    for docs in p.pos.values():
        by_revision: dict[str, list[_PoDoc]] = defaultdict(list[_PoDoc])
        for doc in docs:
            by_revision[normalize_revision(doc.record.revision.value)].append(doc)
        ordered = sorted(by_revision, key=_revision_key)
        for i, revision in enumerate(ordered):
            for doc in by_revision[revision]:
                stated = doc.record.supersedes
                if stated is not None:
                    target = normalize_revision(stated.value)
                    for old in by_revision.get(target, []):
                        p.builder.edge(
                            doc.node,
                            EdgeType.SUPERSEDES,
                            old.node,
                            basis="stated",
                            quote=stated.evidence.quote,
                        )
                    if target in by_revision:
                        continue
                if i > 0:
                    for old in by_revision[ordered[i - 1]]:
                        p.builder.edge(
                            doc.node, EdgeType.SUPERSEDES, old.node, basis="revision_order"
                        )


def _person(p: _Projection, address: str, name: str | None) -> str:
    domain = address.rsplit("@", 1)[-1].lower() if "@" in address else None
    return p.builder.node(
        person_id(address),
        NodeLabel.PERSON,
        name or address,
        address=address.lower(),
        domain=domain,
        synthetic=True,
    )


def _add_email(p: _Projection, file: ManifestFile, node: str, data: bytes) -> dict[str, Any]:
    try:
        message = parse_mail(data, file_name=file.name, doc_id=node)
    except Exception as error:
        log.warning(
            "email read failed", extra={"sha256": file.sha256, "error": type(error).__name__}
        )
        return {"email_unread": True}
    p.messages.append(message)
    if message.sender is not None:
        p.builder.edge(_person(p, message.sender.address, message.sender.name), EdgeType.SENT, node)
    for to in message.to:
        p.builder.edge(node, EdgeType.SENT_TO, _person(p, to.address, to.name), cc=False)
    for cc in message.cc:
        p.builder.edge(node, EdgeType.SENT_TO, _person(p, cc.address, cc.name), cc=True)
    props: dict[str, Any] = {"attachments": len(message.attachments)}
    if message.subject:
        props["subject"] = message.subject
    if message.sent is not None:
        props["sent"] = message.sent.isoformat()
    return props


def _link_mail(p: _Projection, corpus: set[str]) -> None:
    for thread in build_threads(p.messages):
        for child, parent in thread.parents.items():
            p.builder.edge(child, EdgeType.REPLIES_TO, parent)
    for message in p.messages:
        for attachment in message.attachments:
            target = document_id(attachment.sha256)
            if target in corpus and target != message.doc_id:
                p.builder.edge(message.doc_id, EdgeType.ATTACHES, target, file=attachment.file_name)


def project_folder(folder: Path, classifier: Classifier | None = None) -> Graph:
    """The graph of one project folder."""
    manifest = read_manifest(folder)
    classifier = classifier or Classifier()
    p = _Projection(builder=GraphBuilder(), project=manifest.project)
    root = p.builder.node(
        project_id(manifest.project),
        NodeLabel.PROJECT,
        manifest.project.title(),
        project=manifest.project,
        as_of=manifest.as_of,
        synthetic=manifest.synthetic,
        files=len(manifest.files),
    )

    names: dict[str, list[str]] = defaultdict(list[str])
    for file in manifest.files:
        names[file.sha256].append(file.path)

    seen: set[str] = set()
    for file in manifest.files:
        if file.package:
            pkg = p.builder.node(
                package_id(manifest.project, file.package),
                NodeLabel.PACKAGE,
                file.package,
                project=manifest.project,
                package=file.package,
                synthetic=manifest.synthetic,
            )
            p.builder.edge(root, EdgeType.HAS_PACKAGE, pkg)
        node = document_id(file.sha256)
        folder_node = package_id(manifest.project, file.package) if file.package else root
        p.builder.edge(node, EdgeType.FILED_UNDER, folder_node, file=file.name)
        if file.sha256 in seen:
            continue
        seen.add(file.sha256)

        data = (folder / file.path).read_bytes()
        props: dict[str, Any] = {
            "project": manifest.project,
            "package": file.package,
            "file": file.name,
            "paths": names[file.sha256],
            "copies": len(names[file.sha256]),
            "format": file.suffix.lstrip("."),
            "bytes": file.bytes,
            "sha256": file.sha256,
            "synthetic": manifest.synthetic,
        }
        found = _classify(classifier, file, data)
        props["doc_type"] = found.doc_type.value if found else "unknown"
        if found is not None:
            props["type_confidence"] = round(found.confidence, 3)
            props["type_method"] = found.method
            if found.evidence:
                props["type_evidence"] = found.evidence[:200]
        if props["doc_type"] == "purchase_order" and file.suffix == ".pdf":
            props |= _add_po(p, file, node, data)
        if file.suffix in EMAIL_SUFFIXES:
            props |= _add_email(p, file, node, data)
        p.builder.node(node, NodeLabel.DOCUMENT, file.name, **props)

    _link_revisions(p)
    _link_mail(p, {document_id(sha) for sha in seen})
    return p.builder.build()


def project_folders(root: Path, projects: list[str] | None = None) -> list[Path]:
    """Project folders under ``root`` that carry a manifest, optionally only some."""
    wanted = {name.upper() for name in projects} if projects else None
    return sorted(
        child
        for child in root.iterdir()
        if child.is_dir()
        and (child / MANIFEST).exists()
        and (wanted is None or child.name.upper() in wanted)
    )


def project_corpus(root: Path, projects: list[str] | None = None) -> Graph:
    """One graph for every project folder under ``root``; vendors and people are shared."""
    classifier = Classifier()
    return merge(
        *(project_folder(folder, classifier) for folder in project_folders(root, projects))
    )


__all__ = [
    "Manifest",
    "ManifestFile",
    "document_id",
    "package_id",
    "person_id",
    "po_id",
    "project_corpus",
    "project_folder",
    "project_folders",
    "project_id",
    "read_manifest",
    "vendor_id",
]
