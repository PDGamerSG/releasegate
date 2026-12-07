"""Ground explicit release-withholding language in contracts and email notices."""

from __future__ import annotations

import re
from collections.abc import Sequence

from releasegate_core.enums import ExtractionMethod
from releasegate_core.evidence import Evidence
from releasegate_core.records import ExtractionIssue
from releasegate_docai.extract.prose import Prose, pdf_pages
from releasegate_docai.mail import MailMessage, build_threads, parse_mail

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


EMAIL_RELEASE = "email.release"


def _notice_pattern(identifier: str) -> re.Pattern[str]:
    order = (
        rf"(?:purchase\s+order|po|order|package|equipment)"
        rf"(?:\s+(?:(?:no\.?|number|\#)\s*)?{identifier})?"
    )
    work = r"release|fabrication|manufacture|manufacturing|production|work"
    target = rf"(?:{order}|{identifier}|{work})"
    subject = rf"(?:(?:the|this)\s+)?{target}(?:\s+for\s+{identifier})?"
    status = r"(?:cancelled|canceled|on\s+hold|withheld|prohibited)"
    # Require a directive about production itself or a named order.
    stop_end = (
        rf"(?=\s*(?:[.!?;:]|\Z|(?:until|pending|effective|immediately|now|due)\b"
        rf"|(?:on|for|of)\s+{identifier}))"
    )
    return re.compile(
        rf"^[ \t]*(?:(?:for\s+{identifier}|effective\s+immediately),\s*)?(?:please\s+)?(?:"
        rf"(?:do\s+not|must\s+not)\s+(?:(?:manufacture|fabricate)(?:\s+{subject})?|"
        rf"(?:start|begin|continue|proceed\s+with)\s+(?:{work})|"
        rf"release(?:\s+{subject})?(?:\s+(?:to\s+manufacture|for\s+(?:fabrication|manufacture)))?)"
        rf"{stop_end}"
        rf"|(?:stop|hold)\s+(?:(?:all|the)\s+)?(?:{work}){stop_end}"
        rf"|stop[- ]work\s+(?:order|notice){stop_end}"
        rf"|(?:put|place|keep)\s+{subject}\s+on\s+hold"
        rf"|(?:we\s+(?:hereby\s+)?)?cancel\s+(?:(?:the|this)\s+)?(?:{order}|{identifier}){stop_end}"
        rf"|{subject}\s*(?::\s*|\s+(?:is|has\s+been|remains|stays)\s+)"
        rf"(?:hereby\s+)?{status}"
        rf"|(?:status:\s*)?{status}{stop_end}"
        rf")\b",
        re.IGNORECASE | re.MULTILINE,
    )


def _email_evidence(prose: Prose, locator: str, quote: str) -> Evidence:
    return Evidence(
        doc_id=prose.doc_id,
        sha256=prose.sha256,
        locator=locator,
        quote=quote,
        method=ExtractionMethod.EMAIL,
    )


def read_email_release_notices(
    messages: Sequence[MailMessage], *, identifiers: Sequence[str]
) -> list[ExtractionIssue]:
    """Cite each notice followed by its scope citations from the message or thread.

    Ingestion supplies the package tag and the PO numbers it read. R10 checks the
    cited identifier against the actual controlling PO once it has been resolved.
    """
    if not messages:
        return []
    alternatives = "|".join(
        re.escape(value)
        for value in sorted(set(identifiers), key=lambda ident: (-len(ident), ident))
    )
    identifier = rf"(?<![\w-])(?:{alternatives})(?![\w-]|\.\w)"
    scope_pattern = re.compile(identifier, re.IGNORECASE)
    notice_pattern = _notice_pattern(identifier)
    issues: list[ExtractionIssue] = []
    for thread in build_threads(messages):
        sources = [Prose.from_mail(message) for message in thread.messages]
        scope: dict[str, Evidence] = {}
        for prose in sources:
            for hit in prose.find(scope_pattern):
                quote = hit.group()
                scope.setdefault(
                    quote.casefold(),
                    _email_evidence(prose, hit.passage.locator or "body", quote),
                )
        if not scope:
            continue
        for prose in sources:
            for sentence in prose.sentences(prose.body):
                for text in re.findall(r"[^!?]+[!?]*", sentence.text):
                    match = notice_pattern.search(text)
                    if match is None or text.rstrip().endswith("?"):
                        continue
                    quote = text[match.start() :].strip()
                    issues.append(
                        ExtractionIssue(
                            doc_id=prose.doc_id,
                            field=EMAIL_RELEASE,
                            reason="release_withheld",
                            evidence=(_email_evidence(prose, "body", quote), *scope.values()),
                        )
                    )
    return issues
