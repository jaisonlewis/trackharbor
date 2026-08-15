"""Ripping models: CD ripping jobs."""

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


class RipJob(Base):
    """A CD ripping job record (plan section S5).

    State machine:
        pending -> ripping -> encoding -> done
                              |-> error (retryable)
                              |-> paused (resumable)

    ``checksums`` maps a track key (e.g. ``"01"``) to a SHA-256 digest of
    the ripped FLAC file. ``output_path`` is the directory cyanrip wrote
    to; ``cue_path`` and ``log_path`` are stored alongside the audio.
    """

    __tablename__ = "rip_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    device: Mapped[str] = mapped_column(String(255), nullable=False)
    disc_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    musicbrainz_release_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # pending | ripping | encoding | done | error | paused
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    output_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    # JSON: {track_key: sha256_hex}
    checksums: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    # JSON: AccurateRip results and other metadata.
    accuraterip: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    __table_args__ = (Index("ix_rip_jobs_state", "state"),)
