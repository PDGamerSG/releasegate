"""Early or partial release authorizations (SPEC §4.10), from emails and letters.

An authorization releases a stated scope of one package to manufacture for a stated
period, before every other rule passes::

    On behalf of the Owner, you are authorized to release sections 1-2 of SWGR-B to
    manufacture, effective December 1, 2026 through January 15, 2027.

    Please proceed with fabrication of power modules and battery cabinets only for
    UPS-B1. This authorization is valid from 2026-12-02 to 2027-01-29.

    The Owner authorizes early release of XFMR-E104, limited to core and coil assembly,
    for the period 2026-11-29 to 2027-01-12.

Only the new text of an email is read, so a quoted request is not an authorization, and
a sentence that asks ("Could the Owner release those two sections early?") is never one.
The signer is the email's sender, else the name under the sign-off; the signer's role is
the line printed under that name. Each value is cited where it is printed. Whether the
scope is exact, the signer authorized and the period in force is R9's to decide; the
reader only keeps what the text says.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from releasegate_core.enums import Role
from releasegate_core.records import ExtractionIssue, Grounded, ReleaseAuthorization
from releasegate_docai.dates import written_date
from releasegate_docai.extract.delegation import DATE
from releasegate_docai.extract.prose import Hit, Passage, Prose, pdf_pages
from releasegate_docai.extract.vocab import parse_role
from releasegate_docai.grounding import GroundingReport
from releasegate_docai.mail import parse_mail

_NAME_WORD = r"[A-Z][a-z]+(?:[-'\u2019][A-Z]?[a-z]+)?"
NAME_LINE = rf"{_NAME_WORD}(?:[ \t]+(?:[A-Z]\.|{_NAME_WORD})){{1,3}}"
"""A person's name on a line of its own: two to four capitalised words."""

TAG = r"(?P<tag>[A-Z]{2,6}-[A-Z0-9]{1,6}(?:-[A-Z0-9]{1,6})?)"
_SCOPE = r"(?P<scope>[^.?!;]+?)"

_GRANTS = (
    re.compile(
        rf"\bauthori[sz]ed\s+to\s+release\s+{_SCOPE}\s+of\s+{TAG}\s+to\s+"
        r"(?:manufacture|fabrication|production)",
        re.IGNORECASE,
    ),
    re.compile(
        rf"\bproceed\s+with\s+(?:the\s+)?(?:fabrication|manufacture|manufacturing|production)"
        rf"\s+of\s+{_SCOPE}\s+(?:only\s+)?for\s+{TAG}\b",
        re.IGNORECASE,
    ),
    re.compile(
        rf"\bauthori[sz]es?\s+(?:the\s+)?(?:an\s+)?(?:early|partial)\s+release\s+of\s+{TAG}"
        rf",?\s+limited\s+to\s+{_SCOPE}(?=,|\.|\s+for\s+the\s+period|$)",
        re.IGNORECASE,
    ),
    re.compile(
        rf"\b(?:hereby\s+)?releases?\s+{_SCOPE}\s+of\s+{TAG}\s+(?:early\s+)?(?:to|for)\s+"
        r"(?:manufacture|fabrication|production)",
        re.IGNORECASE,
    ),
)
"""Wordings that grant a release. The tag is upper-case in every one, so the case-blind
match still only takes a printed package tag."""

_WINDOW = re.compile(
    rf"\b(?:from|between|effective|period)\s+(?P<start>{DATE})\s*"
    rf"(?:through|thru|to|until|till|and|-|\u2013)\s*(?P<end>{DATE})"
)
_SECTIONS = re.compile(
    r"^sections?\s+(?:nos?\.?\s*)?(?P<first>\d{1,3})"
    r"(?:\s*(?P<joint>-|\u2013|to|through|and|,)\s*(?P<second>\d{1,3}))?$",
    re.IGNORECASE,
)
_SENTENCE_END = re.compile(r"[.?!](?:\s|$)")
_ONLY = re.compile(r"\s+only(?:\s+only)*$", re.IGNORECASE)
_SIGN_OFF = re.compile(
    rf"^(?i:regards|best\s+regards|kind\s+regards|sincerely|thanks|thank\s+you),?\s*\n+"
    rf"(?P<name>{NAME_LINE})[ \t]*(?:\n+(?P<title>[^\n]+))?",
    re.MULTILINE,
)


@dataclass(slots=True)
class EarlyReleaseExtraction:
    """The authorizations read from one email or letter and the issues met reading it."""

    authorizations: list[ReleaseAuthorization] = field(default_factory=list[ReleaseAuthorization])
    issues: list[ExtractionIssue] = field(default_factory=list[ExtractionIssue])
    report: GroundingReport = field(default_factory=GroundingReport)


