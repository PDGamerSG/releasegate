"""Errors from model calls. Callers turn them into ``unresolved`` values, never guesses."""

from __future__ import annotations


class ModelError(RuntimeError):
    """A model call failed or its response cannot be used."""


class CassetteMissingError(ModelError, LookupError):
    """Replay mode found no recording for a request."""
