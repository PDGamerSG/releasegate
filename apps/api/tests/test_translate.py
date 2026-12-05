"""The /v1/translate routes: Sarvam requests, the value guard, errors and the 503 path."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from releasegate_api.app import create_app
from releasegate_api.sarvam import SarvamClient
from releasegate_api.translate import missing_values, protected_values

from .conftest import make_settings

REASON = "PO Rev 3 raised the main bus to 4000 A after Rev B was approved at 3200 A."
QUESTION = "Can you confirm SWGR-A under PO-ALPHA-1001 rev 3 by 16 Dec 2026?"
DEVANAGARI = str.maketrans("0123456789", "०१२३४५६७८९")

Handler = Callable[[httpx.Request], httpx.Response]


def keep_values(request: httpx.Request) -> httpx.Response:
    """A stand-in for Sarvam that prefixes the text and keeps every value."""
    body = json.loads(request.content)
    return httpx.Response(
        200, json={"request_id": "r-1", "translated_text": f"अनुवाद: {body['input']}"}
    )


def native_digits(request: httpx.Request) -> httpx.Response:
    """A stand-in that writes digits in Devanagari, as `numerals_format: native` would."""
    body = json.loads(request.content)
    return httpx.Response(200, json={"translated_text": body["input"].translate(DEVANAGARI)})


def app_with(tmp_path: Path, handler: Handler) -> TestClient:
    translator = SarvamClient("test-key", transport=httpx.MockTransport(handler))
    return TestClient(create_app(make_settings(tmp_path), translator=translator))


@pytest.fixture
def calls() -> list[httpx.Request]:
    return []


@pytest.fixture
def sarvam(tmp_path: Path, calls: list[httpx.Request]) -> Iterator[TestClient]:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return keep_values(request)

    with app_with(tmp_path, handler) as client:
        yield client


def body(*texts: tuple[str, str], target: str = "hi-IN") -> dict[str, object]:
    return {"target": target, "texts": [{"key": k, "text": t} for k, t in texts]}


# ---------------------------------------------------------------- the value guard


def test_protected_values_are_numbers_dates_and_tags() -> None:
    assert protected_values(REASON) == {"3": 1, "4000": 1, "3200": 1}
    assert set(protected_values(QUESTION)) == {"SWGR-A", "PO-ALPHA-1001", "3", "16", "2026"}


def test_a_translation_that_keeps_every_value_misses_nothing() -> None:
    assert missing_values(REASON, "पीओ रेव 3 ने 3200 A से 4000 A तक बस बढ़ाई।") == []


def test_native_digits_count_as_lost_values() -> None:
    assert missing_values(REASON, REASON.translate(DEVANAGARI)) == ["3", "4000", "3200"]


def test_a_changed_tag_or_a_dropped_repeat_is_caught() -> None:
    assert missing_values("SWGR-A and SWGR-B", "SWGR-A और SWGR B") == ["SWGR-B"]
    assert missing_values("3200 A, then 3200 A again", "3200 A") == ["3200"]


# ---------------------------------------------------------------- the routes


def test_translate_answers_503_without_a_key(client: TestClient) -> None:
    response = client.post("/v1/translate", json=body(("reason", REASON)))
    assert response.status_code == 503
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["type"].endswith("/translation-unavailable")
    assert client.get("/v1/translate/languages").status_code == 503


def test_an_empty_key_turns_translation_off(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, sarvam_api_key="  ")
    assert settings.sarvam_api_key is None
    with TestClient(create_app(settings)) as client:
        assert client.get("/v1/translate/languages").status_code == 503


def test_languages_lists_the_ten_targets(sarvam: TestClient) -> None:
    languages = sarvam.get("/v1/translate/languages").json()
    assert len(languages) == 10
    assert {"code": "hi-IN", "name": "Hindi", "native": "हिन्दी"} in languages
    assert all(lang["code"] != "en-IN" for lang in languages)


def test_translate_returns_each_text_beside_its_english(
    sarvam: TestClient, calls: list[httpx.Request]
) -> None:
    response = sarvam.post("/v1/translate", json=body(("reason", REASON), ("question", QUESTION)))
    assert response.status_code == 200
    result = response.json()
    assert result["machine_translation"] is True
    assert result["provider"] == "sarvam"
    assert result["model"] == "mayura:v1"
    assert (result["language"], result["native"]) == ("Hindi", "हिन्दी")
    assert "English text is the record" in result["notice"]
    reason, question = result["texts"]
    assert reason == {
        "key": "reason",
        "source": REASON,
        "text": f"अनुवाद: {REASON}",
        "intact": True,
        "missing": [],
    }
    assert question["key"] == "question"
    assert question["intact"] is True

    assert len(calls) == 2
    sent = json.loads(calls[0].content)
    assert calls[0].url.path == "/translate"
    assert calls[0].headers["api-subscription-key"] == "test-key"
    assert sent["source_language_code"] == "en-IN"
    assert sent["target_language_code"] == "hi-IN"
    assert sent["numerals_format"] == "international"
    assert sent["mode"] == "formal"


def test_translate_flags_a_text_that_lost_its_numbers(tmp_path: Path) -> None:
    with app_with(tmp_path, native_digits) as client:
        result = client.post("/v1/translate", json=body(("reason", REASON))).json()
    (reason,) = result["texts"]
    assert reason["intact"] is False
    assert reason["missing"] == ["3", "4000", "3200"]
    assert reason["source"] == REASON


def test_the_same_text_is_sent_to_sarvam_once(
    sarvam: TestClient, calls: list[httpx.Request]
) -> None:
    for _ in range(3):
        assert sarvam.post("/v1/translate", json=body(("reason", REASON))).status_code == 200
    assert len(calls) == 1
    sarvam.post("/v1/translate", json=body(("reason", REASON), target="ta-IN"))
    assert len(calls) == 2


@pytest.mark.parametrize(
    ("status", "answer", "problem"),
    [
        (429, 503, "translation-unavailable"),
        (500, 503, "translation-unavailable"),
        (403, 502, "translation-error"),
        (400, 502, "translation-error"),
    ],
)
def test_sarvam_errors_become_problems(
    tmp_path: Path, status: int, answer: int, problem: str
) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"error": {"message": "no", "code": "x"}})

    with app_with(tmp_path, handler) as client:
        response = client.post("/v1/translate", json=body(("reason", REASON)))
    assert response.status_code == answer
    assert response.json()["type"].endswith(f"/{problem}")


def test_an_unreachable_sarvam_is_503_and_no_text_is_logged(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    caplog.set_level(logging.DEBUG)
    with app_with(tmp_path, handler) as client:
        response = client.post("/v1/translate", json=body(("reason", REASON)))
    assert response.status_code == 503
    assert "4000" not in caplog.text
    assert "main bus" not in caplog.text


def test_an_unexpected_answer_shape_is_502(tmp_path: Path) -> None:
    with app_with(tmp_path, lambda _: httpx.Response(200, json={"text": "?"})) as client:
        response = client.post("/v1/translate", json=body(("reason", REASON)))
    assert response.status_code == 502


@pytest.mark.parametrize(
    "payload",
    [
        body(("reason", REASON), target="en-IN"),
        body(("reason", REASON), ("reason", QUESTION)),
        body(("reason", "x" * 1001)),
        body(("Reason", REASON)),
        {"target": "hi-IN", "texts": []},
    ],
    ids=["english-target", "duplicate-keys", "too-long", "bad-key", "no-texts"],
)
def test_invalid_requests_are_422(sarvam: TestClient, payload: dict[str, object]) -> None:
    response = sarvam.post("/v1/translate", json=payload)
    assert response.status_code == 422
    assert re.search("validation", response.json()["type"])
