"""The web app's snapshot of one engine run (``python -m releasegate_worker web-export``).

The web preview shows what the engine returned for a project, so this module turns a
:class:`~releasegate_worker.batch.ProjectRun` into one JSON document the app imports, and
renders the cited pages of every cited PDF for the evidence viewer:

- each package's readiness, configuration and window envelopes, exactly as returned,
  except that the readiness ``result`` keeps only the decision, the input hash and the
  policy source (the proof trace repeats the findings and is served by the API);
- the priority envelope's ranked rows;
- an index of every document a finding cites: a PDF's page size, page count and the
  rendered image of each cited page; an email's headers and its new and quoted text; a
  spreadsheet's header and rows.

Document ids stay the engine's own, so a citation in the app names the same document as
the API and the MCP server. Nothing is read from ``data/answer_keys``, ``data/labels``
or ``eval``.
"""

from __future__ import annotations

import csv
import io
import re
from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

import openpyxl
import pymupdf

from releasegate_docai.mail import parse_mail
from releasegate_worker.batch import ProjectRun

IMAGE_SCALE = 2.0
"""Rendered pages are twice their size in PDF points, enough to read a stamp."""

SHEET_ROWS = 200
"""At most this many rows of a cited spreadsheet are kept."""

_KEEP_READINESS = ("decision", "input_hash", "policy_source")


def _citations(value: Any) -> Iterable[dict[str, Any]]:
    """Every document citation inside a JSON value."""
    if isinstance(value, dict):
        if value.get("kind") == "document" and value.get("doc_id"):
            yield value
        for child in value.values():
            yield from _citations(child)
    elif isinstance(value, list):
        for child in value:
            yield from _citations(child)


def _files(project_dir: Path) -> dict[str, Path]:
    """Every file of the project folder by name; a name used twice keeps the first."""
    found: dict[str, Path] = {}
    for path in sorted(project_dir.rglob("*")):
        if path.is_file() and not path.name.startswith("."):
            found.setdefault(path.name, path)
    return found


def _title(file_name: str, doc_type: str | None) -> str:
    kind = (doc_type or "document").replace("_", " ")
    return f"{kind[:1].upper()}{kind[1:]}, {file_name}"


def _pdf(
    doc: dict[str, Any], path: Path, pages: set[int], image_dir: Path, url_prefix: str
) -> dict[str, Any]:
    images: dict[str, str] = {}
    with pymupdf.open(path) as pdf:
        first = pdf[0].rect
        for number in sorted(n for n in pages | {1} if 1 <= n <= pdf.page_count):
            name = f"{doc['doc_id']}-p{number}.png"
            pixmap = pdf[number - 1].get_pixmap(matrix=pymupdf.Matrix(IMAGE_SCALE, IMAGE_SCALE))
            pixmap.save(image_dir / name)
            images[str(number)] = f"{url_prefix}/{name}"
        return {
            **doc,
            "kind": "pdf",
            "width": round(first.width, 2),
            "height": round(first.height, 2),
            "page_count": pdf.page_count,
            "images": images,
        }


def _paragraphs(text: str) -> list[str]:
    return [" ".join(p.split()) for p in re.split(r"\n\s*\n", text) if p.strip()]


_ATTRIBUTION = re.compile(r"^\s*On .+ wrote:\s*$")


def _unquoted(text: str) -> str:
    """Quoted text without its ``>`` marks and "On ... wrote:" lines."""
    lines = [ln for ln in text.splitlines() if not _ATTRIBUTION.match(ln)]
    return "\n".join(re.sub(r"^\s*(?:>\s?)+", "", ln) for ln in lines)


def _email(doc: dict[str, Any], path: Path) -> dict[str, Any]:
    message = parse_mail(path.read_bytes(), file_name=path.name, doc_id=doc["doc_id"])
    body = message.body

    def who(address: Any) -> str:
        return address.name or address.address

    covered = sorted(body.new_spans)
    quoted: list[str] = []
    cursor = 0
    for start, end in covered:
        quoted.extend(_paragraphs(_unquoted(body.text[cursor:start])))
        cursor = end
    quoted.extend(_paragraphs(_unquoted(body.text[cursor:])))
    result: dict[str, Any] = {
        **doc,
        "kind": "email",
        "from": who(message.sender) if message.sender else "",
        "to": ", ".join(who(a) for a in message.to),
        "date": message.sent.strftime("%Y-%m-%d %H:%M %z") if message.sent else "",
        "subject": message.subject or "",
        "body": _paragraphs(body.new_text),
        "quoted": quoted,
    }
    if message.cc:
        result["cc"] = ", ".join(who(a) for a in message.cc)
    return result


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == time(0) else value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value).strip()


