"""Engine and session helpers.

SQLite is the default (plan section 2.1). The engine is created from
``settings.database_url``. ``create_all`` is used only for tests and
first-boot fallback; production schema changes go through Alembic.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from ..config import Settings
from .base import Base


def make_engine(database_url: str | None = None, settings: Settings | None = None) -> Engine:
    """Create a SQLAlchemy engine.

    For SQLite we enable ``check_same_thread=False`` so the engine can be
    shared across the FastAPI threadpool/async boundary; FastAPI endpoints
    still serialize DB access through the session dependency.
    """
    if database_url is None:
        s = settings or _settings_or_load()
        database_url = s.database_url
    kwargs: dict[str, Any] = {"future": True}
    if database_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(database_url, **kwargs)


def _settings_or_load() -> Settings:
    from ..config import get_settings

    return get_settings()


def create_all(engine: Engine) -> None:
    """Create all tables from metadata (tests / first-boot fallback only)."""
    Base.metadata.create_all(engine)


@contextmanager
def get_session(engine: Engine) -> Iterator[Session]:
    """Context manager yielding a Session; commits on success, rolls back on error."""
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
