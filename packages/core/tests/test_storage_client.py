"""S3 client configuration. No S3 service is needed: nothing listens on port 1."""

from typing import Any

import pytest
from botocore.exceptions import EndpointConnectionError

from releasegate_core.storage import make_s3_client

CLOSED_ENDPOINT = "http://127.0.0.1:1"


def test_timeout_bounds_connect_and_read() -> None:
    config = make_s3_client(
        CLOSED_ENDPOINT, "key", "secret", "us-east-1", timeout_s=1.5
    ).meta.config
    # The botocore stubs do not declare Config's option attributes.
    assert getattr(config, "connect_timeout") == 1.5  # noqa: B009
    assert getattr(config, "read_timeout") == 1.5  # noqa: B009


def _attempts_against_dead_endpoint(timeout_s: float | None) -> int:
    client = make_s3_client(CLOSED_ENDPOINT, "key", "secret", "us-east-1", timeout_s=timeout_s)
    attempts: list[str] = []

    def count(**_: Any) -> None:
        attempts.append("sent")

    client.meta.events.register("before-send.s3.HeadBucket", count)
    with pytest.raises(EndpointConnectionError):
        client.head_bucket(Bucket="releasegate")
    return len(attempts)


def test_timeout_turns_off_retries() -> None:
    assert _attempts_against_dead_endpoint(timeout_s=1.0) == 1


def test_default_client_keeps_botocore_retries() -> None:
    assert _attempts_against_dead_endpoint(timeout_s=None) > 1
