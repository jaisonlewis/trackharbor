"""Job status endpoint (P0: model only, no real jobs yet).

The durable job table exists (S0 ``jobs`` table) but workers arrive in
later phases. P0 only publishes the event/job-status *model* so clients
can decode responses once workers ship.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.engine import Engine

from ..db.session import get_session
from ..domain.schemas import JobState
from .deps import get_engine_dependency

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])


@router.get("", response_model=list[JobState])
def list_jobs(
    limit: int = Query(default=50, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    engine: Engine = Depends(get_engine_dependency),
) -> list[JobState]:
    """List jobs, newest first, with optional limit/offset pagination."""
    from sqlalchemy import select

    from ..db.models.jobs import Job as JobRow

    with get_session(engine) as session:
        rows = session.scalars(
            select(JobRow)
            .order_by(JobRow.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
        return [
            JobState(
                job_id=row.id,
                kind=row.kind,
                state=row.state,
                created_at=row.created_at.isoformat(),
                started_at=row.started_at.isoformat() if row.started_at else None,
                finished_at=row.finished_at.isoformat() if row.finished_at else None,
                error=row.error,
                result=row.result,
            )
            for row in rows
        ]


@router.get("/{job_id}", response_model=JobState)
def get_job(job_id: int, engine: Engine = Depends(get_engine_dependency)) -> JobState:
    """Return the current state of a job.

    P0 returns 404 for any id; real jobs are produced by ingest/rip/scan
    workers in later phases. The response shape is fixed here so clients
    can implement decoding now.
    """
    from ..db.models.jobs import Job as JobRow

    with get_session(engine) as session:
        row = session.get(JobRow, job_id)
        if row is None:
            raise HTTPException(status_code=404, detail=f"job {job_id} not found")
        return JobState(
            job_id=row.id,
            kind=row.kind,
            state=row.state,
            created_at=row.created_at.isoformat(),
            started_at=row.started_at.isoformat() if row.started_at else None,
            finished_at=row.finished_at.isoformat() if row.finished_at else None,
            error=row.error,
            result=row.result,
        )
