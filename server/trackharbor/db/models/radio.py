"""Radio models: track analysis, audio embeddings, radio stations, sessions, feedback."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base, utcnow


class TrackAnalysis(Base):
    """Acoustic + perceptual analysis for a track (S10).

    Stored *separately* from authoritative MusicBrainz tags: analysis never
    rewrites genre/style metadata automatically. Multiple model versions can
    coexist for the same track via the ``(track_id, model_version)`` unique
    constraint, so re-analysis with a newer model retains older results for
    comparison. User overrides are stored in ``override`` (JSON) and take
    precedence for downstream consumers (radio, search).
    """

    __tablename__ = "track_analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    track_id: Mapped[int] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False
    )
    audio_file_id: Mapped[int] = mapped_column(
        ForeignKey("audio_files.id", ondelete="CASCADE"), nullable=False
    )
    bpm: Mapped[float | None] = mapped_column(Float, nullable=True)
    key: Mapped[str | None] = mapped_column(String(16), nullable=True)
    loudness: Mapped[float | None] = mapped_column(Float, nullable=True)
    valence: Mapped[float | None] = mapped_column(Float, nullable=True)
    arousal: Mapped[float | None] = mapped_column(Float, nullable=True)
    danceability: Mapped[float | None] = mapped_column(Float, nullable=True)
    party_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    moods: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    styles: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    embedding: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    provenance: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    # User corrections layered on top of model output (preserved across
    # re-analysis with the same model version).
    override: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        UniqueConstraint("track_id", "model_version", name="uq_track_analyses_track_model"),
        Index("ix_track_analyses_track_id", "track_id"),
    )


class AudioEmbedding(Base):
    """An audio embedding vector for similarity search (plan §12.7).

    Stored separately from TrackAnalysis so multiple embedding models can
    coexist. The vector is stored as a JSON array of floats.
    """

    __tablename__ = "audio_embeddings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    track_id: Mapped[int] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False
    )
    # Provider/model: "clap_default", "essentia_v2", etc.
    provider: Mapped[str] = mapped_column(String(128), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    # Embedding vector as JSON array of floats.
    vector: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        UniqueConstraint("track_id", "provider", "model_version", name="uq_embeddings_track_model"),
        Index("ix_audio_embeddings_track_id", "track_id"),
    )


class RadioStation(Base):
    """A saved radio station (plan §12.5).

    Stations are saved *rules*, not static playlists. The natural-language
    query and structured rules are persisted for reuse.
    """

    __tablename__ = "radio_stations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    # Natural-language query: "sad music", "90s punk", etc.
    natural_language_query: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Structured rules (parsed query) as JSON.
    structured_rules: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    # Host scope: "this_host", "selected_hosts", "all_hosts".
    host_scope: Mapped[str] = mapped_column(String(32), nullable=False, default="this_host")
    # Diversity policy as JSON (anti-repeat windows, randomness, etc.).
    diversity_policy: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        Index("ix_radio_stations_user_id", "user_id"),
    )


class RadioSession(Base):
    """A persisted radio session (plan §12.4, §15.1).

    Sessions were previously in-memory only; this table persists them so
    they survive server restarts.
    """

    __tablename__ = "radio_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    station_id: Mapped[int | None] = mapped_column(
        ForeignKey("radio_stations.id", ondelete="SET NULL"), nullable=True
    )
    # Current queue as JSON (list of track IDs with scores/explanations).
    queue: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    # Recently played track IDs (for anti-repeat).
    recent_track_ids: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    __table_args__ = (Index("ix_radio_sessions_user_id", "user_id"),)


class RadioFeedback(Base):
    """Per-user radio feedback (plan §12.6, §15.1).

    Persists like/less-like-this/exclude feedback per user so radio
    personalisation survives restarts.
    """

    __tablename__ = "radio_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    track_id: Mapped[int | None] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"), nullable=True
    )
    artist_name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    style: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # Signal type: "like", "less_like_this", "exclude", "more_like_this".
    signal_type: Mapped[str] = mapped_column(String(32), nullable=False)
    weight: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        Index("ix_radio_feedback_user_id", "user_id"),
        Index("ix_radio_feedback_signal", "signal_type"),
    )
