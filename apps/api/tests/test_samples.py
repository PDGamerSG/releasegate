"""``GET /v1/samples``: the synthetic packages a visitor can load into the sandbox."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from releasegate_api.app import create_app

from .conftest import make_settings

ROOT = Path(__file__).resolve().parents[3]
SYNTHETIC = ROOT / "data" / "synthetic"


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    settings = make_settings(tmp_path, corpus_dir=SYNTHETIC, policies_dir=ROOT / "policies")
    return TestClient(create_app(settings))


def _swgr_a(client: TestClient) -> dict[str, object]:
    samples = client.get("/v1/samples").json()["samples"]
    return next(s for s in samples if (s["project_id"], s["package_id"]) == ("ALPHA", "SWGR-A"))


def test_the_list_names_every_file_of_a_package_and_its_project(client: TestClient) -> None:
    response = client.get("/v1/samples")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["synthetic_data"] is True
    sample = _swgr_a(client)
    files = sample["files"]
    assert isinstance(files, list)
    by_scope: dict[str, set[str]] = {"package": set(), "project": set()}
    for file in files:
        by_scope[file["scope"]].add(file["name"])
    assert by_scope["package"] == {p.name for p in (SYNTHETIC / "ALPHA" / "SWGR-A").iterdir()}
    assert by_scope["project"] == {p.name for p in (SYNTHETIC / "ALPHA" / "project").iterdir()}


def test_only_projects_with_a_policy_are_listed(client: TestClient, tmp_path: Path) -> None:
    listed = {s["project_id"] for s in client.get("/v1/samples").json()["samples"]}
    assert "ALPHA" in listed
    policies = tmp_path / "policies"
    policies.mkdir()
    settings = make_settings(tmp_path, corpus_dir=SYNTHETIC, policies_dir=policies)
    with TestClient(create_app(settings)) as bare:
        assert bare.get("/v1/samples").json()["samples"] == []


def test_every_listed_file_downloads_with_its_manifest_hash(client: TestClient) -> None:
    sample = _swgr_a(client)
    files = sample["files"]
    assert isinstance(files, list)
    for file in files:
        response = client.get(file["path"])
        assert response.status_code == 200, file["path"]
        assert hashlib.sha256(response.content).hexdigest() == file["sha256"]
        assert len(response.content) == file["bytes"]
        assert file["name"] in response.headers["content-disposition"]


@pytest.mark.parametrize(
    "path",
    [
        "/v1/samples/ALPHA/SWGR-A/not-on-file.pdf",
        "/v1/samples/ALPHA/SWGR-A/manifest.json",
        "/v1/samples/OMEGA/SWGR-A/PO-ALPHA-1001_rev0.pdf",
        "/v1/samples/ZETA/project/ZETA_schedule.xer",
    ],
)
def test_a_file_outside_the_listed_samples_is_not_served(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 404
    assert response.json()["type"].endswith("/sample-not-found")


def test_a_parent_folder_reaches_no_file(client: TestClient) -> None:
    assert client.get("/v1/samples/ALPHA/SWGR-A/..").status_code == 404
    assert client.get("/v1/samples/ALPHA/..%2Fmanifest.json/x").status_code == 404
    assert client.get("/v1/samples/ALPHA/SWGR-A/..%2F..%2Fmanifest.json").status_code == 404


def test_a_file_changed_since_the_manifest_is_not_served(tmp_path: Path) -> None:
    corpus = tmp_path / "corpus"
    package = corpus / "ALPHA" / "PKG-1"
    package.mkdir(parents=True)
    (package / "po.pdf").write_bytes(b"edited after the manifest was written")
    (corpus / "ALPHA" / "manifest.json").write_text(
        json.dumps(
            {
                "synthetic": True,
                "project": "ALPHA",
                "files": [{"path": "PKG-1/po.pdf", "sha256": "0" * 64, "bytes": 3}],
            }
        )
    )
    settings = make_settings(tmp_path, corpus_dir=corpus, policies_dir=ROOT / "policies")
    with TestClient(create_app(settings)) as client:
        assert client.get("/v1/samples").json()["samples"][0]["package_id"] == "PKG-1"
        response = client.get("/v1/samples/ALPHA/PKG-1/po.pdf")
    assert response.status_code == 404


def test_without_a_corpus_the_list_is_empty(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, corpus_dir=tmp_path / "missing")
    with TestClient(create_app(settings)) as client:
        body = client.get("/v1/samples").json()
    assert body == {"synthetic_data": True, "samples": []}


def test_a_loaded_sample_is_decided_by_the_same_assessment(client: TestClient) -> None:
    sample = _swgr_a(client)
    files = sample["files"]
    assert isinstance(files, list)
    uploads = [
        ("files", (f["name"], client.get(f["path"]).content, "application/octet-stream"))
        for f in files
        if "scanned" not in f["name"]
    ]
    response = client.post(
        "/v1/assess",
        data={"project_id": "ALPHA", "package_id": "SWGR-A", "as_of": "2026-12-07T03:30:00Z"},
        files=uploads,
    )
    assert response.status_code == 200, response.text
    assert response.json()["decision"] in {"ready", "ready_partial", "blocked", "needs_human"}
