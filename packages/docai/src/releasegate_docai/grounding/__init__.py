"""The grounding guard: an extracted value is kept only if the document prints it.

See :mod:`releasegate_docai.grounding.guard` for the guard and
:mod:`releasegate_docai.grounding.tokens` for the comparison rules.
"""

from releasegate_docai.grounding.guard import (
    NOT_GROUNDED,
    GroundingReport,
    SourcePages,
    ground,
    ground_text,
    is_grounded_in,
)
from releasegate_docai.grounding.match import SpanMatch, find_in_text, find_spans
from releasegate_docai.grounding.tokens import Token, comparable, tokenize

__all__ = [
    "NOT_GROUNDED",
    "GroundingReport",
    "SourcePages",
    "SpanMatch",
    "Token",
    "comparable",
    "find_in_text",
    "find_spans",
    "ground",
    "ground_text",
    "is_grounded_in",
    "tokenize",
]
