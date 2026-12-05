"""Delegation of authority: who hands which approval to whom, for which dates and packages.

Delegations arrive as signed letters (PDF) or as out-of-office emails::

    I, Carys Lindqvist, Engineer of Record, acting as engineer of record, delegate to
    Tamsin Deverell, Project Engineer, my authority to approve shop drawings and
    submittals for generator packages on Project Delta, up to a value of USD 1,444,000
    per order. This delegation is effective from June 3, 2026 through June 16, 2026.

    I'm out from August 6, 2026 to August 19, 2026. While I'm away Zara Whitlock has my
    sign-off to approve shop drawings and submittals for ats packages ...

Each value is read from the wording and cited where it is printed. The record's role is
the delegated role: the role the delegator acts in ("acting as engineer of record"), else
the delegator's own title in the statement or signature, never the delegate's title.

A delegation grants authority, so nothing is widened by a guess. A letter whose package
words cannot be mapped exactly, whose delegator is named two different ways, or whose
wording revokes rather than grants, gives no delegation and an issue.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from releasegate_core.enums import PackageType, Role
from releasegate_core.evidence import Evidence
from releasegate_core.records import Delegation, ExtractionIssue, Grounded
from releasegate_docai.dates import written_date
from releasegate_docai.extract.prose import Hit, Passage, Prose, pdf_pages
from releasegate_docai.extract.vocab import (
    ROLE_PATTERN,
    actions_in_text,
    parse_package_types,
    parse_role,
)
from releasegate_docai.grounding import GroundingReport
from releasegate_docai.mail import parse_mail

_NAME_WORD = r"[A-Z][a-z]+(?:[-'\u2019][A-Z]?[a-z]+)?"
NAME = rf"{_NAME_WORD}(?:\s+(?:[A-Z]\.|{_NAME_WORD})){{1,3}}"
"""A person's name as letters print it: two to four capitalised words."""

DATE = (
    r"(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.]\d{1,2}[/.]\d{4}"
    r"|\d{1,2}[ -][A-Za-z]{3,9}\.?[ ,-]*\d{4}|[A-Za-z]{3,9}\.? \d{1,2},? \d{4})"
)

_TO = (
    re.compile(rf"\bdelegates?\s+(?:to\s+)?(?P<to>{NAME})"),
    re.compile(rf"\b(?:is|are)\s+(?:hereby\s+)?delegated\s+to\s+(?P<to>{NAME})"),
    re.compile(
        rf"(?P<to>{NAME})\s+(?:has|have|will\s+have|holds?|will\s+hold)\s+my\s+"
        r"(?:sign-?off|signing\s+authority|approval\s+authority|delegated\s+authority|authority)"
    ),
)
_FROM = re.compile(rf"\bI,\s+(?P<from>{NAME}),(?:\s+(?P<title>[^,]+),)?")
_ACTING = re.compile(rf"\bacting\s+as\s+(?:the\s+)?(?P<role>{ROLE_PATTERN.pattern})", re.I)
_SCOPE = re.compile(
    r"\b(?:authority|sign-?off|signing\s+authority|approval\s+authority|power)\s+to\s+"
    r"(?P<scope>.+?)(?=\s+for\s+|\s+on\s+[Pp]roject\b|,|\.(?:\s|$)|$)"
)
_PACKAGES = re.compile(
    r"\bfor\s+(?:the\s+)?(?P<types>[A-Za-z][A-Za-z ,/&-]*?)\s+packages?\b", re.IGNORECASE
)
_LIMIT = re.compile(
    r"\b(?:up\s+to|not\s+(?:to\s+)?exceed(?:ing)?|limit(?:ed)?\s+(?:of|to))\s+"
    r"(?:a\s+(?:total\s+)?(?:value|maximum|limit|amount)\s+of\s+)?"
    r"(?P<printed>(?P<currency>USD|US\$|\$)\s?(?P<amount>\d[\d,]*(?:\.\d{1,2})?))",
    re.IGNORECASE,
)
_NO_LIMIT = re.compile(r"\b(?:without\s+(?:a\s+)?(?:value\s+)?limit|no\s+value\s+limit)\b", re.I)
_WINDOW = re.compile(
    rf"\b(?:from|between)\s+(?P<start>{DATE})\s*(?:through|thru|to|until|till|and|-|\u2013)\s*"
    rf"(?P<end>{DATE})"
)
_REFERENCE = re.compile(
    r"\bRef(?:erence)?\.?(?:\s+No\.?)?\s*[:#]?\s*(?P<ref>[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)\b"
)
_SUBJECT_REFERENCE = re.compile(r"\((?P<ref>[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)\)")
_REVOKES = re.compile(
    r"\b(?:hereby\s+)?(?:revoke|rescind|withdraw|cancel)s?\s+(?:my|the|this)\b"
    r"|\b(?:is|are|has\s+been|have\s+been)\s+(?:hereby\s+)?"
    r"(?:revoked|rescinded|withdrawn|cancell?ed)\b",
    re.IGNORECASE,
)
_SIGNATURE = re.compile(r"(?<!Acknowledged: )/s/\s*(?P<rest>.+)$")


