"""S3 backend tests against a real S3-compatible service (MinIO).

They run when RG_TEST_S3_ENDPOINT is set, as in CI and with `just infra-up` locally.
"""

import hashlib
import os
import uuid

import pytest

from releasegate_core.ids import content_id
from releasegate_core.storage import ObjectNotFoundError, S3ObjectStore, make_s3_client

ENDPOINT = os.environ.get("RG_TEST_S3_ENDPOINT")
pytestmark = pytest.mark.skipif(not ENDPOINT, reason="set RG_TEST_S3_ENDPOINT to run S3 tests")

QUOTE = b"%PDF-1.7 synthetic quote Q-ALPHA-XFMR-2 lead time 30-34 weeks"


@pytest.fixture
def store() -> S3ObjectStore:
    client = make_s3_client(
        ENDPOINT,
        os.environ.get("RG_TEST_S3_ACCESS_KEY_ID", "releasegate"),
        os.environ.get("RG_TEST_S3_SECRET_ACCESS_KEY", "releasegate-dev-only"),
        "us-east-1",
    )
    bucket = f"rg-test-{uuid.uuid4().hex[:12]}"
    s3_store = S3ObjectStore(client, bucket)
    s3_store.ensure_bucket()
    return s3_store


def test_put_get_round_trip(store: S3ObjectStore) -> None:
    stored = store.put(QUOTE)
    digest = hashlib.sha256(QUOTE).hexdigest()
    assert stored.doc_id == content_id(digest)
    assert stored.uri == f"s3://{store.bucket}/objects/{digest[:2]}/{digest[2:4]}/{digest}"
    assert store.get(digest) == QUOTE


def test_same_bytes_twice_store_one_object(store: S3ObjectStore) -> None:
    first = store.put(QUOTE)
    second = store.put(QUOTE)
    assert (first.created, second.created) == (True, False)
    assert second.doc_id == first.doc_id
    listed = store.client.list_objects_v2(Bucket=store.bucket).get("Contents", [])
    assert len(listed) == 1


def test_missing_object(store: S3ObjectStore) -> None:
    assert store.exists("f" * 64) is False
    with pytest.raises(ObjectNotFoundError):
        store.get("f" * 64)


def test_ensure_bucket_is_idempotent(store: S3ObjectStore) -> None:
    store.ensure_bucket()
    store.ensure_bucket()
