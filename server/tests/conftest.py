"""Pytest fixtures.

Each test gets a fresh in-memory SQLite database and a FastAPI app wired to
it. The lifespan creates the tables via ``Base.metadata.create_all`` so no
Alembic migration step is needed for unit tests.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine

from trackharbor.app import create_app, reset_app_engine
from trackharbor.config import Settings, reset_settings
from trackharbor.db.session import create_all, make_engine

PROTOCOLS_DIR = Path(__file__).resolve().parents[2] / "protocols"
OPENAPI_PATH = PROTOCOLS_DIR / "trackharbor-openapi.yaml"
EXAMPLES_DIR = PROTOCOLS_DIR / "examples"


@pytest.fixture
def tmp_db_url(tmp_path: Path) -> str:
    db_file = tmp_path / "test.db"
    return f"sqlite:///{db_file.as_posix()}"


@pytest.fixture
def settings(tmp_db_url: str) -> Settings:
    """Fresh settings pointing at a per-test SQLite file."""
    reset_settings()
    reset_app_engine()
    return Settings(
        environment="test",
        database_url=tmp_db_url,
        log_level="WARNING",
        log_json=False,
    )


@pytest.fixture
def app(settings: Settings):
    """FastAPI app bound to the test settings."""
    application = create_app(settings=settings)
    return application


@pytest.fixture
def client(app) -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


@pytest.fixture
def engine(settings: Settings) -> Iterator[Engine]:
    """A bare engine + schema, for direct DB tests that bypass the app."""
    eng = make_engine(settings=settings)
    create_all(eng)
    try:
        yield eng
    finally:
        eng.dispose()


@pytest.fixture(scope="session")
def openapi_path() -> Path:
    return OPENAPI_PATH


@pytest.fixture(scope="session")
def examples_dir() -> Path:
    return EXAMPLES_DIR
