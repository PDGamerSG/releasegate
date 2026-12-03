"""Contract excerpts and addenda.

The release rules read four kinds of clause: the order of precedence between documents,
the requirement to approve shop drawings before fabrication, the duty to disclose
deviations in writing, and whether early or partial release is allowed and who may
authorize it. Clause wording is written for this project. Where it follows a public
reference, the clause names that reference, and the PDF lists it in a sources note.

An addendum changes the contract after award. One issued after a submittal was approved
can change a release-critical requirement, such as the interrupting rating (SPEC §18 case 7).
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Spacer

from releasegate_core.catalog import load_catalog
from releasegate_core.enums import DocType, PackageType, Role
from releasegate_synth.documents.pdf import TIMES, Styles, available_width, render_pdf
from releasegate_synth.documents.po import AttributeValue
from releasegate_synth.registry import SyntheticOrganization, SyntheticPerson
from releasegate_synth.world import ROLE_TITLES

FAR_52_236_21 = (
    "FAR 52.236-21, Specifications and Drawings for Construction "
    "(https://www.acquisition.gov/far/52.236-21)"
)


class ClauseKind(StrEnum):
    PRECEDENCE = "precedence"
    SHOP_DRAWINGS = "shop_drawings"
    DEVIATIONS = "deviations"
    EARLY_RELEASE = "early_release"
    OTHER = "other"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Clause(_Model):
    number: Annotated[str, Field(pattern=r"^[0-9]+(\.[0-9]+)*$")]
    title: Annotated[str, Field(min_length=1)]
    text: Annotated[str, Field(min_length=1)]
    kind: ClauseKind
    source: str | None = None
    """The public reference the wording follows, if any."""


class ContractExcerpt(_Model):
    synthetic: Literal[True] = True
    contract_number: Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9-]*$")]
    title: str
    project_code: str
    project_name: str
    owner: SyntheticOrganization
    contractor: SyntheticOrganization
    effective: date
    clauses: Annotated[list[Clause], Field(min_length=1)]


PRECEDENCE_WORDS: dict[DocType, str] = {
    DocType.CONTRACT: "this Agreement",
    DocType.ADDENDUM: "Addenda, the most recent governing",
    DocType.PURCHASE_ORDER: "the Purchase Order and its executed revisions",
    DocType.SUBMITTAL: "approved Shop Drawings and Submittals",
    DocType.EARLY_RELEASE: "written early release authorizations",
}


def precedence_clause(order: list[DocType], number: str, variant: int = 0) -> Clause:
    items = "; ".join(
        f"({chr(97 + i)}) {PRECEDENCE_WORDS.get(t, t.value.replace('_', ' '))}"
        for i, t in enumerate(order)
    )
    text = (
        "In the event of a conflict or inconsistency among the Contract Documents, they "
        f"govern in the following order of precedence, highest first: {items}."
        if variant == 0
        else "Where documents disagree, the document listed earlier controls over any "
        f"document listed later: {items}. A later document does not amend an earlier one "
        "unless it says so expressly."
    )
    return Clause(number=number, title="Order of precedence", text=text, kind=ClauseKind.PRECEDENCE)


def shop_drawing_clause(number: str, approver: Role, variant: int = 0) -> Clause:
    who = ROLE_TITLES[approver]
    text = (
        "The Contractor shall not release any equipment to manufacture, nor begin "
        "fabrication, until the shop drawings for that equipment have been approved in "
        f"writing by the {who}. Approval of shop drawings does not relieve the Contractor "
        "of responsibility for errors in them or for compliance with the Contract."
        if variant == 0
        else f"Fabrication may start only after written approval of the shop drawings by the "
        f"{who}. A stamp applies only to the revision it names. Approval is not a complete "
        "check and does not relieve the Contractor of its obligations."
    )
    return Clause(
        number=number,
        title="Shop drawings",
        text=text,
        kind=ClauseKind.SHOP_DRAWINGS,
        source=f"Adapted from {FAR_52_236_21}, paragraph (d)",
    )


def deviation_clause(number: str, variant: int = 0) -> Clause:
    text = (
        "If shop drawings or submittals vary from the Contract requirements, the Contractor "
        "shall describe each variation in writing, separate from the drawings, at the time "
        "of submission. A variation not disclosed in this way is not approved, even if the "
        "drawings carry an approval stamp."
        if variant == 0
        else "Every deviation from the Contract shall be listed in a written statement "
        "submitted with the shop drawings. Undisclosed deviations remain non-conforming "
        "whatever the review disposition."
    )
    return Clause(
        number=number,
        title="Deviations",
        text=text,
        kind=ClauseKind.DEVIATIONS,
        source=f"Adapted from {FAR_52_236_21}, paragraph (e)",
    )


def early_release_clause(
    number: str, allowed: bool, authorizer: Role = Role.OWNER_REPRESENTATIVE, variant: int = 0
) -> Clause:
    who = ROLE_TITLES[authorizer]
    if not allowed:
        text = (
            "No equipment shall be released to manufacture before final approval of the "
            "shop drawings. Early or partial release is not permitted under this Contract."
        )
    elif variant == 0:
        text = (
            f"The {who} may, in writing, authorize release to manufacture of a stated portion "
            "of the equipment before final approval of the shop drawings. The authorization "
            "must identify the released scope and its period of validity. Release under this "
            "clause is at the Contractor's risk and is not approval of the submittal."
        )
    else:
        text = (
            f"A partial or early release requires a written authorization signed by the {who} "
            "that names the released scope (for example, specific sections) and the dates it "
            "is valid. It does not approve the submittal."
        )
    return Clause(
        number=number, title="Early or partial release", text=text, kind=ClauseKind.EARLY_RELEASE
    )


def _long(day: date) -> str:
    return f"{day:%B} {day.day}, {day.year}"


def render_contract_pdf(excerpt: ContractExcerpt) -> bytes:
    styles = Styles(TIMES, base_size=10.5)
    story: list[Flowable] = [
        styles.para(f"EXCERPT FROM CONTRACT {excerpt.contract_number}", size=13, bold=True),
        styles.para(excerpt.title, size=11, italic=True, space_after=6),
        styles.para(f"Project: {excerpt.project_name}"),
        styles.para(f"Owner: {excerpt.owner.name}"),
        styles.para(f"Contractor: {excerpt.contractor.name}"),
        styles.para(f"Effective date: {_long(excerpt.effective)}"),
        Spacer(1, 6 * mm),
        styles.para(
            "Only the articles below are reproduced. All other terms of the Contract remain "
            "in force.",
            italic=True,
            space_after=8,
        ),
    ]
    for clause in excerpt.clauses:
        story += [
            styles.para(f"Article {clause.number}  {clause.title}", bold=True, space_after=2),
            styles.para(clause.text, space_after=8),
        ]
    sources = sorted({c.source for c in excerpt.clauses if c.source})
    if sources:
        story += [Spacer(1, 4 * mm), styles.para("Sources", size=9, bold=True)]
        story += [styles.para(source, size=8) for source in sources]
    return render_pdf(
        story,
        title=f"Contract {excerpt.contract_number} excerpt",
        author=excerpt.owner.name,
        subject="Synthetic contract excerpt",
        page_size=LETTER,
        fonts=TIMES,
        margins_mm=24,
    )


# --- Addenda ----------------------------------------------------------------------------


class Addendum(_Model):
    synthetic: Literal[True] = True
    number: Annotated[int, Field(ge=1)]
    contract_number: str
    project_name: str
    issued: date
    issuer: SyntheticOrganization
    signed_by: SyntheticPerson
    package_tag: str
    package_type: PackageType
    changes: Annotated[list[AttributeValue], Field(min_length=1)]
    """Requirements that this addendum sets, as printed."""
    narrative: str = ""


def render_addendum_pdf(addendum: Addendum) -> bytes:
    styles = Styles(TIMES, base_size=10.5)
    width = available_width(LETTER, margins_mm=24)
    catalog = (
        load_catalog(addendum.package_type)
        if addendum.package_type is not PackageType.OTHER
        else None
    )
    rows = [["Item", "Requirement"]] + [
        [
            change.label or (catalog.get(change.key).label if catalog else change.key),
            change.value,
        ]
        for change in addendum.changes
    ]
    story: list[Flowable] = [
        styles.para(addendum.issuer.name, size=13, bold=True),
        styles.para(f"ADDENDUM NO. {addendum.number}", size=12, bold=True, space_after=4),
        styles.para(f"Contract {addendum.contract_number}, {addendum.project_name}"),
        styles.para(f"Issued {_long(addendum.issued)}"),
        styles.para(
            f"Applies to: {addendum.package_tag} ({addendum.package_type.value})", space_after=6
        ),
        styles.para(
            "This addendum modifies the Contract Documents as follows. Where it conflicts "
            "with an earlier document, this addendum governs.",
            space_after=6,
        ),
    ]
    if addendum.narrative:
        story.append(styles.para(addendum.narrative, space_after=6))
    story += [
        styles.grid_table(rows, [width * 0.4, width * 0.6]),
        Spacer(1, 8 * mm),
        styles.para(f"/s/ {addendum.signed_by.name}, {addendum.signed_by.title}", bold=True),
    ]
    return render_pdf(
        story,
        title=f"Addendum {addendum.number} to contract {addendum.contract_number}",
        author=addendum.issuer.name,
        subject="Synthetic contract addendum",
        page_size=LETTER,
        fonts=TIMES,
        margins_mm=24,
    )
