"""SQLAlchemy declarative base and naming convention.

All TrackHarbor models inherit from :class:`Base`. Alembic autogenerate relies
on the explicit naming convention below to produce stable constraint names
across migrations.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def utcnow() -> datetime:
    """Return the current UTC datetime (shared by all models)."""
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Declarative base shared by all TrackHarbor models."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
