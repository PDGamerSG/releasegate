"""Deny-list of real company names that synthetic data must never use.

Synthetic documents must not be mistaken for documents from a real manufacturer,
contractor, engineer or owner (SPEC §19 rule 5). Every generated organization, person and
project name is checked against this list.

Matching works on whole words after lowercasing and dropping punctuation, so "ABB" is
caught in "ABB Power" but not in "Abbotsford". A multi-word entry also matches when its
words are run together, so "Square D" catches "SquareD" and "Squared".
"""

from __future__ import annotations

import re

MANUFACTURERS: tuple[str, ...] = (
    "ABB",
    "Aggreko",
    "Allis-Chalmers",
    "Anord Mardix",
    "APC",
    "ASCO",
    "Atlas Copco",
    "Caterpillar",
    "CG Power",
    "Crompton Greaves",
    "Cummins",
    "Cutler-Hammer",
    "Delta Electronics",
    "Doosan",
    "Eaton",
    "Elsewedy",
    "Emerson",
    "EnerSys",
    "ERMCO",
    "FG Wilson",
    "Fuji Electric",
    "GE",
    "GE Vernova",
    "General Electric",
    "Generac",
    "Hammond Power",
    "Himoinsa",
    "Hitachi",
    "Hitachi Energy",
    "Howard Industries",
    "Hubbell",
    "Hyosung",
    "Hyundai Electric",
    "JST Power",
    "Kirloskar",
    "Kohler",
    "Legrand",
    "Leviton",
    "Liebert",
    "LS Electric",
    "Lucy Electric",
    "Mahindra Powerol",
    "Mission Critical Group",
    "Mitsubishi",
    "Mitsubishi Electric",
    "MTU",
    "nVent",
    "Ormazabal",
    "Perkins",
    "Piller",
    "Pioneer Power",
    "Powell Industries",
    "Prolec",
    "Rehlko",
    "Riello",
    "Rittal",
    "Rolls-Royce",
    "Russelectric",
    "Schneider",
    "Schneider Electric",
    "Siemens",
    "Siemens Energy",
    "Socomec",
    "SPX Transformer",
    "Square D",
    "Starline",
    "Thomson Power",
    "Toshiba",
    "Trystar",
    "Vertiv",
    "Virginia Transformer",
    "Wartsila",
    "WEG",
    "Westinghouse",
    "Zenith Controls",
)

CONTRACTORS_AND_ENGINEERS: tuple[str, ...] = (
    "AECOM",
    "Arup",
    "Balfour Beatty",
    "Bechtel",
    "Black & Veatch",
    "Burns & McDonnell",
    "Clayco",
    "Clark Construction",
    "Comfort Systems",
    "Cupertino Electric",
    "DPR",
    "DPR Construction",
    "EMCOR",
    "Faith Technologies",
    "Fluor",
    "Gilbane",
    "Hensel Phelps",
    "Holder Construction",
    "IES Holdings",
    "Jacobs",
    "Kiewit",
    "Larsen & Toubro",
    "Mace",
    "M.C. Dean",
    "McCarthy Building",
    "Mortenson",
    "MYR Group",
    "Quanta Services",
    "Rosendin",
    "Skanska",
    "Sterling Construction",
    "Swinerton",
    "Syska Hennessy",
    "Turner Construction",
    "Whiting-Turner",
    "WSP",
)

OWNERS_AND_OPERATORS: tuple[str, ...] = (
    "Aligned Data Centers",
    "Amazon",
    "AWS",
    "CoreSite",
    "CyrusOne",
    "Digital Realty",
    "Equinix",
    "Google",
    "Iron Mountain",
    "Meta",
    "Microsoft",
    "NTT",
    "Oracle",
    "QTS",
    "Stack Infrastructure",
    "Vantage Data Centers",
)

CHALLENGE_NAMES: tuple[str, ...] = ("Kaya", "Amber")
"""The challenge host and its agent, so no synthetic entity looks like it came from them."""

DENY_LIST: tuple[str, ...] = (
    *MANUFACTURERS,
    *CONTRACTORS_AND_ENGINEERS,
    *OWNERS_AND_OPERATORS,
    *CHALLENGE_NAMES,
)


class RealNameError(ValueError):
    """Raised when a synthetic name matches a real company on the deny-list."""


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower().replace("&", " and "))


_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = tuple(
    (entry, tuple(_words(entry))) for entry in DENY_LIST
)


def real_names_in(text: str) -> list[str]:
    """Deny-list entries that appear in ``text`` as whole words."""
    words = _words(text)
    hits: list[str] = []
    for entry, pattern in _PATTERNS:
        if _contains(words, pattern):
            hits.append(entry)
    return hits


def _contains(words: list[str], pattern: tuple[str, ...]) -> bool:
    joined = "".join(pattern)
    for start in range(len(words)):
        if tuple(words[start : start + len(pattern)]) == pattern:
            return True
        # Run-together spellings: "Square D" written as "SquareD" or "Square-D".
        if any("".join(words[start : start + k]) == joined for k in range(1, len(pattern) + 1)):
            return True
    return False


def is_real(text: str) -> bool:
    return bool(real_names_in(text))


def assert_not_real(text: str) -> None:
    hits = real_names_in(text)
    if hits:
        raise RealNameError(f"{text!r} matches real names on the deny-list: {', '.join(hits)}")
