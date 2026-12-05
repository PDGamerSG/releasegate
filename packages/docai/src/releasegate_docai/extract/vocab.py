"""Project vocabulary shared by the authority, delegation and release extractors.

Roles, package types and authority actions are printed in many ways ("EOR", "Owner's
Representative", "switchgear packages", "approve shop drawings and submittals"). These
functions map printed words to the enums of :mod:`releasegate_core.enums`, exactly or not
at all: a word they do not know gives ``None`` (or is listed as unknown) and the caller
reports it, so nothing is widened or narrowed by a guess.
"""

from __future__ import annotations

import re

from releasegate_core.enums import AuthorityAction, PackageType, Role
from releasegate_docai.extract.labels import normalize_label

_ROLE_NAMES: dict[str, Role] = {normalize_label(role.value): role for role in Role}
_ROLE_NAMES.update(
    {
        "eor": Role.ENGINEER_OF_RECORD,
        "engineer of record eor": Role.ENGINEER_OF_RECORD,
        "owner s representative": Role.OWNER_REPRESENTATIVE,
        "owners representative": Role.OWNER_REPRESENTATIVE,
        "owner s rep": Role.OWNER_REPRESENTATIVE,
        "owner rep": Role.OWNER_REPRESENTATIVE,
        "owner s project manager": Role.PROJECT_MANAGER,
        "pm": Role.PROJECT_MANAGER,
        "engineering project engineer": Role.PROJECT_ENGINEER,
        "procurement lead": Role.PROCUREMENT_MANAGER,
        "document control": Role.DOCUMENT_CONTROLLER,
    }
)

ROLE_PATTERN = re.compile(
    r"\b(?:engineer\s+of\s+record|owner['\u2019]?s?\s+representative|owner\s+rep(?:resentative)?"
    r"|project\s+manager|project\s+engineer|procurement\s+manager|contracts\s+manager"
    r"|document\s+controller|scheduler|buyer|EOR)\b",
    re.IGNORECASE,
)
"""Role phrases as they appear in running text and signature blocks."""


def parse_role(text: str) -> Role | None:
    """The role ``text`` names exactly (``"Engineer of Record"``, ``"EOR"``), else ``None``."""
    label = normalize_label(text)
    if label in _ROLE_NAMES:
        return _ROLE_NAMES[label]
    # "Owner's Representative, Aldermoor Campus Holdings": the role before the company.
    head = normalize_label(text.split(",")[0])
    return _ROLE_NAMES.get(head)


_PACKAGE_NAMES: dict[str, PackageType] = {t.value: t for t in PackageType}
_PACKAGE_NAMES.update(
    {
        "swgr": PackageType.SWITCHGEAR,
        "swbd": PackageType.SWITCHBOARD,
        "xfmr": PackageType.TRANSFORMER,
        "transformers": PackageType.TRANSFORMER,
        "gen": PackageType.GENERATOR,
        "genset": PackageType.GENERATOR,
        "generator set": PackageType.GENERATOR,
        "generators": PackageType.GENERATOR,
        "uninterruptible power supply": PackageType.UPS,
        "power distribution unit": PackageType.PDU,
        "pdus": PackageType.PDU,
        "automatic transfer switch": PackageType.ATS,
        "transfer switch": PackageType.ATS,
        "switchboards": PackageType.SWITCHBOARD,
    }
)
ALL_PACKAGES = frozenset({"all", "all packages", "any", "all package types", "all types"})


def parse_package_types(text: str) -> tuple[list[PackageType], list[str]] | None:
    """The package types a list names (``"switchgear, switchboard"``), and the words it
    could not map. ``None`` when the text says every package (``"All"``)."""
    if normalize_label(text) in ALL_PACKAGES:
        return None
    found: list[PackageType] = []
    unknown: list[str] = []
    for part in re.split(r",|;|/|\band\b|\bor\b|&", text):
        label = normalize_label(part)
        label = re.sub(r"\s+(?:packages?|equipment)$", "", label).strip()
        if not label:
            continue
        kind = _PACKAGE_NAMES.get(label) or _PACKAGE_NAMES.get(label.removesuffix("s"))
        if kind is None:
            unknown.append(part.strip())
        elif kind not in found:
            found.append(kind)
    return found, unknown


_ACTION_PHRASES: tuple[tuple[AuthorityAction, re.Pattern[str]], ...] = (
    (
        AuthorityAction.APPROVE_SUBMITTAL,
        re.compile(r"approv\w*\s+(?:of\s+)?(?:the\s+)?(?:shop\s+drawings?|submittals?)", re.I),
    ),
    (
        AuthorityAction.EARLY_RELEASE,
        re.compile(r"(?:early|partial|risk)\s+(?:or\s+(?:early|partial|risk)\s+)?release", re.I),
    ),
    (
        AuthorityAction.RELEASE_TO_MANUFACTURE,
        re.compile(
            r"(?<!early )(?<!partial )(?<!risk )release\s+(?:to|for)\s+"
            r"(?:manufactur\w*|fabricat\w*|production)",
            re.I,
        ),
    ),
    (
        AuthorityAction.APPROVE_CHANGE_ORDER,
        re.compile(r"change\s+orders?|(?:purchase\s+order|po)\s+changes?", re.I),
    ),
)

_ACTION_HEADERS: dict[str, AuthorityAction] = {
    "approve submittals": AuthorityAction.APPROVE_SUBMITTAL,
    "approve shop drawings": AuthorityAction.APPROVE_SUBMITTAL,
    "submittal approval": AuthorityAction.APPROVE_SUBMITTAL,
    "release to manufacture": AuthorityAction.RELEASE_TO_MANUFACTURE,
    "release to mfg": AuthorityAction.RELEASE_TO_MANUFACTURE,
    "release for fabrication": AuthorityAction.RELEASE_TO_MANUFACTURE,
    "early release": AuthorityAction.EARLY_RELEASE,
    "partial release": AuthorityAction.EARLY_RELEASE,
    "early or partial release": AuthorityAction.EARLY_RELEASE,
    "approve po changes": AuthorityAction.APPROVE_CHANGE_ORDER,
    "approve change orders": AuthorityAction.APPROVE_CHANGE_ORDER,
    "change orders": AuthorityAction.APPROVE_CHANGE_ORDER,
}


def actions_in_text(text: str) -> list[AuthorityAction]:
    """Actions a sentence names, in enum order ("approve shop drawings and submittals")."""
    named = {action for action, pattern in _ACTION_PHRASES if pattern.search(text)}
    return [action for action in AuthorityAction if action in named]


def action_for_header(text: str) -> AuthorityAction | None:
    """The action an authority matrix column heading names, exactly, else ``None``."""
    return _ACTION_HEADERS.get(normalize_label(text))


__all__ = [
    "ALL_PACKAGES",
    "ROLE_PATTERN",
    "action_for_header",
    "actions_in_text",
    "parse_package_types",
    "parse_role",
]