def sections_in(scope: str) -> list[int] | None:
    """Section numbers a scope names exactly (``sections 1-2``, ``sections 1 and 2``)."""
    match = _SECTIONS.match(scope.strip())
    if match is None:
        return None
    first = int(match["first"])
    if match["second"] is None:
        return [first]
    second = int(match["second"])
    if match["joint"] in {"-", "\u2013", "to", "through"}:
        return list(range(first, second + 1)) if second >= first else None
    return sorted({first, second})


def _grant(prose: Prose) -> Hit | None:
    """The first grant whose sentence does not end in a question mark."""
    for pattern in _GRANTS:
        for hit in prose.find(pattern, prose.body):
            tail = _SENTENCE_END.search(hit.passage.text, hit.span(0)[1])
            if tail is not None and tail.group(0).startswith("?"):
                continue  # the sentence asks for a release
            return hit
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
        return None, None
    if len({(h.group("start"), h.group("end")) for h in hits}) > 1:
        printed = "; ".join(h.group(0) for h in hits)
        prose.issue("valid_from", "conflicting", f"more than one period is stated: {printed}")
        return None, None
    return _date(prose, hits[0], "start", "valid_from"), _date(prose, hits[0], "end", "valid_until")


def signed_by(prose: Prose) -> tuple[Grounded[str] | None, Grounded[Role] | None]:
    """The signer, cited, and the role printed under the signer's name."""
    sign_off: tuple[re.Match[str], Passage] | None = None
    for passage in prose.body:
        if match := _SIGN_OFF.search(passage.text):
            sign_off = (match, passage)
            break
    sender = prose.message.sender if prose.message is not None else None
    name: Grounded[str] | None = None
    if sender is not None and sender.name:
        name = prose.header("from", sender.name, "signer_name")
    elif sign_off is not None:
        match, passage = sign_off
        name = prose.keep(match["name"], match["name"], passage, "signer_name")
    else:
        prose.issue("signer_name", "missing", "no sender or signature names the signer")
    role: Grounded[Role] | None = None
    if sign_off is not None and name is not None and sign_off[0]["name"] == name.value:
        match, passage = sign_off
        title = (match["title"] or "").strip()
        parsed = parse_role(title) if title else None
        if parsed is not None:
            role = prose.keep(parsed, title, passage, "signer_role")
    return name, role


def extract_early_release(prose: Prose) -> EarlyReleaseExtraction:
    """Read one authorization from a letter's or an email's running text."""

    def done(found: list[ReleaseAuthorization]) -> EarlyReleaseExtraction:
        return EarlyReleaseExtraction(
            authorizations=found, issues=prose.issues, report=prose.report
        )

    hit = _grant(prose)
    if hit is None:
        prose.issue("document", "not_an_authorization", "no wording grants a release")
        return done([])
    printed = _ONLY.sub("", hit.group("scope").strip())
    scope = prose.keep(printed, printed, hit.passage, "scope_text", span=hit.span("scope"))
    if scope is None:
        return done([])
    tag = prose.keep_hit(hit.group("tag"), hit, "package_tag", "tag")
    signer, role = signed_by(prose)
    valid_from, valid_until = _window(prose)
    sent = prose.sent("signed_at") if prose.message is not None else None
    signed_date = (
        Grounded[date](value=sent.value.date(), evidence=sent.evidence)
        if sent is not None
        else None
    )
    return done(
        [
            ReleaseAuthorization(
                doc_id=prose.doc_id,
                package_tag=tag,
                signer_name=signer,
                signer_role=role,
                signed_date=signed_date,
                signed_at=sent,
                scope_text=scope,
                sections=sections_in(printed),
                valid_from=valid_from,
                valid_until=valid_until,
            )
        ]
    )


def read_early_release(
    data: bytes, *, doc_id: str, sha256: str, file_name: str | None = None
) -> EarlyReleaseExtraction:
    """Read an authorization from an ``.eml``/``.msg`` email or a PDF letter."""
    name = (file_name or "").lower()
    if data.startswith(b"%PDF") or name.endswith(".pdf"):
        pages = pdf_pages(data, doc_id=doc_id, file_name=file_name)
        if isinstance(pages, ExtractionIssue):
            return EarlyReleaseExtraction(issues=[pages])
        return extract_early_release(Prose.from_pages(pages, doc_id=doc_id, sha256=sha256))
    try:
        message = parse_mail(data, file_name=file_name, doc_id=doc_id)
    except ValueError as error:
        issue = ExtractionIssue(
            doc_id=doc_id, field="document", reason="unreadable", detail=str(error)
        )
        return EarlyReleaseExtraction(issues=[issue])
    if message.sha256 != sha256:
        issue = ExtractionIssue(
            doc_id=doc_id, field="document", reason="hash_mismatch", detail="sha256 differs"
        )
        return EarlyReleaseExtraction(issues=[issue])
    return extract_early_release(Prose.from_mail(message))


__all__ = [
    "EarlyReleaseExtraction",
    "extract_early_release",
    "read_early_release",
    "sections_in",
    "signed_by",
]