@dataclass(frozen=True, slots=True)
class DelegationExtraction:
    """The delegations read from one letter or email and the issues met reading it."""

    delegations: list[Delegation] = field(default_factory=list[Delegation])
    issues: list[ExtractionIssue] = field(default_factory=list[ExtractionIssue])
    report: GroundingReport = field(default_factory=GroundingReport)


def _one(prose: Prose, patterns: tuple[re.Pattern[str], ...], group: str) -> list[Hit]:
    hits = [hit for pattern in patterns for hit in prose.find(pattern, prose.body)]
    return sorted(hits, key=lambda h: (prose.passages.index(h.passage), h.span(group)[0]))


def _signed_name(prose: Prose) -> tuple[str, str, Passage] | None:
    """The name and the rest of the first ``/s/`` signature line that is not an
    acknowledgement: ``("Carys Lindqvist", "Engineer of Record", passage)``."""
    for passage in prose.body:
        match = _SIGNATURE.search(passage.text)
        if match is None or passage.text.lstrip().startswith("Acknowledged"):
            continue
        words = match.group("rest").split()
        for n in range(2, min(len(words), 4) + 1):
            rest = " ".join(words[n:])
            if not rest or parse_role(rest) is not None:
                return " ".join(words[:n]), rest, passage
    return None


def _delegator(prose: Prose) -> tuple[Grounded[str] | None, str | None]:
    """The delegator, cited, and the title printed beside the name, if any."""
    stated = prose.find(_FROM, prose.body)
    signed = _signed_name(prose)
    sender = prose.message.sender if prose.message is not None else None
    if stated:
        hit = stated[0]
        name = hit.group("from")
        others: set[str] = {signed[0]} if signed else set()
        if sender is not None and sender.name:
            others.add(sender.name)
        if others - {name}:
            prose.issue(
                "from_person",
                "conflicting",
                f"the letter is written by {name} but signed or sent by "
                f"{', '.join(sorted(others - {name}))}",
            )
            return None, None
        title = hit.group("title") if hit.match.group("title") else None
        return prose.keep_hit(name, hit, "from_person", "from"), title
    if sender is not None and sender.name:
        return prose.header("from", sender.name, "from_person"), None
    if signed is not None:
        name, rest, passage = signed
        return prose.keep(name, name, passage, "from_person"), rest or None
    prose.issue("from_person", "missing", "no delegator is named")
    return None, None


