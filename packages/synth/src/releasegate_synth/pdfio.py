"""PDF reading and writing through PyMuPDF, behind small typed functions.

PyMuPDF ships without complete type information, so the untyped calls are kept here and
the rest of the package sees plain types.
"""

# pyright: reportUnknownMemberType=false, reportUnknownArgumentType=false, reportUnknownVariableType=false

from __future__ import annotations

import io

import pymupdf
from PIL import Image


def page_count(pdf: bytes) -> int:
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        return int(doc.page_count)


def rasterize(pdf: bytes, dpi: int) -> list[Image.Image]:
    """Render every page of a PDF to a greyscale image."""
    images: list[Image.Image] = []
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        for page in doc:
            pixmap = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
            size = (int(pixmap.width), int(pixmap.height))
            images.append(Image.frombytes("L", size, bytes(pixmap.samples)))
    return images


def images_to_pdf(images: list[Image.Image], dpi: int, jpeg_quality: int = 85) -> bytes:
    """An image-only PDF, one page per image, with no text layer. Deterministic."""
    with pymupdf.open() as doc:
        for image in images:
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=jpeg_quality, optimize=False)
            page = doc.new_page(width=image.width * 72 / dpi, height=image.height * 72 / dpi)
            page.insert_image(page.rect, stream=buffer.getvalue())
        doc.set_metadata(
            {
                "title": "Scanned document",
                "subject": "Synthetic scanned document",
                "keywords": "synthetic, ReleaseGate, scan",
                "creator": "releasegate-synth",
                "producer": "releasegate-synth",
                "creationDate": "",
                "modDate": "",
            }
        )
        data: bytes = doc.tobytes(garbage=3, deflate=True, no_new_id=True)
        return data
