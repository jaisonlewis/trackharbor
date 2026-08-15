"""Enrichment models: metadata candidates, reviews, assertions, revisions, fingerprints, artwork, lyrics, releases."""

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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import Base, utcnow


class MetadataCandidate(Base):
    """A candidate metadata match from MusicBrainz/AcoustID/fingerprint.

    The matcher produces one or more candidates per audio file with a
    confidence score. The highest-confidence candidate above the auto-match
    threshold is auto-applied; others go to the review queue.
    """

    __tablename__ = "metadata_candidates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    audio_file_id: Mapped[int] = mapped_column(
        ForeignKey("audio_files.id", ondelete="CASCADE"), nullable=False
    )
    # Source of the match: "fingerprint", "musicbrainz", "existing_tags", "filename"
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    # Confidence score 0.0 to 1.0.
    confidence: Mapped[float] = mapped_column(nullable=False)
    # The proposed metadata as JSON: artist, album, title, track_number, year,
    # musicbrainz_recording_id, musicbrainz_release_id, etc.
    proposed_metadata: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    # Whether this candidate was auto-applied or sent to review.
    auto_applied: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        Index("ix_metadata_candidates_audio_file_id", "audio_file_id"),
        Index("ix_metadata_candidates_confidence", "confidence"),
    )


class MetadataReview(Base):
    """Review queue entry for ambiguous metadata matches.

    Plan S2 acceptance: ambiguous album requires review. The review queue
    holds candidates that didn't meet the auto-match threshold, awaiting
    user approval or rejection.
    """

    __tablename__ = "metadata_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    audio_file_id: Mapped[int] = mapped_column(
        ForeignKey("audio_files.id", ondelete="CASCADE"), nullable=False
    )
    # pending -> approved | rejected
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    # The candidate that was selected (if approved).
    selected_candidate_id: Mapped[int | None] = mapped_column(
        ForeignKey("metadata_candidates.id", ondelete="SET NULL"), nullable=True
    )
    # User note (optional).
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_metadata_reviews_state", "state"),
        Index("ix_metadata_reviews_audio_file_id", "audio_file_id"),
    )


class MetadataAssertion(Base):
    """A single-field metadata assertion with provenance (plan §6.3).

    Each assertion records: field, value, source(s), confidence,
    previous_value, and whether the user overrode it. Multiple assertions
    can exist for the same entity/field from different sources.
    """

    __tablename__ = "metadata_assertions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Entity type: "track", "album", "artist", "audio_file".
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    field: Mapped[str] = mapped_column(String(128), nullable=False)
    value: Mapped[Any] = mapped_column(JSON, nullable=False)
    # List of sources: ["MusicBrainz", "AcoustID", "directory_context"].
    sources: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    previous_value: Mapped[Any] = mapped_column(JSON, nullable=True)
    user_override: Mapped[bool] = mapped_column(default=False)
    # Whether this field is locked by the user (plan §6.4: per-field locks).
    locked: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        Index("ix_metadata_assertions_entity", "entity_type", "entity_id"),
        Index("ix_metadata_assertions_field", "field"),
    )


class MetadataRevision(Base):
    """A transactional metadata revision (plan §15.1).

    Records before/after state, actor, reason, and a reversible transaction
    ID. Enables undo of metadata corrections.
    """

    __tablename__ = "metadata_revisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    before: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    after: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    actor: Mapped[str] = mapped_column(String(255), nullable=False, default="system")
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Reversible transaction ID for grouping related changes.
    transaction_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reversed: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        Index("ix_metadata_revisions_entity", "entity_type", "entity_id"),
        Index("ix_metadata_revisions_transaction", "transaction_id"),
    )


class Fingerprint(Base):
    """An AcoustID/Chromaprint fingerprint for an audio file (plan §15.1).

    Stored separately from AudioFile so multiple fingerprints (different
    durations/versions) can coexist.
    """

    __tablename__ = "fingerprints"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    audio_file_id: Mapped[int] = mapped_column(
        ForeignKey("audio_files.id", ondelete="CASCADE"), nullable=False
    )
    # Chromaprint fingerprint version (usually 1 or 2).
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    # The raw fingerprint as a base64 string (from fpcalc).
    fingerprint: Mapped[str] = mapped_column(Text, nullable=False)
    # Duration in seconds as reported by fpcalc.
    duration: Mapped[float] = mapped_column(nullable=False)
    # AcoustID record ID if looked up.
    acoustid_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        Index("ix_fingerprints_audio_file_id", "audio_file_id"),
        Index("ix_fingerprints_acoustid_id", "acoustid_id"),
    )


