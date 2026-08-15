"""Job models: durable job table for workers."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base, utcnow


class Job(Base):
    """Durable job record (plan section 2.1: internal durable job table first).

    Used by ingest/rip/scan/transcode/analysis workers. State machine:
    pending -> running -> (completed | failed | cancelled | paused).

    Worker safety fields:
    - ``worker_id``: identity of the worker that claimed the job.
    - ``heartbeat_at``: last heartbeat timestamp from the worker.
    - ``lease_expires_at``: when the lease expires; expired jobs can be
      reclaimed by another worker (abandoned-job recovery).
    - ``attempts``: how many times the job has been claimed (for retry
      limiting and crash recovery diagnostics).
    - ``max_attempts``: maximum claim attempts before the job is marked
      failed permanently (default 3).
    """

    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    payload: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    result: Mapped[Any] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Worker safety fields (S12 hardening).
    worker_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)

    __table_args__ = (
        Index("ix_jobs_state_kind", "state", "kind"),
        Index("ix_jobs_lease_expires", "lease_expires_at"),
    )
