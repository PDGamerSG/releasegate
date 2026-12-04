"""Page images, rendered once per document hash, page and resolution.

OCR, the stamp reader and the evidence viewer all need page images. Rendering is the slow
part, so images are cached on disk under the document's sha256: the same bytes always
give the same file, and a re-upload under another name reuses it.
"""

from __future__ import annotations

from pathlib import Path

from releasegate_core.storage import sha256_hex
from releasegate_docai import pdf

DEFAULT_DPI = 200


class PageImageCache:
    def __init__(self, root: Path) -> None:
        self.root = root

    def path_for(self, sha256: str, page_number: int, dpi: int) -> Path:
        return self.root / sha256[:2] / f"{sha256}-p{page_number}-{dpi}dpi.png"

    def image(self, data: bytes, page_number: int, dpi: int = DEFAULT_DPI) -> bytes:
        """The PNG of one page, from the cache when it is there."""
        path = self.path_for(sha256_hex(data), page_number, dpi)
        if path.exists():
            return path.read_bytes()
        png = pdf.render_png(data, page_number, dpi)
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".part")
        partial.write_bytes(png)
        partial.replace(path)
        return png
