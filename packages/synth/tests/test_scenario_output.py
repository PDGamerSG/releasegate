from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from releasegate_synth.registry import World
from releasegate_synth.scenario.labels import SetLabels
from releasegate_synth.scenario.model import ScenarioError, load_project
from releasegate_synth.scenario.output import check_roots, main, write_set
from releasegate_synth.scenario.render import RenderedSet, render_project

SCENARIOS = Path(__file__).parent / "scenarios"


@pytest.fixture(scope="module")
def rendered(world: World) -> RenderedSet:
    return render_project(world, *load_project(SCENARIOS / "project.yaml"))


def test_documents_and_labels_land_in_separate_trees(rendered: RenderedSet, tmp_path: Path) -> None:
    written = write_set(rendered, tmp_path / "synthetic", tmp_path / "labels")
    assert written.documents == (tmp_path / "synthetic" / "ALPHA").resolve()
    assert written.labels == (tmp_path / "labels" / "ALPHA.json").resolve()
    on_disk = sorted(
        p.relative_to(written.documents).as_posix()
        for p in written.documents.rglob("*")
        if p.is_file()
    )
    expected = sorted(f.path.removeprefix("ALPHA/") for f in rendered.files)
    assert on_disk == sorted([*expected, "manifest.json"])
    assert not list((tmp_path / "labels").rglob("*.pdf"))


def test_manifest_lists_hashes_but_not_what_files_are(
    rendered: RenderedSet, tmp_path: Path
) -> None:
    written = write_set(rendered, tmp_path / "synthetic", tmp_path / "labels")
    manifest = json.loads(written.manifest.read_text(encoding="utf-8"))
    assert manifest["synthetic"] is True
    for entry in manifest["files"]:
        data = (written.documents / entry["path"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == entry["sha256"]
        assert set(entry) == {"path", "sha256", "bytes"}
    text = written.manifest.read_text(encoding="utf-8")
    for leak in ("doc_type", "purchase_order", "facts", "expected_reading", "cases"):
        assert leak not in text


def test_labels_file_round_trips(rendered: RenderedSet, tmp_path: Path) -> None:
    written = write_set(rendered, tmp_path / "synthetic", tmp_path / "labels")
    labels = SetLabels.model_validate_json(written.labels.read_text(encoding="utf-8"))
    assert labels == rendered.labels
    assert {s.package_tag for s in labels.scenarios} == {"SWGR-A", "XFMR-2"}
    assert len(labels.documents()) == len(rendered.files)


@pytest.mark.parametrize(
    ("documents", "labels"),
    [("data", "data/labels"), ("data/synthetic", "data"), ("same", "same")],
)
def test_overlapping_roots_are_refused(tmp_path: Path, documents: str, labels: str) -> None:
    with pytest.raises(ScenarioError, match="separate"):
        check_roots(tmp_path / documents, tmp_path / labels)


def test_rewrites_its_own_folder_but_not_a_foreign_one(
    rendered: RenderedSet, tmp_path: Path
) -> None:
    first = write_set(rendered, tmp_path / "synthetic", tmp_path / "labels")
    stray = first.documents / "stale.pdf"
    stray.write_bytes(b"old")
    write_set(rendered, tmp_path / "synthetic", tmp_path / "labels")
    assert not stray.exists()
    foreign = tmp_path / "other" / "ALPHA"
    foreign.mkdir(parents=True)
    (foreign / "notes.txt").write_text("keep me", encoding="utf-8")
    with pytest.raises(ScenarioError, match="not written by"):
        write_set(rendered, tmp_path / "other", tmp_path / "labels")
    assert (foreign / "notes.txt").exists()


def test_command_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        [
            str(SCENARIOS / "project.yaml"),
            "--documents",
            str(tmp_path / "docs"),
            "--labels",
            str(tmp_path / "labels"),
        ]
    )
    assert code == 0
    assert (tmp_path / "docs" / "ALPHA" / "manifest.json").exists()
    assert (tmp_path / "labels" / "ALPHA.json").exists()
    assert "ALPHA:" in capsys.readouterr().out
