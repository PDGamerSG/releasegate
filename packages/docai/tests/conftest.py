from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data" / "synthetic"


def document(path: str) -> bytes:
    """A committed synthetic document, by path relative to ``data/synthetic``."""
    return (DATA / path).read_bytes()
