import hashlib
import time

import pytest
from hypothesis import given
from hypothesis import strategies as st

from releasegate_core.ids import (
    CONTENT_ID_HEX_CHARS,
    IdPrefix,
    InvalidIdError,
    content_id,
    new_id,
    parse_id,
)


@pytest.mark.parametrize("prefix", list(IdPrefix))
def test_new_id_round_trips_through_parse(prefix: IdPrefix) -> None:
    value = new_id(prefix)
    assert value.startswith(f"{prefix.value}_")
    parsed_prefix, ulid = parse_id(value, expected=prefix)
    assert parsed_prefix is prefix
    assert str(ulid) == value.split("_", 1)[1]


def test_new_ids_are_unique_and_time_ordered() -> None:
    first = new_id(IdPrefix.RUN)
    time.sleep(0.002)
    second = new_id(IdPrefix.RUN)
    assert first != second
    assert first < second


@pytest.mark.parametrize(
    "value",
    [
        "run01JE5ZZZZZZZZZZZZZZZZZZZZZ",
        "xyz_01JE5ZZZZZZZZZZZZZZZZZZZZZ",
        "run_",
        "run_not-a-ulid",
        "run_01JE5ZZZZZZZZZZZZZZZZZZZZ",
        "run_81JE5ZZZZZZZZZZZZZZZZZZZZZ",
        "run_01JE5ZZZZZZZZZZZZZZZZZZZZI",
    ],
)
def test_parse_rejects_malformed_ids(value: str) -> None:
    with pytest.raises(InvalidIdError):
        parse_id(value)


def test_parse_rejects_wrong_expected_prefix() -> None:
    with pytest.raises(InvalidIdError, match="not a doc_ id"):
        parse_id(new_id(IdPrefix.RUN), expected=IdPrefix.DOCUMENT)


def test_content_id_is_stable_for_same_bytes() -> None:
    digest = hashlib.sha256(b"PO-ALPHA-001 Rev 3").hexdigest()
    assert content_id(digest) == content_id(digest.upper())
    assert content_id(digest) == f"doc_{digest[:CONTENT_ID_HEX_CHARS]}"


def test_content_id_differs_for_different_bytes() -> None:
    a = hashlib.sha256(b"rev 2").hexdigest()
    b = hashlib.sha256(b"rev 3").hexdigest()
    assert content_id(a) != content_id(b)


@pytest.mark.parametrize("value", ["", "abc", "g" * 64, "a" * 63, "a" * 65])
def test_content_id_rejects_non_digests(value: str) -> None:
    with pytest.raises(InvalidIdError):
        content_id(value)


@given(st.binary(max_size=256))
def test_content_id_property_deterministic(data: bytes) -> None:
    digest = hashlib.sha256(data).hexdigest()
    assert content_id(digest) == content_id(hashlib.sha256(bytes(data)).hexdigest())
    assert len(content_id(digest)) == len("doc_") + CONTENT_ID_HEX_CHARS
