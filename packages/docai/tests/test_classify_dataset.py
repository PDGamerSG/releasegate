"""The classifier on every synthetic document of the dev and calibration splits.

Generator labels give each file's true type. The held-out project is never read here
(AGENTS.md §3). The bar is RG-030's: no document is given a wrong type, 98% or more of the
documents with readable text are classified correctly, and documents with no readable
text come back ``unknown``. A scan the generator marks as too degraded to read
(``expected_reading`` other than ``readable``) may come back ``unknown`` even when OCR
finds some words in it: those words are noise, and ``unknown`` is the right answer.
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

import pytest

from releasegate_core.enums import DocType
from releasegate_docai.classify import Classifier, document_text

from .conftest import DATA, ROOT

PROJECTS = ("ALPHA", "BETA", "DELTA", "GAMMA", "EPSILON")
"""Dev and calibration splits only; ZETA is held out."""
TARGET = 0.98


def labelled(project: str) -> list[dict[str, Any]]:
    labels = json.loads((ROOT / "data" / "labels" / f"{project}.json").read_text(encoding="utf-8"))
    files: list[dict[str, Any]] = list(labels["project_documents"])
    for scenario in labels["scenarios"]:
        files.extend(scenario["documents"])
    return files


@pytest.mark.parametrize("project", PROJECTS)
def test_classifier_on_a_synthetic_project(project: str) -> None:
    classifier = Classifier()
    outcomes: Counter[str] = Counter()
    wrong: list[str] = []
    for label in labelled(project):
        path = DATA / label["path"]
        data = path.read_bytes()
        result = classifier.classify(path.name, data)
        readable = document_text(path.name, data).readable
        if result.doc_type.value == label["doc_type"]:
            outcomes["right"] += 1
        elif result.doc_type is DocType.UNKNOWN:
            legible = readable and label["expected_reading"] == "readable"
            outcomes["unknown_readable" if legible else "unknown_unreadable"] += 1
        else:
            wrong.append(f"{label['path']}: {label['doc_type']} classified {result.doc_type}")
    assert wrong == []
    readable_total = outcomes["right"] + outcomes["unknown_readable"]
    assert outcomes["right"] / readable_total >= TARGET, outcomes


def test_every_document_type_is_covered() -> None:
    types = {label["doc_type"] for project in PROJECTS for label in labelled(project)}
    expected = {t.value for t in DocType} - {"unknown", "rfi"}
    assert types == expected