def _role(prose: Prose, delegator: str, title: str | None) -> Grounded[Role] | None:
    """The delegated role: "acting as ...", else the delegator's title, else the role
    printed under the delegator's name in the signature."""
    for hit in prose.find(_ACTING, prose.body):
        role = parse_role(hit.group("role"))
        if role is not None:
            return prose.keep_hit(role, hit, "role", "role")
    candidates: list[tuple[str, Passage]] = []
    if title is not None:
        candidates += [(title, p) for p in prose.body if title in p.text]
    after_name = re.compile(rf"{re.escape(delegator)}\s*\n?\s*(?P<role>[^\n]+)")
    for passage in prose.body:
        for match in after_name.finditer(passage.text):
            line = match.group("role").strip()
            candidates.append((line, passage))
    for printed, passage in candidates:
        role = parse_role(printed)
        if role is None:
            continue
        head = printed.split(",")[0].strip()
        shown = printed if parse_role(head) is None else head
        return prose.keep(role, shown, passage, "role")
    prose.issue("role", "missing", "the delegated role is not stated")
    return None


def _date(prose: Prose, hit: Hit, group: str, name: str) -> Grounded[date] | None:
    value = written_date(hit.group(group))
    if isinstance(value, str):
        prose.issue(name, "unreadable", f"{hit.group(group)!r}: {value}")
        return None
    return prose.keep_hit(value, hit, name, group)


def _window(prose: Prose) -> tuple[Grounded[date] | None, Grounded[date] | None]:
    hits = prose.find(_WINDOW, prose.body)
    if not hits:
        prose.issue("start_date", "missing", "the letter does not state when it starts and ends")
        return None, None
    if len({(h.group("start"), h.group("end")) for h in hits}) > 1:
        printed = "; ".join(h.group(0) for h in hits)
        prose.issue("start_date", "conflicting", f"more than one period is stated: {printed}")
        return None, None
    start = _date(prose, hits[0], "start", "start_date")
    end = _date(prose, hits[0], "end", "end_date")
    if start is not None and end is not None and end.value < start.value:
        prose.issue("end_date", "before_start", f"{hits[0].group(0)!r} ends before it starts")
    return start, end


def _packages(prose: Prose) -> tuple[list[PackageType], Evidence | None] | None:
    """The package types named, ``([], evidence)`` for "all packages", ``([], None)`` when
    none are named, or ``None`` (with an issue) when a word cannot be mapped."""
    hits = prose.find(_PACKAGES, prose.body)
    if not hits:
        prose.issue("package_types", "not_stated", "the delegation names no package types")
        return [], None
    hit = hits[0]
    parsed = parse_package_types(hit.group("types"))
    if parsed is not None and (parsed[1] or not parsed[0]):
        prose.issue(
            "package_types",
            "unknown_package_type",
            f"{hit.group('types')!r} names {parsed[1]!r}; the delegation is not used",
        )
        return None
    kept = prose.keep_hit(hit.group("types"), hit, "package_types", "types")
    if kept is None:
        return None
    return (parsed[0] if parsed is not None else []), kept.evidence


def _limit(prose: Prose) -> Grounded[Decimal] | None:
    hits = prose.find(_LIMIT, prose.body)
    if not hits:
        if not prose.find(_NO_LIMIT, prose.body):
            prose.issue("value_limit", "not_stated", "the delegation states no value limit")
        return None
    hit = hits[0]
    try:
        amount = Decimal(hit.group("amount").replace(",", ""))
    except InvalidOperation:
        prose.issue("value_limit", "unreadable", hit.group("printed"))
        return None
    return prose.keep_hit(amount, hit, "value_limit", "printed", unit="USD")


def _reference(prose: Prose) -> Grounded[str] | None:
    for hit in prose.find(_REFERENCE):
        return prose.keep_hit(hit.group("ref"), hit, "reference", "ref")
    subject = [p for p in prose.passages if p.locator == "header:subject"]
    for hit in prose.find(_SUBJECT_REFERENCE, subject):
        return prose.keep_hit(hit.group("ref"), hit, "reference", "ref")
    return None


