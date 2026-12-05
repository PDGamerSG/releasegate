"""The fixed wording of each kind of draft.

A template holds only wording that is true of every draft of its kind. Facts come from
the findings and hand-offs a draft is built from, each with its citation; a template
never adds a name, a number, a date or a promise of its own. ``{project}`` and
``{package}`` are the only fields, and both come from the input envelopes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from releasegate_core.enums import DraftKind, Role

NOT_SENT: Final = "DRAFT. Not sent. ReleaseGate writes drafts only and has no way to send them."
SYNTHETIC: Final = "SYNTHETIC DATA. Every value below comes from synthetic project records."
MISSING: Final = "no document on file yet: this point asks for it"
"""Shown in place of citation numbers on a point that reports missing evidence."""
PARTIAL: Final = (
    "This is a partial release. Manufacture only the scope stated in the early release "
    "authorization cited under R9. Everything outside that scope stays on hold."
)


@dataclass(frozen=True, slots=True)
class Template:
    """The wording around the numbered points of one kind of draft."""

    title: str
    opening: str
    closing: str


TEMPLATES: Final[dict[DraftKind, Template]] = {
    DraftKind.RELEASE_LETTER: Template(
        title="Release to manufacture",
        opening=(
            "Package {package} on project {project} has passed every release rule on the "
            "evidence cited below. Once this letter is approved and signed, the package "
            "is released for manufacture under the purchase order and the approved "
            "submittal cited here."
        ),
        closing=(
            "Before anyone sends this letter, a person with release-to-manufacture "
            "authority under the project's authority matrix must review and sign it."
        ),
    ),
    DraftKind.RESUBMITTAL_REQUEST: Template(
        title="Request for resubmittal",
        opening=(
            "The submittal for package {package} on project {project} does not meet the "
            "checks below. Please resubmit with each point corrected, or explain in "
            "writing why the submittal is correct as it stands."
        ),
        closing=(
            "If the purchase order is what should change instead, revise the purchase "
            "order and do not send this request."
        ),
    ),
    DraftKind.APPROVAL_REQUEST: Template(
        title="Request for approval",
        opening=(
            "Package {package} on project {project} cannot be released until the "
            "approvals below are on file. Please provide each one, or tell us why it "
            "cannot be given."
        ),
        closing="Please reply with the signed document for each point, not a summary.",
    ),
    DraftKind.RFI: Template(
        title="Request for information",
        opening=(
            "To decide whether package {package} on project {project} can be released, "
            "we need the information below."
        ),
        closing=(
            "Please answer each point with the document that shows it. Until then the "
            "package stays on hold."
        ),
    ),
}

KIND_ORDER: Final[tuple[DraftKind, ...]] = (
    DraftKind.RELEASE_LETTER,
    DraftKind.RESUBMITTAL_REQUEST,
    DraftKind.APPROVAL_REQUEST,
    DraftKind.RFI,
)
"""The order drafts are listed in: the release letter first, then what unblocks most."""


def role_name(role: Role) -> str:
    """``engineer_of_record`` as ``engineer of record``."""
    return role.value.replace("_", " ")


def sentence(text: str) -> str:
    """``text`` with a capital first letter and a closing full stop."""
    text = text.strip()
    if not text:
        return text
    text = text[0].upper() + text[1:]
    return text if text[-1] in ".?!" else text + "."


def fill(template: str, *, project: str | None, package: str | None) -> str:
    """Fill ``{project}`` and ``{package}``, naming a missing one plainly."""
    return template.format(
        project=project or "(project not named)",
        package=package or "(package not named)",
    )


__all__ = [
    "KIND_ORDER",
    "MISSING",
    "NOT_SENT",
    "PARTIAL",
    "SYNTHETIC",
    "TEMPLATES",
    "Template",
    "fill",
    "role_name",
    "sentence",
]