class ArtworkAsset(Base):
    """A tracked artwork asset (plan §9.2, §15.1).

    Artwork files live on disk (cover.jpg, back.jpg, etc.) but are also
    indexed here with type, dimensions, source and provenance.
    """

    __tablename__ = "artwork_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    album_id: Mapped[int | None] = mapped_column(
        ForeignKey("albums.id", ondelete="CASCADE"), nullable=True
    )
    artist_id: Mapped[int | None] = mapped_column(
        ForeignKey("artists.id", ondelete="CASCADE"), nullable=True
    )
    # Type: "cover", "back", "disc", "artist", "booklet", "tray", "obi".
    artwork_type: Mapped[str] = mapped_column(String(64), nullable=False)
    # Path relative to music_root.
    relative_path: Mapped[str] = mapped_column(Text, nullable=False)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Source: "embedded", "cover_art_archive", "local", "manual_upload".
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="local")
    source_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    selected: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        Index("ix_artwork_assets_album_id", "album_id"),
        Index("ix_artwork_assets_artist_id", "artist_id"),
    )


class LyricsAsset(Base):
    """A tracked lyrics asset (plan §8.1, §15.1).

    Lyrics sidecars live on disk (.lyrics.json, .lrc) but are indexed here
    with format, language, sync granularity, provider and lock state.
    """

    __tablename__ = "lyrics_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    audio_file_id: Mapped[int] = mapped_column(
        ForeignKey("audio_files.id", ondelete="CASCADE"), nullable=False
    )
    # Format: "trackharbor_lyrics_json", "lrc", "lyricsfile_yaml".
    format: Mapped[str] = mapped_column(String(64), nullable=False)
    language: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # Granularity: "plain", "line", "word".
    granularity: Mapped[str] = mapped_column(String(16), nullable=False, default="plain")
    # Path relative to music_root.
    relative_path: Mapped[str] = mapped_column(Text, nullable=False)
    # Provider: "embedded", "lrclib", "local_file", "user_edit".
    provider: Mapped[str] = mapped_column(String(64), nullable=False, default="embedded")
    provider_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    user_locked: Mapped[bool] = mapped_column(default=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    __table_args__ = (
        Index("ix_lyrics_assets_audio_file_id", "audio_file_id"),
    )


class ReleaseGroup(Base):
    """A MusicBrainz release group (plan §5.2).

    Groups multiple editions/remasters of the same album. A 1985 CD, 1994
    remaster and 2011 deluxe edition share a release group but are distinct
    releases.
    """

    __tablename__ = "release_groups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    musicbrainz_id: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    artist_credit: Mapped[str | None] = mapped_column(String(512), nullable=True)
    primary_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    releases: Mapped[list[Release]] = relationship(
        back_populates="release_group", cascade="all, delete-orphan"
    )

    __table_args__ = (Index("ix_release_groups_mb_id", "musicbrainz_id"),)


class Release(Base):
    """A specific release/edition within a release group (plan §5.2).

    Distinguished by date, country, label, catalogue number and barcode.
    Links to an album for library browsing.
    """

    __tablename__ = "releases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    release_group_id: Mapped[int | None] = mapped_column(
        ForeignKey("release_groups.id", ondelete="SET NULL"), nullable=True
    )
    album_id: Mapped[int | None] = mapped_column(
        ForeignKey("albums.id", ondelete="SET NULL"), nullable=True
    )
    musicbrainz_id: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    country: Mapped[str | None] = mapped_column(String(64), nullable=True)
    label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    catalogue_number: Mapped[str | None] = mapped_column(String(255), nullable=True)
    barcode: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    packaging: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    release_group: Mapped[ReleaseGroup | None] = relationship(back_populates="releases")
    discs: Mapped[list[Disc]] = relationship(
        back_populates="release", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_releases_release_group_id", "release_group_id"),
        Index("ix_releases_album_id", "album_id"),
        Index("ix_releases_mb_id", "musicbrainz_id"),
    )


class Disc(Base):
    """A disc/medium within a multi-disc release (plan §5.2, §7.1).

    Stores disc number, title, and track count for the medium.
    """

    __tablename__ = "discs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    release_id: Mapped[int | None] = mapped_column(
        ForeignKey("releases.id", ondelete="SET NULL"), nullable=True
    )
    disc_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    track_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    release: Mapped[Release | None] = relationship(back_populates="discs")

    __table_args__ = (
        Index("ix_discs_release_id", "release_id"),
        UniqueConstraint("release_id", "disc_number", name="uq_discs_release_number"),
    )


class Recording(Base):
    """A MusicBrainz recording (logical audio performance, plan §15.1).

    Independent of any release: the same recording appears on multiple
    releases. ISRCs and duration are stored here.
    """

    __tablename__ = "recordings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    musicbrainz_id: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    isrc: Mapped[str | None] = mapped_column(String(32), nullable=True)
    canonical_title: Mapped[str] = mapped_column(String(512), nullable=False)
    artist_credit: Mapped[str | None] = mapped_column(String(512), nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        Index("ix_recordings_mb_id", "musicbrainz_id"),
        Index("ix_recordings_isrc", "isrc"),
    )
