from __future__ import annotations

import pytest

from releasegate_synth.documents.po_render import render_po
from releasegate_synth.pdfio import page_count, rasterize
from releasegate_synth.registry import World
from releasegate_synth.scans import (
    EXPECTED,
    SCAN_PRESETS,
    ScanKind,
    Severity,
    scan_pdf,
)

from .conftest import make_order, pdf_metadata, pdf_text


@pytest.fixture(scope="module")
def clean_pdf(world: World) -> bytes:
    return render_po(make_order(world))


def test_every_kind_has_three_severities() -> None:
    for kind in ScanKind:
        assert {s for k, s in SCAN_PRESETS if k is kind} == set(Severity)


def test_severity_makes_every_parameter_worse() -> None:
    for kind in ScanKind:
        mild, moderate, severe = (SCAN_PRESETS[(kind, s)] for s in Severity)
        assert mild.dpi > moderate.dpi > severe.dpi
        assert mild.noise_sigma < moderate.noise_sigma < severe.noise_sigma
        assert mild.blur_radius < moderate.blur_radius < severe.blur_radius
        assert mild.speckle < moderate.speckle < severe.speckle
        assert mild.skew_degrees < moderate.skew_degrees < severe.skew_degrees


def test_only_the_most_severe_level_expects_needs_human() -> None:
    assert EXPECTED == {
        Severity.MILD: "readable",
        Severity.MODERATE: "degraded",
        Severity.SEVERE: "needs_human",
    }


@pytest.mark.parametrize("kind", list(ScanKind))
@pytest.mark.parametrize("severity", list(Severity))
def test_scan_removes_the_text_layer_and_keeps_pages(
    clean_pdf: bytes, kind: ScanKind, severity: Severity
) -> None:
    scanned, label = scan_pdf(clean_pdf, kind, severity, seed=7)
    assert pdf_text(scanned).strip() == ""
    assert label.pages == page_count(clean_pdf)
    assert label.expected == EXPECTED[severity]
    assert label.synthetic
    assert "synthetic" in pdf_metadata(scanned)["keywords"]


def test_scans_are_deterministic_per_seed(clean_pdf: bytes) -> None:
    first, _ = scan_pdf(clean_pdf, ScanKind.FLATBED, Severity.MODERATE, seed=3)
    again, _ = scan_pdf(clean_pdf, ScanKind.FLATBED, Severity.MODERATE, seed=3)
    other, _ = scan_pdf(clean_pdf, ScanKind.FLATBED, Severity.MODERATE, seed=4)
    assert first == again
    assert first != other


def test_fax_pages_are_black_and_white(clean_pdf: bytes) -> None:
    scanned, _ = scan_pdf(clean_pdf, ScanKind.FAX, Severity.MILD, seed=1)
    page = rasterize(scanned, 100)[0]
    histogram = page.histogram()
    extremes = sum(histogram[:40]) + sum(histogram[-40:])
    assert extremes / sum(histogram) > 0.9


def test_severe_pages_are_visibly_noisier(clean_pdf: bytes) -> None:
    def blank_margin_spread(pdf: bytes) -> float:
        import numpy as np

        page = np.asarray(rasterize(pdf, 72)[0], dtype=np.float32)
        return float(page[: page.shape[0] // 12, : page.shape[1] // 12].std())

    mild, _ = scan_pdf(clean_pdf, ScanKind.FLATBED, Severity.MILD, seed=2)
    severe, _ = scan_pdf(clean_pdf, ScanKind.FLATBED, Severity.SEVERE, seed=2)
    assert blank_margin_spread(severe) > blank_margin_spread(mild) + 5
