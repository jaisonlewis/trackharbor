"""Shared FastAPI dependencies."""

from __future__ import annotations

from sqlalchemy.engine import Engine


def get_engine_dependency() -> Engine:
    """Return the process-wide SQLAlchemy engine.

    Imported lazily so test ``reset_app_engine()`` calls between app
    creations are honoured.
    """
    from ..app import get_app_engine

    return get_app_engine()
