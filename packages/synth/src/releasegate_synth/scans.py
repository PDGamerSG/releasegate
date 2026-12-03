"""Degraded scan variants of synthetic documents.

Real stamped submittals often arrive as scans, faxes or phone photos. This module turns a
rendered PDF into an image-only copy (a PDF for scans and faxes, a JPEG for phone photos),
with the text layer gone, at one of three severities:

* ``MILD``: a clean office scan. Expected to stay readable.
* ``MODERATE``: a tired scanner or a low-resolution fax. Readable with care.
* ``SEVERE``: so poor that no one should trust a value read from it. The generator label
  says the product is expected to answer ``needs_human`` with a rescan request (SPEC §18
  case 10).

Every step draws its randomness from one seeded generator, so the same input, variant and
seed always give the same bytes.
"""

from __future__ import annotations

import io
import random
from enum import IntEnum, StrEnum
from typing import Annotated, Literal

import numpy as np
from PIL import Image, ImageFilter, ImageOps
from pydantic import BaseModel, ConfigDict, Field

from releasegate_synth.pdfio import images_to_pdf, rasterize


class Severity(IntEnum):
    MILD = 1
    MODERATE = 2
    SEVERE = 3


class ScanKind(StrEnum):
    FLATBED = "flatbed"
    """Office scanner: resolution, skew, speckle, blur and JPEG compression."""
    FAX = "fax"
    """Black and white at fax resolution."""


ExpectedOutcome = Literal["readable", "degraded", "needs_human"]

EXPECTED: dict[Severity, ExpectedOutcome] = {
    Severity.MILD: "readable",
    Severity.MODERATE: "degraded",
    Severity.SEVERE: "needs_human",
}


class ScanParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    dpi: Annotated[int, Field(ge=50, le=600)]
    skew_degrees: Annotated[float, Field(ge=0, le=15)]
    """Maximum rotation; the actual angle and its sign are drawn from the seed."""
    noise_sigma: Annotated[float, Field(ge=0, le=80)]
    """Standard deviation of Gaussian noise, in grey levels."""
    speckle: Annotated[float, Field(ge=0, le=0.05)]
    """Fraction of pixels flipped to black or white."""
    blur_radius: Annotated[float, Field(ge=0, le=5)]
    jpeg_quality: Annotated[int, Field(ge=5, le=95)]
    threshold: Annotated[int, Field(ge=0, le=255)] | None = None
    """Binarize at this grey level (fax)."""


SCAN_PRESETS: dict[tuple[ScanKind, Severity], ScanParams] = {
    (ScanKind.FLATBED, Severity.MILD): ScanParams(
        dpi=200, skew_degrees=0.8, noise_sigma=4, speckle=0.0005, blur_radius=0.3, jpeg_quality=85
    ),
    (ScanKind.FLATBED, Severity.MODERATE): ScanParams(
        dpi=150, skew_degrees=2.5, noise_sigma=12, speckle=0.003, blur_radius=0.8, jpeg_quality=45
    ),
    (ScanKind.FLATBED, Severity.SEVERE): ScanParams(
        dpi=72, skew_degrees=6, noise_sigma=38, speckle=0.02, blur_radius=2.2, jpeg_quality=10
    ),
    (ScanKind.FAX, Severity.MILD): ScanParams(
        dpi=200,
        skew_degrees=0.5,
        noise_sigma=2,
        speckle=0.0008,
        blur_radius=0.2,
        jpeg_quality=90,
        threshold=150,
    ),
    (ScanKind.FAX, Severity.MODERATE): ScanParams(
        dpi=100,
        skew_degrees=1.5,
        noise_sigma=8,
        speckle=0.004,
        blur_radius=0.5,
        jpeg_quality=80,
        threshold=135,
    ),
    (ScanKind.FAX, Severity.SEVERE): ScanParams(
        dpi=60,
        skew_degrees=4,
        noise_sigma=30,
        speckle=0.03,
        blur_radius=1.4,
        jpeg_quality=60,
        threshold=110,
    ),
}


