"""Ground explicit release-withholding language in contracts and contract letters."""

from __future__ import annotations

import re

from releasegate_core.evidence import Evidence
from releasegate_core.records import ExtractionIssue
from releasegate_docai.extract.prose import Prose, pdf_pages
from releasegate_docai.mail import parse_mail

# Match directives and current withholding. Standing requirements for drawing
# approval or restrictions on circulating drawings do not establish a release hold.
_WITHHOLDING = re.compile(
    r"\b(?:"
    r"(?:do not|not authori[sz]ed to)\s+release"
    r"(?:\s+(?:the|this)\s+(?:equipment|package|order))?"
    r"(?=\s*(?:[.!?;:]|$|(?:to manufacture|for fabrication|until|pending)\b))"
    r"|(?:owner(?:['\u2019]s)?\s+(?:consent|approval)|"
    r"(?:consent|approval|authori[sz]ation)\s+(?:to release|for (?:fabrication|manufacture)))"
    r"\s*(?::\s*|(?:is|was|has been|remains)\s+)?withheld\b"
    r"|pending\s+(?:the\s+)?owner(?:['\u2019]s)?\s+(?:written\s+)?(?:consent|approval)\b"
    r"|^(?:the\s+)?(?:release|fabrication|manufacture)\s+(?:is\s+|remains\s+)?on hold\b"
    r"|^(?:please\s+)?hold\s+(?:the\s+)?(?:release|fabrication|manufacture)\b"
    r")",
    re.IGNORECASE,
)


def read_release_withholding(
    data: bytes, *, doc_id: str, sha256: str, file_name: str
) -> list[ExtractionIssue]:
    """Read cited withholding statements without inferring the contract's terms."""
    if data.startswith(b"%PDF") or file_name.lower().endswith(".pdf"):
        pages = pdf_pages(data, doc_id=doc_id, file_name=file_name)
        if isinstance(pages, ExtractionIssue):
            return [pages]
        prose = Prose.from_pages(pages, doc_id=doc_id, sha256=sha256)
    else:
        prose = Prose.from_mail(parse_mail(data, file_name=file_name, doc_id=doc_id))

    evidence: list[Evidence] = []
    for sentence in prose.sentences():
        if _WITHHOLDING.search(sentence.text) is None:
            continue
        kept = prose.keep(
            sentence.text,
            sentence.text,
            sentence.passage,
            "contract.release",
            span=(sentence.start, sentence.end),
        )
        if kept is not None:
            evidence.append(kept.evidence)
    if evidence:
        prose.issues.append(
            ExtractionIssue(
                doc_id=doc_id,
                field="contract.release",
                reason="release_withheld",
                evidence=tuple(evidence),
            )
        )
    return prose.issues
