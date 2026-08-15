"""Playback models: playlists, favourites, play history/events, streaming, transcoding, offline, exports."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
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


class Playlist(Base):
    """A user-created playlist (plan P1)."""

    __tablename__ = "playlists"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    tracks: Mapped[list[PlaylistTrack]] = relationship(
        back_populates="playlist", cascade="all, delete-orphan", order_by="PlaylistTrack.position"
    )


class PlaylistTrack(Base):
    """A track entry in a playlist, with position ordering (plan P1)."""

    __tablename__ = "playlist_tracks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    playlist_id: Mapped[int] = mapped_column(
        ForeignKey("playlists.id", ondelete="CASCADE"), nullable=False
    )
    track_id: Mapped[int] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    playlist: Mapped[Playlist] = relationship(back_populates="tracks")

    __table_args__ = (Index("ix_playlist_tracks_playlist_id", "playlist_id"),)


class Favourite(Base):
    """A user's favourite track (plan P1)."""

    __tablename__ = "favourites"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    track_id: Mapped[int] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (Index("ix_favourites_user_track", "user_id", "track_id", unique=True),)


class PlayHistory(Base):
    """Play history entry for a track (plan P1)."""

    __tablename__ = "play_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    track_id: Mapped[int] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False
    )
    played_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (Index("ix_play_history_user_played", "user_id", "played_at"),)


class PlayEvent(Base):
    """Canonical play event record (§15.1).

    This is the **canonical** play event model. ``PlayHistory`` is a
    legacy minimal model retained for backward compatibility with
    existing migrations and tests.

    Differences from ``PlayHistory``:
        - ``audio_file_id``: links to the specific audio file played
          (PlayHistory only links to track_id).
        - ``source``: how the track was played ("user", "radio",
          "album", "playlist"). PlayHistory has no source field.
        - ``position_seconds`` / ``duration_seconds``: playback
          position and total duration. PlayHistory has neither.
        - ``completed``: whether the play completed (>50% played).
          PlayHistory has no completion flag.
        - ``device_id``: which device played the track.
          PlayHistory has no device field.

    The API writes to ``PlayEvent`` for all new play records.
    ``PlayHistory`` is populated via a compatibility trigger for
    clients that still read from it. New code should use ``PlayEvent``.
    """

    __tablename__ = "play_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    track_id: Mapped[int] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False
    )
    audio_file_id: Mapped[int | None] = mapped_column(
        ForeignKey("audio_files.id", ondelete="SET NULL"), nullable=True
    )
    played_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # How the track was played: "user", "radio", "album", "playlist".
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="user")
    # Playback position when the event was recorded (seconds).
    position_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Total duration of the track (seconds).
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Whether the play completed (played > 50% of duration).
    completed: Mapped[bool] = mapped_column(default=False)
    # Client device identifier.
    device_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    __table_args__ = (
        Index("ix_play_events_user_played", "user_id", "played_at"),
        Index("ix_play_events_track_id", "track_id"),
    )


class StreamSession(Base):
    """An active or historical stream session (plan §11.8, §15.1).

    Tracks per-user, per-device streaming sessions for simultaneous
    household streaming and session-based quality decisions.
    """

    __tablename__ = "stream_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    device_id: Mapped[int | None] = mapped_column(
        ForeignKey("devices.id", ondelete="SET NULL"), nullable=True
    )
    audio_file_id: Mapped[int] = mapped_column(
        ForeignKey("audio_files.id", ondelete="SET NULL"), nullable=False
    )
    # Profile used: "original", "opus_160", etc.
    profile: Mapped[str] = mapped_column(String(64), nullable=False, default="original")
    # Path type: "local", "direct_remote", "relay".
    path_type: Mapped[str] = mapped_column(String(32), nullable=False, default="local")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    bytes_streamed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (
        Index("ix_stream_sessions_user_id", "user_id"),
        Index("ix_stream_sessions_started", "started_at"),
    )


class TranscodeProfile(Base):
    """A DB-managed transcode profile (plan §11.2, §15.1).

    Profiles are also hardcoded as constants in streaming/profiles.py for
    defaults, but this table allows user-configured profiles.
    """

    __tablename__ = "transcode_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    codec: Mapped[str] = mapped_column(String(32), nullable=False)
    bitrate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Quality parameter for codecs that use it (e.g. Opus quality 0-10).
    quality: Mapped[float | None] = mapped_column(Float, nullable=True)
    sample_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Use case: "local", "remote_wifi", "remote_mobile", "remote_high", "export".
    use_case: Mapped[str] = mapped_column(String(64), nullable=False, default="remote_wifi")
    is_default: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (Index("ix_transcode_profiles_use_case", "use_case"),)


class TranscodeCacheEntry(Base):
    """A transcode cache entry tracking derived files (plan §11.2).

    The cache lives on disk under derived_data_root/transcode/; this table
    tracks entries for LRU eviction and size management.
    """

    __tablename__ = "transcode_cache_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    audio_file_id: Mapped[int] = mapped_column(
        ForeignKey("audio_files.id", ondelete="CASCADE"), nullable=False
    )
    profile: Mapped[str] = mapped_column(String(64), nullable=False)
    # Cache key: sha256(file_hash + profile).
    cache_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_accessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        Index("ix_transcode_cache_entries_cache_key", "cache_key"),
        Index("ix_transcode_cache_entries_last_accessed", "last_accessed_at"),
    )


class OfflineDownload(Base):
    """A device-managed offline download (plan §11.9, §15.1).

    Tracks offline copies stored on a device for disconnected listening.
    Distinct from ExportJob: offline downloads are app-managed, exports
    produce ordinary files.
    """

    __tablename__ = "offline_downloads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    device_id: Mapped[int | None] = mapped_column(
        ForeignKey("devices.id", ondelete="SET NULL"), nullable=True
    )
    # "track" or "album".
    item_type: Mapped[str] = mapped_column(String(32), nullable=False, default="track")
    item_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # Format profile: "original", "opus_160", "opus_96", etc.
    format_profile: Mapped[str] = mapped_column(String(64), nullable=False, default="opus_160")
    # pending | downloading | ready | failed | expired
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    bytes_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bytes_downloaded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_offline_downloads_user_device", "user_id", "device_id"),
        Index("ix_offline_downloads_state", "state"),
    )


class ExportJob(Base):
    """A file export job (plan §11.9, §15.1).

    Exports produce ordinary files (original/AAC/Opus/MP3) that can be
    copied to other devices. May include sidecars and documentation.
    """

    __tablename__ = "export_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # "track", "album", "playlist".
    item_type: Mapped[str] = mapped_column(String(32), nullable=False, default="track")
    item_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # Format: "original", "aac_m4a", "opus", "mp3".
    format: Mapped[str] = mapped_column(String(64), nullable=False, default="original")
    # Whether to include sidecars (lyrics, artwork, markdown).
    include_sidecars: Mapped[bool] = mapped_column(default=True)
    # pending | running | completed | failed
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    # Output path or download URL.
    output_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    bytes_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (Index("ix_export_jobs_state", "state"),)