class ScanLabel(BaseModel):
    """Generator label for one degraded variant. Never visible to product code."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    synthetic: Literal[True] = True
    kind: str
    severity: Severity
    seed: int
    params: dict[str, float | int | None]
    expected: ExpectedOutcome
    pages: int


def _numpy_rng(rng: random.Random) -> np.random.Generator:
    return np.random.default_rng(rng.getrandbits(64))


def degrade(image: Image.Image, params: ScanParams, rng: random.Random) -> Image.Image:
    """Apply skew, blur, noise, speckle, thresholding and JPEG loss to one page image."""
    page = image.convert("L")
    angle = rng.uniform(-params.skew_degrees, params.skew_degrees)
    if angle:
        page = page.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=255)
    if params.blur_radius:
        page = page.filter(ImageFilter.GaussianBlur(params.blur_radius))
    pixels = np.asarray(page, dtype=np.float32)
    noise_rng = _numpy_rng(rng)
    if params.noise_sigma:
        pixels = pixels + noise_rng.normal(0, params.noise_sigma, pixels.shape)
    if params.speckle:
        flips = noise_rng.random(pixels.shape)
        pixels[flips < params.speckle / 2] = 0
        pixels[flips > 1 - params.speckle / 2] = 255
    page = Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8), mode="L")
    if params.threshold is not None:
        page = page.point(lambda value: 255 if value > params.threshold else 0)  # pyright: ignore[reportOperatorIssue, reportOptionalOperand]
    return _jpeg_round_trip(page, params.jpeg_quality)


def _jpeg_round_trip(image: Image.Image, quality: int) -> Image.Image:
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=quality, optimize=False)
    buffer.seek(0)
    with Image.open(buffer) as decoded:
        return ImageOps.grayscale(decoded.copy())


def scan_pdf(pdf: bytes, kind: ScanKind, severity: Severity, seed: int) -> tuple[bytes, ScanLabel]:
    """A degraded, image-only copy of ``pdf`` and the label describing it."""
    params = SCAN_PRESETS[(kind, severity)]
    rng = random.Random(f"{kind.value}:{severity.value}:{seed}")
    pages = [degrade(image, params, rng) for image in rasterize(pdf, params.dpi)]
    label = ScanLabel(
        kind=kind.value,
        severity=severity,
        seed=seed,
        params=params.model_dump(),
        expected=EXPECTED[severity],
        pages=len(pages),
    )
    return images_to_pdf(pages, params.dpi, params.jpeg_quality), label


# --- Phone photos -----------------------------------------------------------------------


class PhotoParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    dpi: Annotated[int, Field(ge=50, le=300)]
    keystone: Annotated[float, Field(ge=0, le=0.3)]
    """Largest corner displacement, as a fraction of the page size."""
    rotation_degrees: Annotated[float, Field(ge=0, le=20)]
    shading: Annotated[float, Field(ge=0, le=0.85)]
    """Brightness lost across the page from uneven light."""
    blur_radius: Annotated[float, Field(ge=0, le=5)]
    noise_sigma: Annotated[float, Field(ge=0, le=60)]
    jpeg_quality: Annotated[int, Field(ge=5, le=95)]


PHOTO_PRESETS: dict[Severity, PhotoParams] = {
    Severity.MILD: PhotoParams(
        dpi=170,
        keystone=0.03,
        rotation_degrees=2,
        shading=0.12,
        blur_radius=0.4,
        noise_sigma=3,
        jpeg_quality=85,
    ),
    Severity.MODERATE: PhotoParams(
        dpi=130,
        keystone=0.09,
        rotation_degrees=6,
        shading=0.35,
        blur_radius=1.0,
        noise_sigma=9,
        jpeg_quality=55,
    ),
    Severity.SEVERE: PhotoParams(
        dpi=80,
        keystone=0.2,
        rotation_degrees=14,
        shading=0.7,
        blur_radius=2.6,
        noise_sigma=24,
        jpeg_quality=18,
    ),
}

DESK = (96, 86, 74)


def _perspective_coefficients(
    output: list[tuple[float, float]], source: list[tuple[float, float]]
) -> tuple[float, ...]:
    """Coefficients for PIL's perspective transform, mapping output points to source points."""
    rows: list[list[float]] = []
    targets: list[float] = []
    for (x, y), (u, v) in zip(output, source, strict=True):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        targets.append(u)
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        targets.append(v)
    solution = np.linalg.solve(np.array(rows), np.array(targets))
    return tuple(float(value) for value in solution)


def _photo(page: Image.Image, params: PhotoParams, rng: random.Random) -> bytes:
    width, height = page.size
    margin_x, margin_y = int(width * 0.14), int(height * 0.1)
    canvas_size = (width + 2 * margin_x, height + 2 * margin_y)

    corners = [(0.0, 0.0), (float(width), 0.0), (float(width), float(height)), (0.0, float(height))]
    angle = np.deg2rad(rng.uniform(-params.rotation_degrees, params.rotation_degrees))
    cx, cy = canvas_size[0] / 2, canvas_size[1] / 2
    placed: list[tuple[float, float]] = []
    for x, y in corners:
        dx = x - width / 2 + rng.uniform(-params.keystone, params.keystone) * width
        dy = y - height / 2 + rng.uniform(-params.keystone, params.keystone) * height
        placed.append(
            (
                cx + dx * float(np.cos(angle)) - dy * float(np.sin(angle)),
                cy + dx * float(np.sin(angle)) + dy * float(np.cos(angle)),
            )
        )
    coefficients = _perspective_coefficients(placed, corners)
    rgb = page.convert("RGB")
    photo = rgb.transform(
        canvas_size,
        Image.Transform.PERSPECTIVE,
        coefficients,
        resample=Image.Resampling.BICUBIC,
        fillcolor=DESK,
    )

    pixels = np.asarray(photo, dtype=np.float32)
    direction = rng.uniform(0, 2 * np.pi)
    ys, xs = np.mgrid[0 : canvas_size[1], 0 : canvas_size[0]]
    ramp = xs * np.cos(direction) / canvas_size[0] + ys * np.sin(direction) / canvas_size[1]
    ramp = (ramp - ramp.min()) / max(float(ramp.max() - ramp.min()), 1e-6)
    light = 1 - params.shading * ramp
    pixels = pixels * light[..., None] * np.array([1.0, 0.97, 0.9], dtype=np.float32)
    if params.noise_sigma:
        pixels = pixels + _numpy_rng(rng).normal(0, params.noise_sigma, pixels.shape)
    photo = Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8), mode="RGB")
    if params.blur_radius:
        photo = photo.filter(ImageFilter.GaussianBlur(params.blur_radius))
    buffer = io.BytesIO()
    photo.save(buffer, format="JPEG", quality=params.jpeg_quality, optimize=False)
    return buffer.getvalue()


def photograph(
    pdf: bytes, severity: Severity, seed: int, page_index: int = 0
) -> tuple[bytes, ScanLabel]:
    """A phone photo (JPEG) of one page: perspective, uneven light, blur and noise."""
    params = PHOTO_PRESETS[severity]
    rng = random.Random(f"photo:{severity.value}:{seed}:{page_index}")
    page = rasterize(pdf, params.dpi, color=True)[page_index]
    label = ScanLabel(
        kind="photo",
        severity=severity,
        seed=seed,
        params=params.model_dump(),
        expected=EXPECTED[severity],
        pages=1,
    )
    return _photo(page, params, rng), label