def extract_delegation(prose: Prose) -> DelegationExtraction:
    """Read one delegation from a letter's or an email's running text."""

    def done(delegations: list[Delegation]) -> DelegationExtraction:
        return DelegationExtraction(
            delegations=delegations, issues=prose.issues, report=prose.report
        )

    for passage in prose.body:
        if revokes := _REVOKES.search(passage.text):
            prose.issue(
                "delegation",
                "revocation",
                f"the text revokes rather than grants ({revokes.group(0)!r}); not read as a "
                "delegation",
            )
            return done([])
    delegates = _one(prose, _TO, "to")
    if not delegates:
        prose.issue("delegation", "not_a_delegation", "no one is named as the delegate")
        return done([])
    if len({h.group("to") for h in delegates}) > 1:
        names = sorted({h.group("to") for h in delegates})
        prose.issue("to_person", "conflicting", f"more than one delegate is named: {names}")
        return done([])
    to_person = prose.keep_hit(delegates[0].group("to"), delegates[0], "to_person", "to")
    from_person, title = _delegator(prose)
    if to_person is None or from_person is None:
        return done([])
    packages = _packages(prose)
    if packages is None:
        return done([])
    scope_hits = prose.find(_SCOPE, prose.body)
    scope = (
        prose.keep_hit(scope_hits[0].group("scope"), scope_hits[0], "scope", "scope")
        if scope_hits
        else None
    )
    if scope is None and not scope_hits:
        prose.issue("scope", "missing", "the delegated authority is not described")
    actions = actions_in_text(scope.value) if scope is not None else []
    start, end = _window(prose)
    delegation = Delegation(
        doc_id=prose.doc_id,
        from_person=from_person,
        to_person=to_person,
        role=_role(prose, from_person.value, title),
        start_date=start,
        end_date=end,
        package_types=packages[0],
        package_types_evidence=packages[1],
        actions=actions,
        actions_evidence=scope.evidence if scope is not None and actions else None,
        value_limit=_limit(prose),
        scope=scope,
        reference=_reference(prose),
    )
    return done([delegation])


_HEADER_LINE = re.compile(rb"^[!-9;-~]+:[ \t]")
OLE_MAGIC = bytes.fromhex("d0cf11e0a1b11ae1")


def _kind(data: bytes, file_name: str | None) -> str | None:
    """``"pdf"``, ``"mail"`` or ``None`` for a file that is neither."""
    suffix = (file_name or "").lower().rsplit(".", 1)[-1] if file_name and "." in file_name else ""
    if data.lstrip()[:5] == b"%PDF-" or suffix == "pdf":
        return "pdf"
    if suffix in {"eml", "msg"} or data.startswith(OLE_MAGIC) or _HEADER_LINE.match(data):
        return "mail"
    return None


def read_delegation(
    data: bytes, *, doc_id: str, sha256: str, file_name: str | None = None
) -> DelegationExtraction:
    """Read a delegation from a PDF letter with a text layer or an ``.eml``/``.msg`` email.

    Anything else, an unreadable file or a scan without a text layer, gives no delegation
    and an issue saying why.
    """
    kind = _kind(data, file_name)
    if kind is None:
        issue = ExtractionIssue(
            doc_id=doc_id,
            field="document",
            reason="unreadable",
            detail=f"{file_name or 'the file'} is neither a PDF nor an email",
        )
        return DelegationExtraction(issues=[issue])
    if kind == "pdf":
        pages = pdf_pages(data, doc_id=doc_id, file_name=file_name)
        if isinstance(pages, ExtractionIssue):
            return DelegationExtraction(issues=[pages])
        return extract_delegation(Prose.from_pages(pages, doc_id=doc_id, sha256=sha256))
    try:
        message = parse_mail(data, file_name=file_name, doc_id=doc_id)
    except ValueError as error:
        issue = ExtractionIssue(
            doc_id=doc_id, field="document", reason="unreadable", detail=str(error)
        )
        return DelegationExtraction(issues=[issue])
    if message.sha256 != sha256:
        issue = ExtractionIssue(
            doc_id=doc_id, field="document", reason="hash_mismatch", detail="sha256 differs"
        )
        return DelegationExtraction(issues=[issue])
    return extract_delegation(Prose.from_mail(message))


__all__ = ["DATE", "NAME", "DelegationExtraction", "extract_delegation", "read_delegation"]