def _cells(values: Iterable[Any]) -> list[str]:
    return [_cell(v) for v in values]


def _sheet(doc: dict[str, Any], path: Path, sheet: str | None, rows: set[int]) -> dict[str, Any]:
    if path.suffix.lower() == ".csv":
        table = list(csv.reader(io.StringIO(path.read_text(encoding="utf-8-sig"))))
        name = sheet or path.stem
    else:
        book = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            ws = book[sheet] if sheet and sheet in book.sheetnames else book.worksheets[0]
            name = ws.title
            table = [_cells(r) for r in ws.iter_rows(values_only=True)]
        finally:
            book.close()
    numbered = [(i + 1, _cells(r)) for i, r in enumerate(table) if any(_cells(r))]
    first_cited = min(rows) if rows else (numbered[0][0] + 1 if numbered else 1)
    width = max((sum(1 for c in r if c) for _, r in numbered), default=0)
    before = [
        (n, r) for n, r in numbered if n < first_cited and sum(1 for c in r if c) * 2 >= width
    ]
    header_row, header = before[-1] if before else (0, [])
    body = [{"row": n, "cells": r} for n, r in numbered if n > header_row][:SHEET_ROWS]
    return {**doc, "kind": "sheet", "sheet": name, "header": header, "rows": body}


def web_snapshot(
    run: ProjectRun,
    project_dir: Path | str,
    image_dir: Path | str,
    *,
    url_prefix: str = "/evidence",
) -> dict[str, Any]:
    """The JSON the web app imports, with cited pages rendered into ``image_dir``."""
    root = Path(project_dir)
    images = Path(image_dir)
    images.mkdir(parents=True, exist_ok=True)
    packages: list[dict[str, Any]] = []
    for package in run.packages:
        readiness = package.readiness.model_dump(mode="json", by_alias=True)
        result = readiness.get("result") or {}
        readiness["result"] = {k: result[k] for k in _KEEP_READINESS if k in result}
        configuration = package.configuration.model_dump(mode="json", by_alias=True)
        packages.append(
            {
                "package_id": package.package_id,
                "package_type": package.package_type,
                "readiness": readiness,
                "configuration": configuration,
                "window": (
                    package.window.model_dump(mode="json", by_alias=True)
                    if package.window is not None
                    else None
                ),
                "window_error": package.window_error,
            }
        )
    priority = run.priority.model_dump(mode="json", by_alias=True) if run.priority else None

    pages: dict[str, set[int]] = defaultdict(set)
    rows: dict[str, set[int]] = defaultdict(set)
    sheets: dict[str, str | None] = {}
    for citation in _citations([packages, priority]):
        doc_id = citation["doc_id"]
        if isinstance(citation.get("page"), int):
            pages[doc_id].add(citation["page"])
        if isinstance(citation.get("row"), int):
            rows[doc_id].add(citation["row"])
            sheets.setdefault(doc_id, citation.get("sheet"))
        pages.setdefault(doc_id, set())

    reports = {f.doc_id: f for package in run.packages for f in package.files}
    on_disk = _files(root)
    documents: list[dict[str, Any]] = []
    for doc_id in sorted(pages):
        report = reports.get(doc_id)
        path = on_disk.get(report.file_name) if report is not None else None
        if report is None or path is None:
            continue
        doc_type = report.doc_type.value
        base = {
            "doc_id": doc_id,
            "file": report.file_name,
            "title": _title(report.file_name, doc_type),
            "sha256": report.sha256,
            "doc_type": doc_type,
        }
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            documents.append(_pdf(base, path, pages[doc_id], images, url_prefix))
        elif suffix in {".eml", ".msg"}:
            documents.append(_email(base, path))
        elif suffix in {".xlsx", ".xlsm", ".csv"}:
            documents.append(_sheet(base, path, sheets.get(doc_id), rows[doc_id]))

    return {
        "synthetic_data": run.synthetic_data,
        "project_id": run.project_id,
        "as_of": run.as_of.isoformat(),
        "policy_source": run.policy_source,
        "packages": packages,
        "priority": priority,
        "documents": documents,
    }


__all__ = ["IMAGE_SCALE", "web_snapshot"]
