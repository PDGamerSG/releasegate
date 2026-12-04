"""The release rules R1 to R10 (SPEC §6), one class per rule."""

from releasegate_rules.checks.r1_po import ControllingPoExecuted
from releasegate_rules.checks.r2_submittal import ControllingSubmittalIdentified

__all__ = [
    "ControllingPoExecuted",
    "ControllingSubmittalIdentified",
]
