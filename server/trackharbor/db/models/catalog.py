"""Catalog models: artists, albums, tracks, audio files, scans, imports, libraries, tag snapshots."""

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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import Base, utcnow


class Artist(Base):
    """A canonical artist entry.

    The filesystem is authoritative: this row is an index of what was found
    during scanning. ``musicbrainz_id`` is populated in S2.
    """

    __tablename__ = "artists"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    # MusicBrainz artist ID; populated in S2 metadata matching.
    musicbrainz_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    albums: Mapped[list[Album]] = relationship(
        back_populates="artist", cascade="all, delete-orphan"
    )

    __table_args__ = (Index("ix_artists_name", "name"),)


class Album(Base):
    """A canonical album entry."""

    __tablename__ = "albums"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    artist_id: Mapped[int | None] = mapped_column(
        ForeignKey("artists.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    genre: Mapped[str | None] = mapped_column(String(255), nullable=True)
    album_artist: Mapped[str | None] = mapped_column(String(512), nullable=True)
    total_tracks: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_discs: Mapped[int | None] = mapped_column(Integer, nullable=True)
    musicbrainz_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    artist: Mapped[Artist | None] = relationship(back_populates="albums")
    tracks: Mapped[list[Track]] = relationship(back_populates="album", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_albums_artist_id", "artist_id"),
        Index("ix_albums_genre", "genre"),
        Index("ix_albums_year", "year"),
    )


class Track(Base):
    """A canonical track entry (logical recording, independent of file format)."""

    __tablename__ = "tracks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    album_id: Mapped[int | None] = mapped_column(
        ForeignKey("albums.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    # Per-track artist name. For compilations, each track may have a
    # different artist while the album's artist_id points to the primary
    # artist. This field is populated from the audio file tags at import
    # time and preserves the original per-track artist after album merges.
    artist: Mapped[str | None] = mapped_column(String(512), nullable=True)
    track_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    disc_number: Mapped[int | None] = mapped_column(Integer, nullable=True, default=1)
    duration_seconds: Mapped[float | None] = mapped_column(nullable=True)
    genre: Mapped[str | None] = mapped_column(String(255), nullable=True)
    musicbrainz_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    album: Mapped[Album | None] = relationship(back_populates="tracks")
    audio_files: Mapped[list[AudioFile]] = relationship(
        back_populates="track", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_tracks_album_id", "album_id"),
        Index("ix_tracks_genre", "genre"),
    )


class AudioFile(Base):
    """A physical audio file on disk.

    Multiple ``AudioFile`` rows may point to the same ``Track`` (e.g. a FLAC
    and an MP3 of the same recording). The ``file_hash`` is a SHA-256 of the
    file contents, used for duplicate detection (S9) and integrity audits.
    """

    __tablename__ = "audio_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    track_id: Mapped[int | None] = mapped_column(
        ForeignKey("tracks.id", ondelete="SET NULL"), nullable=True
    )
    # Path relative to ``music_root`` (the canonical library root).
    relative_path: Mapped[str] = mapped_column(Text, nullable=False)
    # Proposed canonical path (set during dry-run; applied on commit).
    canonical_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    codec: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sample_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bit_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    channels: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bit_depth: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Raw ffprobe metadata tags (artist, album, title, etc.) as JSON.
    tags: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    # Whether embedded artwork was detected by ffprobe.
    has_embedded_artwork: Mapped[bool] = mapped_column(default=False)
    # S10: Chromaprint fingerprint (base64) for acoustic identification.
    fingerprint: Mapped[str | None] = mapped_column(Text, nullable=True)
    # S10: Content identity hash — deterministic hash of the fingerprint,
    # used for duplicate detection across formats. Two files with the same
    # recording but different codecs produce the same content_identity.
    content_identity: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    track: Mapped[Track | None] = relationship(back_populates="audio_files")

    __table_args__ = (
        Index("ix_audio_files_file_hash", "file_hash"),
        Index("ix_audio_files_track_id", "track_id"),
        Index("ix_audio_files_content_identity", "content_identity"),
    )


class ScanRun(Base):
    """A filesystem scan run (read-only; produces an import manifest)."""

    __tablename__ = "scan_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    music_root: Mapped[str] = mapped_column(Text, nullable=False)
    # pending -> running -> completed | failed | cancelled
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    file_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Progress: files scanned so far + current file being processed.
    files_scanned: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    files_imported: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    files_skipped: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Summary of the scan (counts by codec, etc.) — JSON.
    summary: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (Index("ix_scan_runs_state", "state"),)


class ImportManifest(Base):
    """Per-scan import manifest (JSON snapshot of discovered files).

    The manifest is the bridge between scanning and committing: it records
    every discovered file, its ffprobe metadata, proposed canonical path,
    and hash. The commit operation reads the manifest to execute moves.
    """

    __tablename__ = "import_manifests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scan_run_id: Mapped[int] = mapped_column(
        ForeignKey("scan_runs.id", ondelete="CASCADE"), nullable=False
    )
    # Full manifest as JSON: list of file entries with paths, hashes, tags,
    # proposed canonical paths, and artwork discovery results.
    manifest: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (Index("ix_import_manifests_scan_run_id", "scan_run_id"),)


class ImportJob(Base):
    """A dedicated import job (plan §15.1).

    Distinct from ScanRun: an import job tracks the full import lifecycle
    including source path, library root, and processing options.
    """

    __tablename__ = "import_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_path: Mapped[str] = mapped_column(Text, nullable=False)
    library_root: Mapped[str] = mapped_column(Text, nullable=False)
    auto_import: Mapped[bool] = mapped_column(default=False)
    # pending | running | completed | failed | cancelled
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    # Result summary: counts, errors, etc.
    result: Mapped[Any] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (Index("ix_import_jobs_state", "state"),)


class Library(Base):
    """A logical library within the server (plan §11.4, §15.1).

    Supports per-user library access rules. A library maps to a canonical
    music root or a subset of it.
    """

    __tablename__ = "libraries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    # Path to the library root (may be a subdirectory of music_root).
    root_path: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (Index("ix_libraries_name", "name"),)


class TagSnapshot(Base):
    """Original tag snapshot taken before any metadata correction.

    Plan rule 0.1.2: original tags must remain recoverable. This table
    stores the exact ffprobe tag dict from the scan so any correction can
    be rolled back to the original state.
    """

    __tablename__ = "tag_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    audio_file_id: Mapped[int] = mapped_column(
        ForeignKey("audio_files.id", ondelete="CASCADE"), nullable=False
    )
    # The original tags as JSON (from ffprobe).
    original_tags: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    # The corrected tags after a commit (for diff/rollback).
    corrected_tags: Mapped[Any] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (Index("ix_tag_snapshots_audio_file_id", "audio_file_id"),)


class WantlistEntry(Base):
    """A user's wishlist of music they want to buy or add to their collection.

    Entries can be created manually or via audio identification (the
    "listen and identify" feature). When identified via AcoustID, the
    fingerprint and match metadata are stored for reference.
    """

    __tablename__ = "wantlist_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Identified/entered metadata.
    title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    artist: Mapped[str | None] = mapped_column(String(512), nullable=True)
    album: Mapped[str | None] = mapped_column(String(512), nullable=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # MusicBrainz IDs for later matching/acquisition.
    musicbrainz_recording_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    musicbrainz_release_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # AcoustID fingerprint (if identified via audio).
    fingerprint: Mapped[str | None] = mapped_column(Text, nullable=True)
    fingerprint_duration: Mapped[float | None] = mapped_column(Float, nullable=True)
    acoustid_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Status: "wanted" -> "acquired" | "ignored"
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="wanted")
    # Optional note from the user.
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    # How this entry was created.
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="manual")
    # If already in library, link to the track.
    matched_track_id: Mapped[int | None] = mapped_column(
        ForeignKey("tracks.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    __table_args__ = (
        Index("ix_wantlist_status", "status"),
        Index("ix_wantlist_artist", "artist"),
    )
