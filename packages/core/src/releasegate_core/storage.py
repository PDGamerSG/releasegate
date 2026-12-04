"""Content-addressed object storage.

Every stored file is keyed by the sha256 of its bytes. Storing the same bytes twice
(for example the same PO uploaded under two file names, SPEC §18 case 12) keeps one object
and returns the same document id.

Two backends share one interface: a local directory, and any S3-compatible service
(MinIO locally, S3 or R2 in the cloud).
"""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from pydantic import BaseModel, ConfigDict

from releasegate_core.ids import content_id
from releasegate_core.settings import CoreSettings, get_settings

if TYPE_CHECKING:
    from types_boto3_s3.client import S3Client


class StoredObject(BaseModel):
    model_config = ConfigDict(frozen=True)

    sha256: str
    doc_id: str
    size_bytes: int
    uri: str
    created: bool
    """False when identical bytes were already stored."""


class ObjectNotFoundError(LookupError):
    pass


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _shard(digest: str) -> str:
    return f"{digest[:2]}/{digest[2:4]}/{digest}"


class ObjectStore(Protocol):
    def put(self, data: bytes) -> StoredObject: ...

    def get(self, sha256: str) -> bytes: ...

    def exists(self, sha256: str) -> bool: ...

    def uri_for(self, sha256: str) -> str: ...


class LocalObjectStore:
    """Objects as files under ``root/ab/cd/<sha256>``, written atomically."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def _path(self, digest: str) -> Path:
        return self.root / _shard(digest)

    def uri_for(self, sha256: str) -> str:
        return self._path(sha256).resolve().as_uri()

    def exists(self, sha256: str) -> bool:
        return self._path(sha256).is_file()

    def put(self, data: bytes) -> StoredObject:
        digest = sha256_hex(data)
        path = self._path(digest)
        created = not path.is_file()
        if created:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".upload-")
            try:
                with os.fdopen(fd, "wb") as handle:
                    handle.write(data)
                Path(tmp).replace(path)
            except BaseException:
                Path(tmp).unlink(missing_ok=True)
                raise
        return StoredObject(
            sha256=digest,
            doc_id=content_id(digest),
            size_bytes=len(data),
            uri=self.uri_for(digest),
            created=created,
        )

    def get(self, sha256: str) -> bytes:
        path = self._path(sha256)
        if not path.is_file():
            raise ObjectNotFoundError(sha256)
        data = path.read_bytes()
        if sha256_hex(data) != sha256:
            raise ValueError(f"stored object {sha256} is corrupt")
        return data


class S3ObjectStore:
    """Objects in an S3-compatible bucket under ``prefix/ab/cd/<sha256>``."""

    def __init__(self, client: S3Client, bucket: str, prefix: str = "objects") -> None:
        self.client = client
        self.bucket = bucket
        self.prefix = prefix.strip("/")

    def _key(self, digest: str) -> str:
        return f"{self.prefix}/{_shard(digest)}"

    def uri_for(self, sha256: str) -> str:
        return f"s3://{self.bucket}/{self._key(sha256)}"

    def ensure_bucket(self) -> None:
        existing = {b.get("Name") for b in self.client.list_buckets().get("Buckets", [])}
        if self.bucket not in existing:
            self.client.create_bucket(Bucket=self.bucket)

    def exists(self, sha256: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self.client.head_object(Bucket=self.bucket, Key=self._key(sha256))
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in {"404", "NoSuchKey", "NotFound"}:
                return False
            raise
        return True

    def put(self, data: bytes) -> StoredObject:
        digest = sha256_hex(data)
        created = not self.exists(digest)
        if created:
            self.client.put_object(
                Bucket=self.bucket,
                Key=self._key(digest),
                Body=data,
                ChecksumSHA256=_b64(digest),
            )
        return StoredObject(
            sha256=digest,
            doc_id=content_id(digest),
            size_bytes=len(data),
            uri=self.uri_for(digest),
            created=created,
        )

    def get(self, sha256: str) -> bytes:
        from botocore.exceptions import ClientError

        try:
            response = self.client.get_object(Bucket=self.bucket, Key=self._key(sha256))
        except ClientError as exc:
            raise ObjectNotFoundError(sha256) from exc
        data = response["Body"].read()
        if sha256_hex(data) != sha256:
            raise ValueError(f"stored object {sha256} is corrupt")
        return data


def _b64(hex_digest: str) -> str:
    import base64

    return base64.b64encode(bytes.fromhex(hex_digest)).decode("ascii")


def make_s3_client(
    endpoint_url: str | None,
    access_key_id: str,
    secret_access_key: str,
    region: str,
    *,
    timeout_s: float | None = None,
) -> S3Client:
    """An S3 client with path-style addressing, which MinIO and R2 both accept.

    ``timeout_s`` bounds the connect and read time of each call and turns off retries.
    Health probes use it so that a dead endpoint fails fast instead of retrying for
    minutes under botocore's defaults.
    """
    import boto3
    from botocore.config import Config

    config = Config(signature_version="s3v4", s3={"addressing_style": "path"})
    if timeout_s is not None:
        config = config.merge(
            Config(
                connect_timeout=timeout_s,
                read_timeout=timeout_s,
                retries={"total_max_attempts": 1, "mode": "standard"},
            )
        )
    # boto3's overloads cover every AWS service; only the s3 stubs are installed.
    client: S3Client = boto3.client(  # pyright: ignore[reportUnknownMemberType]
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=access_key_id,
        aws_secret_access_key=secret_access_key,
        region_name=region,
        config=config,
    )
    return client


def store_from_settings(settings: CoreSettings | None = None) -> ObjectStore:
    """The object store selected by ``RG_STORAGE_BACKEND``."""
    settings = settings or get_settings()
    if settings.storage_backend == "local":
        return LocalObjectStore(settings.storage_dir)
    client = make_s3_client(
        settings.s3_endpoint_url,
        settings.s3_access_key_id,
        settings.s3_secret_access_key.get_secret_value(),
        settings.s3_region,
    )
    store = S3ObjectStore(client, settings.s3_bucket)
    store.ensure_bucket()
    return store
