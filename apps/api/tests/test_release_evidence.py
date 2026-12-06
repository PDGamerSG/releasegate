import hashlib
import json
from pathlib import Path

from fastapi.testclient import TestClient

from releasegate_api.app import create_app

from .conftest import make_settings
from .test_executive_brief import verdict

ROUTE = "/v1/release-evidence"


def test_packet_preserves_the_blocked_verdict_and_its_document(tmp_path: Path) -> None:
    source = verdict(7, "The approved <drawing> is stale.")
    with TestClient(create_app(make_settings(tmp_path, release_evidence_enabled=True))) as client:
        response = client.post(ROUTE, json={"verdict": source})
        assert response.status_code == 200
        packet = response.json()
        assert packet["verdict"] == source
        assert packet["superseded_by"] is None
        canonical = json.dumps(source, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        assert packet["verdict_sha256"] == hashlib.sha256(canonical.encode()).hexdigest()
        (document,) = packet["documents"]
        (reference,) = document["references"]
        assert document["doc_id"] == "po-alpha-1001-r3"
        assert reference["run_id"] == source["run_id"]
        assert reference["field"] == "R5"
        assert reference["evidence"]["quote"] == "4000 A"
        assert reference["evidence"]["page"] == 2

        printable = client.post(f"{ROUTE}/print", json={"verdict": source})
        assert printable.status_code == 200
        assert printable.headers["content-type"].startswith("text/html")
        assert "&lt;drawing&gt;" in printable.text
        assert "<drawing>" not in printable.text
        assert "Freshness unverified" in printable.text
        assert "4000 A" in printable.text
        assert "approved resubmittal" in printable.text


def test_later_verdict_must_match_package_and_time(tmp_path: Path) -> None:
    older = verdict(7, "Original result.")
    newer = verdict(8, "A new review result.")
    with TestClient(create_app(make_settings(tmp_path, release_evidence_enabled=True))) as client:
        response = client.post(ROUTE, json={"verdict": older, "newer_verdict": newer})
        assert response.status_code == 200
        assert response.json()["superseded_by"]["run_id"] == newer["run_id"]
        assert (
            client.post(ROUTE, json={"verdict": newer, "newer_verdict": older}).status_code == 422
        )
        newer["package_id"] = "SWGR-B"
        assert (
            client.post(ROUTE, json={"verdict": older, "newer_verdict": newer}).status_code == 422
        )


def test_packet_preview_is_opt_in(client: TestClient) -> None:
    assert client.post(ROUTE, json={"verdict": verdict(7, "Blocked.")}).status_code == 404


def test_same_document_id_with_different_hashes_is_not_merged(tmp_path: Path) -> None:
    source = verdict(7, "Two versions were found.")
    citations = source["findings"][0]["evidence"]
    other_hash = hashlib.sha256(b"another synthetic version").hexdigest()
    citations.append({**citations[0], "sha256": other_hash})
    with TestClient(create_app(make_settings(tmp_path, release_evidence_enabled=True))) as client:
        response = client.post(ROUTE, json={"verdict": source})
        assert response.status_code == 200
        assert {doc["sha256"] for doc in response.json()["documents"]} == {
            citations[0]["sha256"],
            other_hash,
        }
