"""One table of extraction-method factors, in two packages.

``releasegate_schedule`` does not depend on ``releasegate_rules``, so the lead-time
ranges keep their own copy of the factors that readiness confidence uses. This test
fails when the two drift apart.
"""

from __future__ import annotations

from releasegate_core.enums import ExtractionMethod
from releasegate_rules import confidence as readiness
from releasegate_schedule import lead_time


def test_lead_time_ranges_use_the_readiness_method_factors() -> None:
    assert lead_time.METHOD_FACTOR == readiness.METHOD_FACTOR
    assert lead_time.UNKNOWN_METHOD_FACTOR == readiness.UNKNOWN_METHOD_FACTOR
    assert set(lead_time.METHOD_FACTOR) == set(ExtractionMethod)
