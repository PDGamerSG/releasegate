"""Supplier quote extraction: lead-time range and basis, validity, transit and Incoterms.

A quote states its lead time in a table row (``Lead time | 38-44 calendar weeks after
release to manufacture``) or in a letter (``Delivery: 22-26 weeks (calendar) after
receipt of release to manufacture.``). Both are read the same way, from the sentence that
prints a number of weeks:

* the range (``38-44``, ``24 to 28``, or one number) gives the minimum and maximum weeks;
* ``calendar`` or ``working`` (``business``) weeks give the week type;
* the words naming what starts the clock give the basis: receipt of order (``ARO``),
  approval or return of the drawings, or release to manufacture.

The basis is assigned only when the quote names exactly one start event, in words that
mean only that event. When it names none (``30-38 calendar weeks``), a vague one (``after
approval``) or two, the basis stays empty, the wording goes into ``ambiguities`` and
``supplier_question`` says exactly what to ask (SPEC §7.1: a missing basis gives
``needs_human``). Weeks not called calendar or working weeks leave the week type empty in
the same way. Nothing is ever given a default.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from releasegate_core.enums import ClockBasis, WeekType
from releasegate_core.records import ExtractionIssue, Grounded, Quote
from releasegate_docai.dates import find_dates
from releasegate_docai.extract.fallback import (
    ExtractionFallback,
    label_of,
    labelled_value,
    missing_fields,
)
from releasegate_docai.extract.labels import Located, normalize_label
from releasegate_docai.extract.prose import Passage, Prose, pdf_pages
from releasegate_docai.extract.reader import FieldReader
from releasegate_docai.grounding import GroundingReport
from releasegate_docai.pages import Page
from releasegate_docai.tables import Table, extract_tables

NUMBER_LABELS = (
    "Quote No",
    "Quote number",
    "Quotation No",
    "Quotation number",
    "Quote ref",
    "Our reference",
    "Our ref",
    "Reference",
    "Ref",
    "Offer No",
    "Proposal No",
)
DATE_LABELS = ("Date", "Quote date", "Quotation date", "Date issued", "Issued", "Issue date")
VALIDITY_LABELS = ("Valid until", "Validity", "Valid through", "Offer valid until", "Expires")
PACKAGE_LABELS = ("Equipment", "Package", "Equipment tag", "Package tag", "Tag", "Item tag")
SUPPLIER_LABELS = ("Supplier", "Vendor", "Seller", "Manufacturer", "Quoted by")
TRANSIT_LABELS = ("Transit time", "Transit")
OTHER_LABELS = (
    "Customer",
    "Attention",
    "Project",
    "Prepared by",
    "Lead time",
    "Delivery terms",
    "Factory calendar",
    "Commercial terms",
)
KNOWN_LABELS = (
    *NUMBER_LABELS,
    *DATE_LABELS,
    *VALIDITY_LABELS,
    *PACKAGE_LABELS,
    *SUPPLIER_LABELS,
    *TRANSIT_LABELS,
    *OTHER_LABELS,
)

_TOKEN = r"[A-Z0-9][A-Za-z0-9/-]*\d[A-Za-z0-9/-]*"
_DATE_START = r"(?:\d|[A-Za-z]{3,9}\.?\s+\d)"
_INLINE_NUMBER = re.compile(
    r"(?i:\b(?:quote|quotation|offer|proposal)\s*(?:no\.?|number|#|ref(?:erence)?)\s*:?"
    r"|\bour\s+ref(?:erence)?\s*:?|\breference\s*:)"
    rf"\s*(?P<value>{_TOKEN})"
)
_INLINE_DATE = re.compile(rf"(?i:\bdate[d]?\s*:?\s*)(?P<value>{_DATE_START}.*)")
_INLINE_VALIDITY = re.compile(
    rf"(?i:\bvalid(?:ity)?(?:\s+(?:until|through|till|to|by))?\s*:?\s*)(?P<value>{_DATE_START}.*)"
)
_RELATIVE_VALIDITY = re.compile(
    r"(?i)\bvalid(?:ity)?\b[^.]*?\b\d+\s+(?:calendar\s+)?(?:days|weeks|months)\b"
)
_TAG = re.compile(r"(?<![\w-])(?P<value>[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)(?![\w-])")
_SUBJECT = re.compile(r"(?i:\b(?:subject|re)\s*:)\s*(?P<value>.+)$")

_WEEKS = re.compile(
    r"(?P<range>(?<![\w.])(?P<min>\d+(?:\.\d+)?)(?:\s*(?:-|\u2013|\u2014|to)\s*(?P<max>\d+(?:\.\d+)?))?"
    r"\s*(?:(?P<kind>[A-Za-z]+)\s+)?(?P<unit>weeks?|wks?)\b\.?"
    r"(?:\s*\(\s*(?P<post>[A-Za-z]+)\s*\))?)",
    re.IGNORECASE,
)
_WEEK_WORDS = {
    "calendar": WeekType.CALENDAR,
    "working": WeekType.WORKING,
    "work": WeekType.WORKING,
    "business": WeekType.WORKING,
}

_BASES: tuple[tuple[ClockBasis, re.Pattern[str]], ...] = (
    (
        ClockBasis.ARO,
        re.compile(
            r"\bA\.?R\.?O\b\.?"
            r"|\b(?:after|from|upon|following)\s+(?:the\s+)?(?:receipt|placement|date)\s+of\s+"
            r"(?:the\s+|your\s+|a\s+)?(?:purchase\s+order\b|P\.?O\.?(?!\w)|order\b)"
            r"|\b(?:after|from|upon|following)\s+(?:the\s+|your\s+)?(?:purchase\s+order|PO)\b",
            re.IGNORECASE,
        ),
    ),
    (
        ClockBasis.FROM_DRAWING_APPROVAL,
        re.compile(
            r"\b(?:after|from|upon|following)\s+(?:the\s+)?(?:receipt|return)\s+of\s+(?:the\s+)?"
            r"approved\s+(?:shop\s+)?(?:drawings?|submittals?)"
            r"|\b(?:after|from|upon|following)\s+(?:the\s+)?(?:final\s+)?approv(?:al|ed)\s+"
            r"(?:of\s+)?(?:the\s+)?(?:shop\s+)?(?:drawings?|submittals?)"
            r"|\b(?:after|from|upon|following)\s+(?:the\s+)?(?:shop\s+)?(?:drawing|submittal)\s+"
            r"approval",
            re.IGNORECASE,
        ),
    ),
    (
        ClockBasis.FROM_RELEASE,
        re.compile(
            r"\b(?:after|from|upon|following)\s+(?:the\s+)?(?:receipt\s+of\s+)?(?:the\s+)?"
            r"(?:(?:written|formal|final|full)\s+)?release\s+(?:to|for)\s+"
            r"(?:manufactur\w*|fabricat\w*|production)",
            re.IGNORECASE,
        ),
    ),
)
_VAGUE_START = re.compile(
    r"\b(?:after|from|upon|following)\s+(?:the\s+)?(?:receipt|approval|acceptance|award|"
    r"confirmation|release|notice\s+to\s+proceed|NTP|signing|signature)\b"
    r"(?:\s+of\s+(?:the\s+)?[\w-]+)?",
    re.IGNORECASE,
)
_VALIDITY_BEFORE = re.compile(r"(?i)\bvalid\w*\s+(?:for\s+)?(?:a\s+period\s+of\s+)?$")
_HEDGE = re.compile(
    r"\b(?:approximately|approx|estimated|subject\s+to\s+\w+(?:\s+\w+)?|to\s+be\s+confirmed|TBC)\b",
    re.IGNORECASE,
)
_BASIS_TEXT = {
    ClockBasis.ARO: "receipt of the purchase order (ARO)",
    ClockBasis.FROM_DRAWING_APPROVAL: "approval of the shop drawings",
    ClockBasis.FROM_RELEASE: "release to manufacture",
}
_START_EVENTS = (
    "receipt of the purchase order (ARO), approval of the shop drawings, or release to manufacture"
)

_DAYS = re.compile(
    r"(?i)(?P<printed>(?P<days>\d+)\s*(?P<kind>calendar\s+|working\s+|business\s+)?days?)\b"
)
_TRANSIT = re.compile(
    r"(?i)\btransit\b[^.;\d]*?(?P<printed>(?P<days>\d+)\s*"
    r"(?P<kind>calendar\s+|working\s+|business\s+)?days?)\b"
)
_TRANSIT_UNSTATED = re.compile(
    r"(?i)\btransit\b[^.;]*?\b(?:not\s+included|to\s+be\s+confirmed|TBC|excluded)\b"
)
_INCOTERM = re.compile(
    r"(?<![\w-])(?P<value>(?:EXW|FCA|FAS|FOB|CFR|CIF|CPT|CIP|DAP|DPU|DDP)"
    r"(?:\s+(?!Transit\b|Lead\b|Validity\b|Factory\b|Item\b)[A-Za-z][a-z]+){0,2})"
    r"(?![\w-])"
)
_HEADINGS = frozenset(
    {"quotation", "quote", "proposal", "offer", "price quotation", "commercial proposal"}
)


@dataclass(frozen=True, slots=True)
class QuoteExtraction:
    """The quote read from one document (``None`` when nothing quote-like was found),
    the issues met reading it and the grounding counts."""

    quote: Quote | None
    issues: list[ExtractionIssue] = field(default_factory=list[ExtractionIssue])
    report: GroundingReport = field(default_factory=GroundingReport)


@dataclass(frozen=True, slots=True)
class _Candidate[T]:
    value: T
    printed: str
    keep: Callable[[], Grounded[T] | None]


class _Reading:
    """The cell reader and the prose reader of one quote."""

    def __init__(
        self, pages: Sequence[Page], tables: Sequence[Table], doc_id: str, sha256: str
    ) -> None:
        self.cells = FieldReader(pages, tables, doc_id, sha256, KNOWN_LABELS)
        self.prose = Prose.from_pages(pages, doc_id=doc_id, sha256=sha256)

    def issue(self, name: str, reason: str, detail: str | None = None) -> None:
        self.prose.issue(name, reason, detail)

    def at_cell[T](self, value: T, printed: str, where: Located, name: str) -> _Candidate[T]:
        return _Candidate(value, printed, lambda: self.cells.keep(value, printed, where, name))

    def in_text[T](
        self, value: T, printed: str, passage: Passage, start: int, name: str
    ) -> _Candidate[T]:
        span = (start, start + len(printed))
        return _Candidate(
            value, printed, lambda: self.prose.keep(value, printed, passage, name, span=span)
        )

    def settle[T](self, name: str, candidates: list[_Candidate[T]]) -> Grounded[T] | None:
        """The value every candidate prints, grounded at the first; an issue otherwise."""
        if not candidates:
            self.issue(name, "missing")
            return None
        if len({c.value for c in candidates}) > 1:
            printed = ", ".join(sorted({c.printed for c in candidates}))
            self.issue(name, "conflicting", f"printed as {printed}")
            return None
        return candidates[0].keep()

    @property
    def issues(self) -> list[ExtractionIssue]:
        return [*self.cells.issues, *self.prose.issues]

    @property
    def report(self) -> GroundingReport:
        report = GroundingReport()
        report.merge(self.cells.report)
        report.merge(self.prose.report)
        return report


def _strip_revision(token: str) -> str:
    """``GS-77120/0`` is quote ``GS-77120``, revision 0."""
    return re.sub(r"/\d{1,2}$", "", token)


def _quote_number(r: _Reading) -> Grounded[str] | None:
    found: list[_Candidate[str]] = []
    for value in r.cells.text.cell_values(NUMBER_LABELS):
        token = value.text.split()[0] if value.text.split() else ""
        if re.fullmatch(_TOKEN, token):
            found.append(r.at_cell(_strip_revision(token), token, value, "quote_number"))
    for hit in r.prose.find(_INLINE_NUMBER):
        token = hit.group("value")
        found.append(
            r.in_text(
                _strip_revision(token), token, hit.passage, hit.span("value")[0], "quote_number"
            )
        )
    return r.settle("quote_number", found)


def _cell_dates(r: _Reading, values: list[Located], name: str) -> list[_Candidate[date]]:
    found: list[_Candidate[date]] = []
    for where in values:
        dates = find_dates(where.text)
        if dates and isinstance(dates[0][1], date):
            found.append(r.at_cell(dates[0][1], dates[0][0], where, name))
    return found


def _text_dates(r: _Reading, pattern: re.Pattern[str], name: str) -> list[_Candidate[date]]:
    found: list[_Candidate[date]] = []
    for hit in r.prose.find(pattern):
        text = hit.group("value")
        dates = find_dates(text)
        if dates and text.startswith(dates[0][0]) and isinstance(dates[0][1], date):
            found.append(
                r.in_text(dates[0][1], dates[0][0], hit.passage, hit.span("value")[0], name)
            )
    return found


def _quote_date(r: _Reading) -> Grounded[date] | None:
    found = _cell_dates(r, r.cells.text.cell_values(DATE_LABELS), "quote_date")
    found += _text_dates(r, _INLINE_DATE, "quote_date")
    if not found:
        # A letter prints its date alone on a line near the top.
        for line in r.cells.text.first_page_lines(10):
            dates = find_dates(line.text)
            if len(dates) == 1 and dates[0][0] == line.text.strip():
                if isinstance(dates[0][1], date):
                    found.append(r.at_cell(dates[0][1], dates[0][0], line.located, "quote_date"))
                break
    return r.settle("quote_date", found)


def _validity(r: _Reading) -> Grounded[date] | None:
    found = _cell_dates(r, r.cells.text.cell_values(VALIDITY_LABELS), "validity_date")
    found += _text_dates(r, _INLINE_VALIDITY, "validity_date")
    relative = r.prose.find(_RELATIVE_VALIDITY)
    if not found and relative:
        printed = relative[0].group(0)
        r.issue("validity_date", "relative", f"validity is printed as {printed!r}, not a date")
        return None
    return r.settle("validity_date", found)


def _package_tag(r: _Reading, number: str | None) -> Grounded[str] | None:
    found: list[_Candidate[str]] = []
    for value in r.cells.text.cell_values(PACKAGE_LABELS):
        if match := _TAG.match(value.text.strip()):
            found.append(
                r.at_cell(match.group("value"), match.group("value"), value, "package_tag")
            )
    if not found:
        for hit in r.prose.find(_SUBJECT):
            base = hit.span("value")[0]
            for match in _TAG.finditer(hit.group("value")):
                tag = match.group("value")
                if tag != number:
                    found.append(
                        r.in_text(tag, tag, hit.passage, base + match.start(), "package_tag")
                    )
    return r.settle("package_tag", found)


def _supplier(r: _Reading) -> Grounded[str] | None:
    values = r.cells.text.cell_values(SUPPLIER_LABELS, first_line_only=True)
    if values:
        text = values[0].text.strip()
        return r.cells.keep(text, text, values[0], "supplier_name")
    # Otherwise the letterhead: the first line, when it reads as a company name.
    lines = r.cells.text.first_page_lines(1)
    if lines:
        text = lines[0].text.strip()
        if (
            len(text.split()) >= 2
            and not re.search(r"\d", text)
            and normalize_label(text) not in _HEADINGS
            and not text.isupper()
        ):
            return r.cells.keep(text, text, lines[0].located, "supplier_name")
    r.issue("supplier_name", "missing")
    return None


@dataclass(frozen=True, slots=True)
class _LeadTime:
    passage: Passage
    sentence: tuple[int, int]
    match: re.Match[str]
    minimum: Decimal
    maximum: Decimal

    @property
    def printed(self) -> str:
        return self.match.group("range")

    @property
    def text(self) -> str:
        return self.passage.text[self.sentence[0] : self.sentence[1]]


def _lead_times(r: _Reading) -> list[_LeadTime]:
    found: list[_LeadTime] = []
    for sentence in r.prose.sentences():
        start, end = sentence.start, sentence.end
        for match in _WEEKS.finditer(sentence.passage.text, start, end):
            if _VALIDITY_BEFORE.search(sentence.passage.text, start, match.start()):
                continue  # "valid for 12 weeks" is not a lead time
            low = Decimal(match.group("min"))
            high = Decimal(match.group("max")) if match.group("max") else low
            if high < low:
                r.issue("lead_time", "unreadable", f"range printed as {match.group('range')!r}")
                continue
            found.append(_LeadTime(sentence.passage, (start, end), match, low, high))
    return found


def _week_type(
    r: _Reading, lead: _LeadTime, ambiguities: list[str]
) -> tuple[Grounded[WeekType] | None, bool]:
    words = [w.lower() for w in (lead.match.group("kind"), lead.match.group("post")) if w]
    kinds = {_WEEK_WORDS[w] for w in words if w in _WEEK_WORDS}
    other = [w for w in words if w not in _WEEK_WORDS]
    if len(kinds) == 1 and not other:
        return r.prose.keep(
            kinds.pop(), lead.printed, lead.passage, "week_type", span=lead.match.span("range")
        ), False
    if kinds or other:
        ambiguities.append(
            f"The lead time is given as {lead.printed!r}, which does not say plainly whether "
            "the weeks are calendar weeks or working weeks."
        )
    else:
        ambiguities.append(
            f"The lead time is given as {lead.printed!r} without saying whether these are "
            "calendar weeks or working weeks."
        )
    return None, bool(kinds or other)


def _clock_basis(
    r: _Reading, lead: _LeadTime, ambiguities: list[str]
) -> tuple[Grounded[ClockBasis] | None, bool]:
    text = lead.passage.text
    start, end = lead.sentence
    named = [
        (basis, match) for basis, pattern in _BASES for match in pattern.finditer(text, start, end)
    ]
    covered = [match.span() for _, match in named]
    vague = [
        match
        for match in _VAGUE_START.finditer(text, start, end)
        if not any(a <= match.start() < b for a, b in covered)
    ]
    bases = {basis for basis, _ in named}
    if vague:
        ambiguities.append(
            f"The lead time runs {vague[0].group(0)!r}, which does not say whether the clock "
            f"starts at {_START_EVENTS}."
        )
    if len(bases) > 1:
        names = " and ".join(sorted(_BASIS_TEXT[b] for b in bases))
        ambiguities.append(f"The lead time names more than one start event: {names}.")
    if not bases and not vague:
        ambiguities.append(
            f"The quote gives a lead time of {lead.printed!r} but does not say what event "
            "starts the clock."
        )
    if len(bases) != 1 or vague:
        return None, bool(vague or len(bases) > 1)
    basis, match = named[0]
    return r.prose.keep(
        basis, match.group(0), lead.passage, "clock_basis", span=match.span()
    ), False


def _transit(r: _Reading) -> Grounded[int] | None:
    for value in r.cells.text.cell_values(TRANSIT_LABELS):
        if match := _DAYS.search(value.text):
            kind = (match.group("kind") or "").strip().lower()
            return r.cells.keep(
                int(match.group("days")),
                match.group("printed"),
                value,
                "transit_days",
                unit=f"{kind} days" if kind else "days",
            )
    hits = r.prose.find(_TRANSIT)
    if hits:
        hit = hits[0]
        kind = (hit.group("kind") or "").strip().lower()
        return r.prose.keep_hit(
            int(hit.group("days")),
            hit,
            "transit_days",
            "printed",
            unit=f"{kind} days" if kind else "days",
        )
    unstated = r.prose.find(_TRANSIT_UNSTATED)
    detail = f"printed as {unstated[0].group(0)!r}" if unstated else None
    r.issue("transit_days", "not_stated" if unstated else "missing", detail)
    return None


def _incoterms(r: _Reading) -> Grounded[str] | None:
    found = [
        r.in_text(
            hit.group("value"), hit.group("value"), hit.passage, hit.span("value")[0], "incoterms"
        )
        for hit in r.prose.find(_INCOTERM)
    ]
    if len({c.value.split()[0] for c in found}) == 1:
        # "FCA" and "FCA factory" name the same term: cite the fuller one.
        return max(found, key=lambda c: len(c.value)).keep()
    return r.settle("incoterms", found)


def supplier_question(
    number: str | None,
    tag: str | None,
    weeks: str | None,
    *,
    basis_missing: bool,
    week_type_missing: bool,
) -> str | None:
    """The exact question to send the supplier, or ``None`` when nothing is missing."""
    if not (basis_missing or week_type_missing):
        return None
    ref = f"quote {number}" if number else "your quote"
    if tag:
        ref += f" ({tag})"
    asks: list[str] = []
    if weeks is None:
        asks.append(f"the lead time in weeks and the event that starts it: {_START_EVENTS}")
    else:
        if basis_missing:
            asks.append(f"which event starts the lead time of {weeks}: {_START_EVENTS}")
        if week_type_missing:
            asks.append(f"whether the lead time of {weeks} is in calendar weeks or working weeks")
    if len(asks) == 1:
        return f"For {ref}, please confirm in writing {asks[0]}."
    numbered = "; ".join(f"({i}) {ask}" for i, ask in enumerate(asks, start=1))
    return f"For {ref}, please confirm in writing: {numbered}."


_TERMS = {
    "lead_time": (
        "Duration of the quoted manufacturing lead time in weeks, however it is labelled "
        "(lead time, production time, fabrication time or allowance, shipment after "
        "release); copy the full labelled line"
    ),
    "week_type": "Calendar or working weeks for this lead time; copy the full labelled line",
    "clock_basis": "The event explicitly starting lead time; copy the full labelled line",
}
_WEEK_LABEL = re.compile(r"(?i)\b(?:weeks?|wks?)\s*\)\s*[:|=]")
_CLOCK_LABELS = {"clock start", "lead time basis", "start event", "lead time starts"}
_DURATION_LABEL = re.compile(
    r"(?i)^(?:(?:factory|fabrication|manufacturing|production|delivery)\s+)?"
    r"(?:lead time|duration|allowance)(?:\s*\((?:weeks?|wks?)\))?$"
)
_WEEK_TYPE_LABELS = {"week type", "week basis", "factory calendar", "time basis"}


def _label(text: str) -> str:
    return re.split(r"[:|=]", text, maxsplit=1)[0].strip()


def _written_range(text: str) -> tuple[Decimal, Decimal] | None:
    if not _DURATION_LABEL.fullmatch(_label(text)):
        return None
    value = labelled_value(text)
    if _WEEK_LABEL.search(text):
        value += " weeks"
    match = _WEEKS.fullmatch(value)
    if match is None:
        return None
    low = Decimal(match.group("min"))
    high = Decimal(match.group("max") or match.group("min"))
    return (low, high) if high >= low else None


def _written_week_type(text: str) -> WeekType | None:
    label = _label(text)
    if normalize_label(label) not in _WEEK_TYPE_LABELS and not _DURATION_LABEL.fullmatch(label):
        return None
    value = labelled_value(text)
    if match := _WEEKS.fullmatch(value):
        kinds = {w.lower() for w in (match.group("kind"), match.group("post")) if w}
        return _WEEK_WORDS.get(kinds.pop()) if len(kinds) == 1 else None
    match = re.fullmatch(r"(?i)(calendar|working|work|business)\s+weeks?", value)
    return _WEEK_WORDS[match.group(1).lower()] if match else None


def _written_basis(text: str) -> ClockBasis | None:
    if label_of(text) not in _CLOCK_LABELS:
        return None
    value = labelled_value(text).rstrip(".")
    found = {
        basis
        for basis, pattern in _BASES
        if pattern.fullmatch(value) or pattern.fullmatch(f"after {value}")
    }
    return found.pop() if len(found) == 1 else None


def _agrees[T](read: Callable[[str], T | None], pages: Sequence[Page]) -> Callable[[str], T | None]:
    """A proposed term cannot select one of several explicitly printed alternatives."""
    terms = {
        value
        for page in pages
        for line in page.text().splitlines()
        if (value := read(line)) is not None
    }
    return read if len(terms) <= 1 else lambda _: None


def extract_quote(
    pages: Sequence[Page],
    *,
    doc_id: str,
    sha256: str,
    tables: Sequence[Table] = (),
    fallback: ExtractionFallback | None = None,
) -> QuoteExtraction:
    """Read one supplier quote from its pages (native text or OCR words)."""
    r = _Reading(pages, tables, doc_id, sha256)
    number = _quote_number(r)
    leads = _lead_times(r)
    no_quote = number is None and not leads
    if no_quote and fallback is None:
        r.issue("quote", "not_a_quote", "no quote number and no lead time in weeks")
        return QuoteExtraction(quote=None, issues=r.issues, report=r.report)

    ambiguities: list[str] = []
    week_ambiguities: list[str] = []
    basis_ambiguities: list[str] = []
    lead: _LeadTime | None = None
    minimum = maximum = None
    week_type = None
    clock_basis = None
    contested: set[str] = set()
    if not leads:
        r.issue("lead_time", "missing")
    elif len({(x.minimum, x.maximum) for x in leads}) > 1:
        printed = ", ".join(sorted({x.printed for x in leads}))
        r.issue("lead_time", "conflicting", f"printed as {printed}")
        ambiguities.append(f"The quote prints more than one lead time: {printed}.")
        contested.update(_TERMS)
    else:
        lead = leads[0]
        span = lead.match.span("range")
        minimum = r.prose.keep(
            lead.minimum, lead.printed, lead.passage, "lead_time_min_weeks", span=span, unit="wk"
        )
        maximum = r.prose.keep(
            lead.maximum, lead.printed, lead.passage, "lead_time_max_weeks", span=span, unit="wk"
        )
        week_type, week_conflict = _week_type(r, lead, week_ambiguities)
        clock_basis, basis_conflict = _clock_basis(r, lead, basis_ambiguities)
        if week_conflict:
            contested.add("week_type")
        if basis_conflict:
            contested.add("clock_basis")
        if hedge := _HEDGE.search(lead.text):
            r.issue(
                "lead_time",
                "qualified",
                f"the lead time is qualified by {hedge.group(0)!r}: {lead.text!r}",
            )
            contested.update(_TERMS)
    weeks = lead.printed if lead else None
    if fallback is not None:
        values = fallback.read(
            r.cells.source,
            r.prose.issues,
            r.prose.report,
            "supplier quote",
            missing_fields(
                {name: desc for name, desc in _TERMS.items() if name not in contested},
                {
                    "lead_time": minimum if maximum is not None else None,
                    "week_type": week_type,
                    "clock_basis": clock_basis,
                },
                r.issues,
            ),
            known={"quote_number": number.value if number else None, "lead_time": weeks},
        )
        if no_quote and not values.proposed:
            r.prose.issues[:] = [
                i for i in r.prose.issues if not (i.field == "lead_time" and i.reason == "missing")
            ]
            r.issue("quote", "not_a_quote", "no quote number and no lead time in weeks")
            return QuoteExtraction(quote=None, issues=r.issues, report=r.report)
        if span := values.get(
            "lead_time", _agrees(_written_range, pages), full_line=True, unit="wk"
        ):
            low, high = span.value
            if (minimum is None or minimum.value == low) and (
                maximum is None or maximum.value == high
            ):
                minimum = minimum or Grounded[Decimal](
                    value=low, evidence=span.evidence, confidence=span.confidence, unit=span.unit
                )
                maximum = maximum or Grounded[Decimal](
                    value=high, evidence=span.evidence, confidence=span.confidence, unit=span.unit
                )
                weeks = span.evidence.quote
        if week_type is None:
            week_type = values.get("week_type", _agrees(_written_week_type, pages), full_line=True)
            if week_type is not None:
                week_ambiguities.clear()
        if clock_basis is None:
            clock_basis = values.get("clock_basis", _agrees(_written_basis, pages), full_line=True)
            if clock_basis is not None:
                basis_ambiguities.clear()
    ambiguities.extend(week_ambiguities)
    ambiguities.extend(basis_ambiguities)
    tag = _package_tag(r, number.value if number else None)
    quote = Quote(
        doc_id=doc_id,
        quote_number=number,
        supplier_name=_supplier(r),
        quote_date=_quote_date(r),
        package_tag=tag,
        lead_time_min_weeks=minimum,
        lead_time_max_weeks=maximum,
        week_type=week_type,
        clock_basis=clock_basis,
        validity_date=_validity(r),
        transit_days=_transit(r),
        incoterms=_incoterms(r),
        ambiguities=ambiguities,
        supplier_question=supplier_question(
            number.value if number else None,
            tag.value if tag else None,
            weeks,
            basis_missing=clock_basis is None,
            week_type_missing=week_type is None,
        ),
    )
    return QuoteExtraction(quote=quote, issues=r.issues, report=r.report)


def read_quote(
    data: bytes,
    *,
    doc_id: str,
    sha256: str,
    file_name: str | None = None,
    fallback: ExtractionFallback | None = None,
) -> QuoteExtraction:
    """Read a supplier quote from PDF bytes with a text layer.

    A file that is not a readable PDF, or a scan with no text layer, gives no quote and
    an issue saying why (scans are read after OCR, through :func:`extract_quote`).
    """
    pages = pdf_pages(data, doc_id=doc_id, file_name=file_name)
    if isinstance(pages, ExtractionIssue):
        return QuoteExtraction(quote=None, issues=[pages])
    return extract_quote(
        pages, doc_id=doc_id, sha256=sha256, tables=extract_tables(data, pages), fallback=fallback
    )


__all__ = [
    "KNOWN_LABELS",
    "QuoteExtraction",
    "extract_quote",
    "read_quote",
    "supplier_question",
]
