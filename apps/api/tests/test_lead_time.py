"""POST /v1/lead-time: ranges from the quotes in package records, a hand-off when there
are too few, a target quote compared with the others, and refused input as problems."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient

from releasegate_core.enums import ClockBasis, PackageType, WeekType
from releasegate_core.records import PackageRecords, Quote

from .schedule_inputs import AS_OF, g

ROUTE = "/v1/lead-time"
LEADS = [(30, 36), (34, 40), (38, 44), (40, 48), (44, 52)]


def records(number: int, low: int, high: int, *, project: str = "ALPHA") -> dict[str, Any]:
    tag = f"SWGR-{number:02d}"
    doc = f"quote-{project.lower()}-{number:02d}"
    quote = Quote(
        doc_id=doc,
        quote_number=g(f"Q-{number:02d}", doc, f"Quote Q-{number:02d}"),
        package_tag=g(tag, doc, tag),
        lead_time_min_weeks=g(Decimal(low), doc, f"{low}-{high} calendar weeks"),
        lead_time_max_weeks=g(Decimal(high), doc, f"{low}-{high} calendar weeks"),
        clock_basis=g(ClockBasis.FROM_RELEASE, doc, "after release to manufacture"),
        week_type=g(WeekType.CALENDAR, doc, "calendar weeks"),
    )
    package = PackageRecords(
        project_id=project,
        package_id=tag,
        package_type=PackageType.SWITCHGEAR,
        as_of=AS_OF,
        synthetic_data=True,
        quotes=[quote],
    )
    return package.model_dump(mode="json")


def body(packages: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    return {"records": packages, "as_of": AS_OF.isoformat(), **extra}


def history(count: int = 5) -> list[dict[str, Any]]:
    return [records(n, low, high) for n, (low, high) in enumerate(LEADS[:count], start=1)]


def test_five_quotes_give_a_cited_range(client: TestClient) -> None:
    response = client.post(ROUTE, json=body(history()))
    assert response.status_code == 200
    served = response.json()
    assert served["synthetic_data"] is True
    assert served["skipped"] == []
    assert served["comparison"] is None
    [found] = served["ranges"]
    assert found["status"] == "ok"
    assert (found["package_type"], found["clock_basis"], found["week_type"]) == (
        "switchgear",
        "from_release",
        "calendar",
    )
    assert [found[name]["weeks"] for name in ("shortest", "typical_low", "typical_high")] == [
        "30",
        "38",
        "44",
    ]
    assert found["plan_for"]["weeks"] == "52"
    assert found["plan_for"]["evidence"]["doc_id"] == "quote-alpha-05"
    assert found["plan_for"]["evidence"]["quote"] == "44-52 calendar weeks"
    assert found["sample_size"] == 5
    assert len(found["quotes"]) == 5
    assert 0 < found["confidence"] < 1


def test_too_few_quotes_give_a_hand_off_and_no_number(client: TestClient) -> None:
    served = client.post(ROUTE, json=body(history(3))).json()
    [found] = served["ranges"]
    assert found["status"] == "needs_human"
    assert found["plan_for"] is None
    assert found["handoff"]["role"] == "procurement_manager"
    assert len(found["quotes"]) == 3


def test_a_target_quote_is_compared_with_the_others(client: TestClient) -> None:
    target = {"project_id": "BETA", "package_id": "SWGR-09"}
    packages = [*history(), records(9, 20, 24, project="BETA")]
    served = client.post(ROUTE, json=body(packages, target=target)).json()
    [found] = served["ranges"]
    assert found["sample_size"] == 5
    comparison = served["comparison"]
    assert comparison["position"] == "shorter_than_history"
    assert (comparison["past_quotes"], comparison["past_quotes_longer"]) == (5, 5)
    assert comparison["handoff"]["role"] == "buyer"
    assert comparison["quoted"]["evidence"]


def test_a_target_that_was_not_sent_is_an_input_problem(client: TestClient) -> None:
    target = {"project_id": "ALPHA", "package_id": "SWGR-77"}
    response = client.post(ROUTE, json=body(history(), target=target))
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    problem = response.json()
    assert problem["type"].endswith("/lead-time-input")
    assert "not among the records" in problem["detail"]


def test_no_records_is_a_validation_problem(client: TestClient) -> None:
    response = client.post(ROUTE, json=body([]))
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
