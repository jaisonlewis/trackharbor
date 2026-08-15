"""Lease management and abandoned-job recovery.

Provides heartbeat updates and lease expiry recovery for the worker.
These functions ensure that crashed workers don't leave jobs permanently
stuck in 'running' state.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models.jobs import Job
from ..logging import get_logger

log = get_logger("trackharbor.worker.lease")


def update_heartbeat(session: Session, job_id: int, worker_id: str, lease_seconds: int) -> None:
    """Update the heartbeat and extend the lease for a running job.

    Only updates if the job is still owned by the given worker and still
    in 'running' state. This prevents a different worker from extending
    another's lease.
    """
    from sqlalchemy import update

    now = datetime.now(UTC)
    new_expiry = now + timedelta(seconds=lease_seconds)
    session.execute(
        update(Job)
        .where(Job.id == job_id, Job.worker_id == worker_id, Job.state == "running")
        .values(heartbeat_at=now, lease_expires_at=new_expiry)
    )
    session.commit()


def recover_abandoned_jobs(session: Session, worker_id: str, lease_seconds: int) -> int:
    """Reclaim jobs whose leases have expired.

    Resets expired 'running' jobs back to 'pending' so they can be
    reclaimed by any worker. Also marks jobs that have exceeded
    max_attempts as 'failed'.

    Returns the number of jobs recovered (reset to pending).
    """
    now = datetime.now(UTC)

    # Find running jobs with expired leases.
    expired = session.execute(
        select(Job).where(
            Job.state == "running",
            Job.lease_expires_at is not None,  # type: ignore[arg-type]
            Job.lease_expires_at < now,
        )
    ).scalars().all()

    recovered = 0
    for job in expired:
        if (job.attempts or 0) >= (job.max_attempts or 3):
            # Mark as permanently failed.
            job.state = "failed"
            job.error = f"job exceeded max_attempts ({job.max_attempts}) after lease expiry"
            job.finished_at = now
            log.warning(
                "worker.job_max_attempts_exceeded",
                job_id=job.id,
                kind=job.kind,
                attempts=job.attempts,
            )
        else:
            # Reset to pending for reclamation.
            job.state = "pending"
            job.worker_id = None
            job.lease_expires_at = None
            job.heartbeat_at = None
            recovered += 1
            log.info(
                "worker.job_reclaimed",
                job_id=job.id,
                kind=job.kind,
                attempts=job.attempts,
            )

    session.commit()
    return recovered
