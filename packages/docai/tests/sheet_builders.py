"""Small workbooks and CSV files built in tests, so each case shows exactly what it holds."""

from __future__ import annotations

import io
import zipfile
from collections.abc import Callable

from openpyxl import Workbook
from openpyxl.worksheet.worksheet import Worksheet


def xlsx(build: Callable[[Worksheet], None], *more: Callable[[Worksheet], None]) -> bytes:
    """A workbook whose first sheet is filled by ``build`` and later sheets by ``more``."""
    workbook = Workbook()
    first = workbook.active
    assert isinstance(first, Worksheet)
    first.title = "Sheet1"
    build(first)
    for number, fill in enumerate(more, start=2):
        fill(workbook.create_sheet(f"Sheet{number}"))
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def cache_formula_result(data: bytes, formula: str, result: str) -> bytes:
    """Store a calculated result for ``formula``, as Excel does when it saves.

    openpyxl writes formulas without results; Excel writes both. This edits the sheet XML
    so the workbook looks as if Excel had saved it.
    """
    source = zipfile.ZipFile(io.BytesIO(data))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            content = source.read(item.filename)
            if item.filename.startswith("xl/worksheets/"):
                text = content.decode("utf-8")
                old = f"<f>{formula}</f><v></v>"
                assert old in text, f"formula {formula} not found"
                content = text.replace(old, f"<f>{formula}</f><v>{result}</v>").encode()
            target.writestr(item, content)
    return buffer.getvalue()
