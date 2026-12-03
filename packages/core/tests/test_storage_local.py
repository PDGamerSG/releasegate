import hashlib
from pathlib import Path

import pytest

from releasegate_core.ids import content_id
from releasegate_core.settings import CoreSettings
from releasegate_core.storage import (
    LocalObjectStore,
    ObjectNotFoundError,
    store_from_settings,
)

PO = b"%PDF-1.7 synthetic purchase order PO-ALPHA-SWGR-A rev 3"


def test_put_returns_content_address(tmp_path: Path) -> None:
    store = LocalObjectStore(tmp_path)
    stored = store.put(PO)
    digest = hashlib.sha256(PO).hexdigest()
    assert stored.sha256 == digest
    assert stored.doc_id == content_id(digest)
    assert stored.size_bytes == len(PO)
    assert stored.created is True
    assert store.exists(digest)
    assert store.get(digest) == PO


def test_same_bytes_twice_store_one_object(tmp_path: Path) -> None:
    store = LocalObjectStore(tmp_path)
    first = store.put(PO)
    second = store.put(bytes(PO))
    assert second.doc_id == first.doc_id
    assert second.created is False
    assert len([p for p in tmp_path.rglob("*") if p.is_file()]) == 1


def test_different_bytes_get_different_ids(tmp_path: Path) -> None:
    store = LocalObjectStore(tmp_path)
    assert store.put(PO).doc_id != store.put(PO + b" ").doc_id


def test_missing_object_raises(tmp_path: Path) -> None:
    with pytest.raises(ObjectNotFoundError):
        LocalObjectStore(tmp_path).get("0" * 64)


def test_corrupted_object_is_detected(tmp_path: Path) -> None:
    store = LocalObjectStore(tmp_path)
    stored = store.put(PO)
    path = next(p for p in tmp_path.rglob("*") if p.is_file())
    path.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="corrupt"):
        store.get(stored.sha256)


def test_no_temporary_files_are_left(tmp_path: Path) -> None:
    LocalObjectStore(tmp_path).put(PO)
    assert not list(tmp_path.rglob(".upload-*"))


def test_settings_select_local_backend(tmp_path: Path) -> None:
    store = store_from_settings(CoreSettings(storage_backend="local", storage_dir=tmp_path))
    assert isinstance(store, LocalObjectStore)
    assert store.uri_for("a" * 64).startswith("file://")
