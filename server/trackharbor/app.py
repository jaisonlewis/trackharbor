"""FastAPI application factory and process-wide engine management.

The engine is created lazily on first request and cached on ``app.state``.
For tests, call :func:`reset_app_engine` between tests to drop the cache.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.engine import Engine

from . import __version__
from .api.errors import register_error_handlers
from .api.router import router
from .config import Settings, get_settings
from .db.session import create_all, make_engine
from .logging import configure_logging, get_logger
from .middleware.audit import AuditLogMiddleware
from .middleware.rate_limit import RateLimitMiddleware

_APP_ENGINE: Engine | None = None


def get_app_engine() -> Engine:
    """Return the process-wide engine, creating it on first use."""
    global _APP_ENGINE
    if _APP_ENGINE is None:
        settings = get_settings()
        _APP_ENGINE = make_engine(settings=settings)
    return _APP_ENGINE


def reset_app_engine() -> None:
    """Drop the cached engine (tests)."""
    global _APP_ENGINE
    if _APP_ENGINE is not None:
        _APP_ENGINE.dispose()
    _APP_ENGINE = None


def _ensure_data_dir(settings: Settings) -> None:
    # SQLite path: ensure the parent directory exists so the engine can open it.
    if settings.database_url.startswith("sqlite:///"):
        db_path = settings.database_url.replace("sqlite:///", "", 1)
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application."""
    settings = settings or get_settings()
    configure_logging(settings)
    log = get_logger("trackharbor.app")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        _ensure_data_dir(settings)
        engine = make_engine(settings=settings)
        global _APP_ENGINE
        _APP_ENGINE = engine
        # First-boot fallback: create tables if Alembic has not run yet, so
        # ``docker compose up`` works without a manual migrate step. Alembic
        # remains the canonical migration path; this only seeds a fresh DB.
        create_all(engine)
        log.info("server.starting", version=__version__, env=settings.environment)
        # S11: Start the tunnel failover monitor.
        from .connectivity import get_failover_monitor
        failover = get_failover_monitor()
        failover.start()
        try:
            yield
        finally:
            failover.stop()
            engine.dispose()
            _APP_ENGINE = None
            log.info("server.stopped")

    app = FastAPI(
        title="TrackHarbor Server",
        version=__version__,
        description=(
            "Self-hosted music library server. The filesystem is authoritative; "
            "the database is an index and application state store."
        ),
        lifespan=lifespan,
        openapi_url="/api/openapi.json",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
    )

    register_error_handlers(app)

    # Rate limiting and audit logging (§16 security requirements).
    # In development the rate limiter is too aggressive for a single-user
    # session (300 req/min) and interferes with rapid page navigation and
    # React StrictMode double-firing. Enable it only in non-dev environments.
    if settings.environment != "development":
        app.add_middleware(RateLimitMiddleware)
    app.add_middleware(AuditLogMiddleware)

    # CORS: the web client and native clients may connect from a different
    # origin than the server (e.g. Vite dev server on :5173, web client on a
    # different host, or a remote TrackHarbor server). In development we allow
    # all origins; in production the deployment should sit behind a reverse
    # proxy or set TRACKHARBOR_CORS_ORIGINS.
    cors_origins = settings.cors_origins
    if cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    app.include_router(router)

    @app.get("/", tags=["root"])
    def root() -> dict[str, str]:
        return {
            "name": "TrackHarbor Server",
            "version": __version__,
            "docs": "/api/docs",
            "health": "/health",
        }

    return app


# Module-level app for ``uvicorn trackharbor.app:app``.
app = create_app()
