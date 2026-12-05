"""The release rules R1 to R10 (SPEC §6), one class per rule."""

from releasegate_rules.checks.r1_po import ControllingPoExecuted
from releasegate_rules.checks.r2_submittal import ControllingSubmittalIdentified
from releasegate_rules.checks.r3_disposition import DispositionPermitsFabrication
from releasegate_rules.checks.r7_addenda import NoLaterAddenda

__all__ = [
    "ControllingPoExecuted",
    "ControllingSubmittalIdentified",
    "DispositionPermitsFabrication",
    "NoLaterAddenda",
]
