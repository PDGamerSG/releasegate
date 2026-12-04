from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image

from releasegate_core.storage import sha256_hex
from releasegate_docai import pdf
from releasegate_docai.images import PageImageCache

from .conftest import document

PO = "ALPHA/SWGR-A/PO-ALPHA-1001_rev0.pdf"


def test_a_page_is_rendered_once_and_then_read_from_the_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = PageImageCache(tmp_path)
    data = document(PO)
    first = cache.image(data, 1, dpi=72)
    path = cache.path_for(sha256_hex(data), 1, 72)
    assert path.read_bytes() == first
    with Image.open(io.BytesIO(first)) as image:
        assert image.format == "PNG"
        assert image.size == (612, 792)

    def fail(*_: object) -> bytes:
        raise AssertionError("rendered again")

    monkeypatch.setattr(pdf, "render_png", fail)
    assert cache.image(data, 1, dpi=72) == first


def test_images_are_keyed_by_content_page_and_resolution(tmp_path: Path) -> None:
    cache = PageImageCache(tmp_path)
    data = document(PO)
    cache.image(data, 1, dpi=72)
    cache.image(data, 1, dpi=100)
    digest = sha256_hex(data)
    assert sorted(p.name for p in tmp_path.rglob("*.png")) == [
        f"{digest}-p1-100dpi.png",
        f"{digest}-p1-72dpi.png",
    ]
    assert not list(tmp_path.rglob("*.part"))


def test_pages_outside_the_document_are_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="outside"):
        PageImageCache(tmp_path).image(document(PO), 99)
