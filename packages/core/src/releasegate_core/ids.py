"""Prefixed identifiers.

Random identifiers are ULIDs with a type prefix, for example ``run_01JE...``. They sort
by creation time, which keeps event logs and run lists in order.

Documents are content-addressed instead: the same bytes always get the same ``doc_`` id,
so re-uploading a file under another name deduplicates (SPEC §18, case 12).
"""

from __future__ import annotations

import re
from enum import StrEnum

from ulid import ULID


class IdPrefix(StrEnum):
    """Type prefix of an identifier."""

    RUN = "run"
    DOCUMENT = "doc"
    PACKAGE = "pkg"
    PROJECT = "prj"
    ORGANIZATION = "org"
    USER = "usr"
    VERDICT = "vrd"
    EVENT = "evt"
    JOB = "job"
    TOKEN = "tok"
    REQUEST = "req"
    """An API request, echoed in the ``X-Request-ID`` header and in problem details."""
    DRAFT = "drf"
    """A draft written by ``draft_actions``. Drafts are never sent by ReleaseGate."""


_ULID_RE = re.compile(r"^[0-7][0-9A-HJKMNP-TV-Z]{25}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
CONTENT_ID_HEX_CHARS = 24
"""Hex characters of the sha256 kept in a content id (96 bits; collisions are negligible)."""


class InvalidIdError(ValueError):
    """Raised when a string is not a well-formed prefixed identifier."""


def new_id(prefix: IdPrefix) -> str:
    """Return a new time-ordered identifier such as ``run_01JE5...``."""
    return f"{prefix.value}_{ULID()}"


def parse_id(value: str, expected: IdPrefix | None = None) -> tuple[IdPrefix, ULID]:
    """Split a ULID-based identifier into its prefix and ULID.

    Raises :class:`InvalidIdError` for anything malformed, including a prefix other than
    ``expected`` when one is given.
    """
    prefix_text, sep, body = value.partition("_")
    if not sep:
        raise InvalidIdError(f"identifier {value!r} has no prefix separator")
    try:
        prefix = IdPrefix(prefix_text)
    except ValueError as exc:
        raise InvalidIdError(f"identifier {value!r} has unknown prefix {prefix_text!r}") from exc
    if expected is not None and prefix is not expected:
        raise InvalidIdError(f"identifier {value!r} is not a {expected.value}_ id")
    if not _ULID_RE.match(body):
        raise InvalidIdError(f"identifier {value!r} does not carry a valid ULID")
    return prefix, ULID.from_str(body)


def content_id(sha256_hex: str, prefix: IdPrefix = IdPrefix.DOCUMENT) -> str:
    """Return the content-addressed id for a sha256 digest, for example ``doc_3f2a...``."""
    digest = sha256_hex.lower()
    if not _SHA256_RE.match(digest):
        raise InvalidIdError(f"{sha256_hex!r} is not a sha256 hex digest")
    return f"{prefix.value}_{digest[:CONTENT_ID_HEX_CHARS]}"
