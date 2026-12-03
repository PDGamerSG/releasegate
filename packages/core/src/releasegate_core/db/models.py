"""Every ORM model, imported in one place so Alembic sees the full metadata."""

from releasegate_core.db.base import Base

__all__ = ["Base"]
