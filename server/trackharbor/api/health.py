"""Health probe endpoint (S0 acceptance: ``/health`` returns healthy)."""

from __future__ import annotations

from time import monotonic

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.engine import Engine

from .. import __version__
from ..db.session import get_session
from ..domain.schemas import HealthStatus, current_api_version
from .deps import get_engine_dependency

router = APIRouter(tags=["health"])

_PROCESS_START = monotonic()


def _check_database(engine: Engine) -> str:
    try:
        with get_session(engine) as session:
            session.execute(text("SELECT 1"))
        return "ok"
    except Exception:
        return "unavailable"


@router.get("/health", response_model=HealthStatus)
def health(engine: Engine = Depends(get_engine_dependency)) -> HealthStatus:
    """Return server health.

    ``status`` is ``healthy`` only when the database is reachable. The
    endpoint never raises; it reports ``unhealthy`` with a 200 so probes can
    inspect the body. (Set ``degraded`` when non-critical subsystems fail in
    later phases.)
    """
    db_state = _check_database(engine)
    status = "healthy" if db_state == "ok" else "unhealthy"
    return HealthStatus(
        status=status,
        version=__version__,
        api_version=current_api_version(),
        database=db_state,
        uptime_seconds=round(monotonic() - _PROCESS_START, 3),
    )
