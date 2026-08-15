"""Database-specific job claiming strategies.

Provides atomic job claiming that adapts to the database backend:
    - PostgreSQL: ``SELECT ... FOR UPDATE SKIP LOCKED``
    - SQLite: conditional ``UPDATE ... WHERE state='pending'``

The runner uses these functions to claim jobs safely without importing
feature-specific logic.
"""

from __future__ import annotations

import os
import socket
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from ..db.models.jobs import Job


def generate_worker_id() -> str:
    """Generate a unique worker ID."""
    return f"{socket.gethostname()}-{os.getpid()}-{int(time.time() * 1000)}"


def is_sqlite(engine: Engine) -> bool:
    """Check if the engine is connected to a SQLite database."""
    return engine.url.get_backend_name() == "sqlite"


def is_postgresql(engine: Engine) -> bool:
    """Check if the engine is connected to a PostgreSQL database."""
    backend = engine.url.get_backend_name()
    return backend in ("postgresql", "postgresql+psycopg", "postgresql+psycopg2", "postgresql+asyncpg")


def claim_next_job(
    session: Session,
    kinds: list[str] | None,
    worker_id: str,
    lease_seconds: int,
    engine: Engine,
) -> Job | None:
    """Atomically claim the next pending job.

    Uses database-specific strategies:
        - PostgreSQL: ``SELECT ... FOR UPDATE SKIP LOCKED`` for safe
          concurrent claiming across multiple workers.
        - SQLite: conditional ``UPDATE ... WHERE state='pending'`` which
          is atomic within a single transaction. Safe for single-worker
          deployments. Multi-worker SQLite is not recommended.
    """
    now = datetime.now(UTC)
    lease_expiry = now + timedelta(seconds=lease_seconds)

    if is_postgresql(engine):
        # PostgreSQL: use FOR UPDATE SKIP LOCKED for concurrent safety.
        query = (
            select(Job)
            .where(Job.state == "pending")
            .order_by(Job.created_at.asc())
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if kinds:
            query = query.where(Job.kind.in_(kinds))

        job = session.execute(query).scalars().first()
        if job is None:
            return None

        job.state = "running"
        job.worker_id = worker_id
        job.started_at = now
        job.heartbeat_at = now
        job.lease_expires_at = lease_expiry
        job.attempts = (job.attempts or 0) + 1
        session.commit()
        return job

    # SQLite (and other DBs): use a conditional UPDATE for atomicity.
    # SELECT a candidate, then UPDATE only if state is still 'pending'.
    query = select(Job).where(Job.state == "pending").order_by(Job.created_at.asc()).limit(1)
    if kinds:
        query = query.where(Job.kind.in_(kinds))

    job = session.execute(query).scalars().first()
    if job is None:
        return None

    # Atomic conditional update: only claim if still pending.
    # For SQLite, this is safe within a single transaction with BEGIN IMMEDIATE.
    # We check the result by re-querying rather than relying on rowcount
    # (which is not reliably supported on all SQLAlchemy backends).
    job_id = job.id
    current_attempts = job.attempts or 0

    session.execute(
        update(Job)
        .where(Job.id == job_id, Job.state == "pending")
        .values(
            state="running",
            worker_id=worker_id,
            started_at=now,
            heartbeat_at=now,
            lease_expires_at=lease_expiry,
            attempts=current_attempts + 1,
        )
    )
    session.commit()

    # Re-fetch to verify the claim succeeded.
    session.expire_all()
    claimed = session.get(Job, job_id)
    if claimed is None or claimed.state != "running" or claimed.worker_id != worker_id:
        # Another worker claimed it — return None to retry.
        return None
    return claimed
