"""S2/S6/S7/S8/S10/S11/S12 extended models

Revision ID: c5d6e7f8a9b0
Revises: b3c4d5e6f7a8
Create Date: 2026-08-14 10:00:00.000000

Adds the remaining DB models from the project document v0.3 §15.1:
  - release_groups, releases, discs, recordings (S2 edition model)
  - fingerprints, metadata_assertions, metadata_revisions (S2 provenance)
  - artwork_assets, lyrics_assets (S3/S4 asset tracking)
  - device_invitations (S7 formal invitations)
  - transcode_profiles, stream_sessions, transcode_cache_entries (S6 streaming)
  - offline_downloads, export_jobs (S6 downloads/exports)
  - connectivity_sessions (S8 session tracking)
  - audio_embeddings (S10 similarity)
  - radio_stations, radio_sessions, radio_feedback (S11 persisted radio)
  - host_profiles, federated_track_refs (S12 federation)
  - replication_manifests (Phase 12 replication)
  - import_jobs, libraries, user_library_permissions (S1/S7 multi-library)
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c5d6e7f8a9b0"
down_revision: Union[str, None] = "b3c4d5e6f7a8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- S2: Release/edition model ---
    op.create_table(
        "release_groups",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("musicbrainz_id", sa.String(length=64), nullable=True),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("artist_credit", sa.String(length=512), nullable=True),
        sa.Column("primary_type", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_release_groups")),
        sa.UniqueConstraint("musicbrainz_id", name="uq_release_groups_mb_id"),
    )
    with op.batch_alter_table("release_groups", schema=None) as batch_op:
        batch_op.create_index("ix_release_groups_mb_id", ["musicbrainz_id"], unique=False)

    op.create_table(
        "releases",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("release_group_id", sa.Integer(), nullable=True),
        sa.Column("album_id", sa.Integer(), nullable=True),
        sa.Column("musicbrainz_id", sa.String(length=64), nullable=True),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("date", sa.String(length=32), nullable=True),
        sa.Column("country", sa.String(length=64), nullable=True),
        sa.Column("label", sa.String(length=255), nullable=True),
        sa.Column("catalogue_number", sa.String(length=255), nullable=True),
        sa.Column("barcode", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=64), nullable=True),
        sa.Column("packaging", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["release_group_id"], ["release_groups.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["album_id"], ["albums.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_releases")),
        sa.UniqueConstraint("musicbrainz_id", name="uq_releases_mb_id"),
    )
    with op.batch_alter_table("releases", schema=None) as batch_op:
        batch_op.create_index("ix_releases_release_group_id", ["release_group_id"], unique=False)
        batch_op.create_index("ix_releases_album_id", ["album_id"], unique=False)
        batch_op.create_index("ix_releases_mb_id", ["musicbrainz_id"], unique=False)

    op.create_table(
        "discs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("release_id", sa.Integer(), nullable=True),
        sa.Column("disc_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=512), nullable=True),
        sa.Column("track_count", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["release_id"], ["releases.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_discs")),
        sa.UniqueConstraint("release_id", "disc_number", name="uq_discs_release_number"),
    )
    with op.batch_alter_table("discs", schema=None) as batch_op:
        batch_op.create_index("ix_discs_release_id", ["release_id"], unique=False)

    op.create_table(
        "recordings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("musicbrainz_id", sa.String(length=64), nullable=True),
        sa.Column("isrc", sa.String(length=32), nullable=True),
        sa.Column("canonical_title", sa.String(length=512), nullable=False),
        sa.Column("artist_credit", sa.String(length=512), nullable=True),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recordings")),
        sa.UniqueConstraint("musicbrainz_id", name="uq_recordings_mb_id"),
    )
    with op.batch_alter_table("recordings", schema=None) as batch_op:
        batch_op.create_index("ix_recordings_mb_id", ["musicbrainz_id"], unique=False)
        batch_op.create_index("ix_recordings_isrc", ["isrc"], unique=False)

    # --- S2: Fingerprint, MetadataAssertion, MetadataRevision ---
    op.create_table(
        "fingerprints",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("audio_file_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("fingerprint", sa.Text(), nullable=False),
        sa.Column("duration", sa.Float(), nullable=False),
        sa.Column("acoustid_id", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["audio_file_id"], ["audio_files.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fingerprints")),
    )
    with op.batch_alter_table("fingerprints", schema=None) as batch_op:
        batch_op.create_index("ix_fingerprints_audio_file_id", ["audio_file_id"], unique=False)
        batch_op.create_index("ix_fingerprints_acoustid_id", ["acoustid_id"], unique=False)

    op.create_table(
        "metadata_assertions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("field", sa.String(length=128), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("sources", sa.JSON(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("previous_value", sa.JSON(), nullable=True),
        sa.Column("user_override", sa.Boolean(), nullable=False),
        sa.Column("locked", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_metadata_assertions")),
    )
    with op.batch_alter_table("metadata_assertions", schema=None) as batch_op:
        batch_op.create_index("ix_metadata_assertions_entity", ["entity_type", "entity_id"], unique=False)
        batch_op.create_index("ix_metadata_assertions_field", ["field"], unique=False)

    op.create_table(
        "metadata_revisions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("before", sa.JSON(), nullable=False),
        sa.Column("after", sa.JSON(), nullable=False),
        sa.Column("actor", sa.String(length=255), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("transaction_id", sa.String(length=64), nullable=True),
        sa.Column("reversed", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_metadata_revisions")),
    )
    with op.batch_alter_table("metadata_revisions", schema=None) as batch_op:
        batch_op.create_index("ix_metadata_revisions_entity", ["entity_type", "entity_id"], unique=False)
        batch_op.create_index("ix_metadata_revisions_transaction", ["transaction_id"], unique=False)

    # --- S3/S4: ArtworkAsset, LyricsAsset ---
    op.create_table(
        "artwork_assets",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("album_id", sa.Integer(), nullable=True),
        sa.Column("artist_id", sa.Integer(), nullable=True),
        sa.Column("artwork_type", sa.String(length=64), nullable=False),
        sa.Column("relative_path", sa.Text(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("source_id", sa.String(length=128), nullable=True),
        sa.Column("selected", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["album_id"], ["albums.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["artist_id"], ["artists.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_artwork_assets")),
    )
    with op.batch_alter_table("artwork_assets", schema=None) as batch_op:
        batch_op.create_index("ix_artwork_assets_album_id", ["album_id"], unique=False)
        batch_op.create_index("ix_artwork_assets_artist_id", ["artist_id"], unique=False)

    op.create_table(
        "lyrics_assets",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("audio_file_id", sa.Integer(), nullable=False),
        sa.Column("format", sa.String(length=64), nullable=False),
        sa.Column("language", sa.String(length=16), nullable=True),
        sa.Column("granularity", sa.String(length=16), nullable=False),
        sa.Column("relative_path", sa.Text(), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("provider_id", sa.String(length=128), nullable=True),
        sa.Column("user_locked", sa.Boolean(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["audio_file_id"], ["audio_files.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lyrics_assets")),
    )
    with op.batch_alter_table("lyrics_assets", schema=None) as batch_op:
        batch_op.create_index("ix_lyrics_assets_audio_file_id", ["audio_file_id"], unique=False)

    # --- S7: DeviceInvitation ---
    op.create_table(
        "device_invitations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("creator_user_id", sa.Integer(), nullable=True),
        sa.Column("intended_role", sa.String(length=64), nullable=False),
        sa.Column("intended_user_name", sa.String(length=255), nullable=True),
        sa.Column("secret_hash", sa.String(length=128), nullable=False),
        sa.Column("qr_payload", sa.JSON(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("redeemed_device_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["creator_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["redeemed_device_id"], ["devices.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_device_invitations")),
    )
    with op.batch_alter_table("device_invitations", schema=None) as batch_op:
        batch_op.create_index("ix_device_invitations_secret_hash", ["secret_hash"], unique=False)
        batch_op.create_index("ix_device_invitations_expires", ["expires_at"], unique=False)

    # --- S6: TranscodeProfile, StreamSession, TranscodeCacheEntry ---
    op.create_table(
        "transcode_profiles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("codec", sa.String(length=32), nullable=False),
        sa.Column("bitrate", sa.Integer(), nullable=True),
        sa.Column("quality", sa.Float(), nullable=True),
        sa.Column("sample_rate", sa.Integer(), nullable=True),
        sa.Column("use_case", sa.String(length=64), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_transcode_profiles")),
        sa.UniqueConstraint("name", name="uq_transcode_profiles_name"),
    )
    with op.batch_alter_table("transcode_profiles", schema=None) as batch_op:
        batch_op.create_index("ix_transcode_profiles_use_case", ["use_case"], unique=False)

    op.create_table(
        "stream_sessions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("device_id", sa.Integer(), nullable=True),
        sa.Column("audio_file_id", sa.Integer(), nullable=False),
        sa.Column("profile", sa.String(length=64), nullable=False),
        sa.Column("path_type", sa.String(length=32), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("bytes_streamed", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["audio_file_id"], ["audio_files.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stream_sessions")),
    )
    with op.batch_alter_table("stream_sessions", schema=None) as batch_op:
        batch_op.create_index("ix_stream_sessions_user_id", ["user_id"], unique=False)
        batch_op.create_index("ix_stream_sessions_started", ["started_at"], unique=False)

    op.create_table(
        "transcode_cache_entries",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("audio_file_id", sa.Integer(), nullable=False),
        sa.Column("profile", sa.String(length=64), nullable=False),
        sa.Column("cache_key", sa.String(length=128), nullable=False),
        sa.Column("file_path", sa.Text(), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("last_accessed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["audio_file_id"], ["audio_files.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_transcode_cache_entries")),
        sa.UniqueConstraint("cache_key", name="uq_transcode_cache_entries_cache_key"),
    )
    with op.batch_alter_table("transcode_cache_entries", schema=None) as batch_op:
        batch_op.create_index("ix_transcode_cache_entries_cache_key", ["cache_key"], unique=False)
        batch_op.create_index("ix_transcode_cache_entries_last_accessed", ["last_accessed_at"], unique=False)

    # --- S6: OfflineDownload, ExportJob ---
    op.create_table(
        "offline_downloads",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("device_id", sa.Integer(), nullable=True),
        sa.Column("item_type", sa.String(length=32), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("format_profile", sa.String(length=64), nullable=False),
        sa.Column("state", sa.String(length=32), nullable=False),
        sa.Column("bytes_total", sa.Integer(), nullable=False),
        sa.Column("bytes_downloaded", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_offline_downloads")),
    )
    with op.batch_alter_table("offline_downloads", schema=None) as batch_op:
        batch_op.create_index("ix_offline_downloads_user_device", ["user_id", "device_id"], unique=False)
        batch_op.create_index("ix_offline_downloads_state", ["state"], unique=False)

    op.create_table(
        "export_jobs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("item_type", sa.String(length=32), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("format", sa.String(length=64), nullable=False),
        sa.Column("include_sidecars", sa.Boolean(), nullable=False),
        sa.Column("state", sa.String(length=32), nullable=False),
        sa.Column("output_path", sa.Text(), nullable=True),
        sa.Column("bytes_total", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_export_jobs")),
    )
    with op.batch_alter_table("export_jobs", schema=None) as batch_op:
        batch_op.create_index("ix_export_jobs_state", ["state"], unique=False)

    # --- S8: ConnectivitySession ---
    op.create_table(
        "connectivity_sessions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("device_id", sa.Integer(), nullable=True),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("path_type", sa.String(length=32), nullable=False),
        sa.Column("health", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_connectivity_sessions")),
    )
    with op.batch_alter_table("connectivity_sessions", schema=None) as batch_op:
        batch_op.create_index("ix_connectivity_sessions_device_id", ["device_id"], unique=False)
        batch_op.create_index("ix_connectivity_sessions_last_seen", ["last_seen_at"], unique=False)

    # --- S10: AudioEmbedding ---
    op.create_table(
        "audio_embeddings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("track_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=128), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("vector", sa.JSON(), nullable=False),
        sa.Column("dimensions", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["track_id"], ["tracks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audio_embeddings")),
        sa.UniqueConstraint("track_id", "provider", "model_version", name="uq_embeddings_track_model"),
    )
    with op.batch_alter_table("audio_embeddings", schema=None) as batch_op:
        batch_op.create_index("ix_audio_embeddings_track_id", ["track_id"], unique=False)

    # --- S11: RadioStation, RadioSession, RadioFeedback ---
    op.create_table(
        "radio_stations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("natural_language_query", sa.Text(), nullable=True),
        sa.Column("structured_rules", sa.JSON(), nullable=False),
        sa.Column("host_scope", sa.String(length=32), nullable=False),
        sa.Column("diversity_policy", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_radio_stations")),
    )
    with op.batch_alter_table("radio_stations", schema=None) as batch_op:
        batch_op.create_index("ix_radio_stations_user_id", ["user_id"], unique=False)

    op.create_table(
        "radio_sessions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("station_id", sa.Integer(), nullable=True),
        sa.Column("queue", sa.JSON(), nullable=False),
        sa.Column("recent_track_ids", sa.JSON(), nullable=False),
        sa.Column("state", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["station_id"], ["radio_stations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_radio_sessions")),
    )
    with op.batch_alter_table("radio_sessions", schema=None) as batch_op:
        batch_op.create_index("ix_radio_sessions_user_id", ["user_id"], unique=False)

    op.create_table(
        "radio_feedback",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("track_id", sa.Integer(), nullable=True),
        sa.Column("artist_name", sa.String(length=512), nullable=True),
        sa.Column("style", sa.String(length=128), nullable=True),
        sa.Column("signal_type", sa.String(length=32), nullable=False),
        sa.Column("weight", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["track_id"], ["tracks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_radio_feedback")),
    )
    with op.batch_alter_table("radio_feedback", schema=None) as batch_op:
        batch_op.create_index("ix_radio_feedback_user_id", ["user_id"], unique=False)
        batch_op.create_index("ix_radio_feedback_signal", ["signal_type"], unique=False)

    # --- S12: HostProfile, FederatedTrackRef ---
    op.create_table(
        "host_profiles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("server_id", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("public_key", sa.Text(), nullable=True),
        sa.Column("connection_hints", sa.JSON(), nullable=False),
        sa.Column("capabilities", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_host_profiles")),
        sa.UniqueConstraint("server_id", name="uq_host_profiles_server_id"),
    )
    with op.batch_alter_table("host_profiles", schema=None) as batch_op:
        batch_op.create_index("ix_host_profiles_server_id", ["server_id"], unique=False)

    op.create_table(
        "federated_track_refs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("logical_recording_id", sa.String(length=128), nullable=False),
        sa.Column("server_id", sa.String(length=64), nullable=False),
        sa.Column("source_track_id", sa.Integer(), nullable=False),
        sa.Column("quality_summary", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_federated_track_refs")),
    )
    with op.batch_alter_table("federated_track_refs", schema=None) as batch_op:
        batch_op.create_index("ix_federated_track_refs_logical", ["logical_recording_id"], unique=False)
        batch_op.create_index("ix_federated_track_refs_server", ["server_id"], unique=False)

    # --- Phase 12: ReplicationManifest ---
    op.create_table(
        "replication_manifests",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("content_identity", sa.String(length=128), nullable=False),
        sa.Column("remote_server_id", sa.String(length=64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("entries", sa.JSON(), nullable=False),
        sa.Column("conflicts", sa.JSON(), nullable=False),
        sa.Column("state", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_replication_manifests")),
    )
    with op.batch_alter_table("replication_manifests", schema=None) as batch_op:
        batch_op.create_index("ix_replication_manifests_content", ["content_identity"], unique=False)
        batch_op.create_index("ix_replication_manifests_remote", ["remote_server_id"], unique=False)

    # --- S1/S7: ImportJob, Library, UserLibraryPermission ---
    op.create_table(
        "import_jobs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source_path", sa.Text(), nullable=False),
        sa.Column("library_root", sa.Text(), nullable=False),
        sa.Column("auto_import", sa.Boolean(), nullable=False),
        sa.Column("state", sa.String(length=32), nullable=False),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_jobs")),
    )
    with op.batch_alter_table("import_jobs", schema=None) as batch_op:
        batch_op.create_index("ix_import_jobs_state", ["state"], unique=False)

    op.create_table(
        "libraries",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("root_path", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_libraries")),
    )
    with op.batch_alter_table("libraries", schema=None) as batch_op:
        batch_op.create_index("ix_libraries_name", ["name"], unique=False)

    op.create_table(
        "user_library_permissions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("library_id", sa.Integer(), nullable=False),
        sa.Column("permission", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["library_id"], ["libraries.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_library_permissions")),
        sa.UniqueConstraint("user_id", "library_id", "permission", name="uq_user_lib_perm"),
    )
    with op.batch_alter_table("user_library_permissions", schema=None) as batch_op:
        batch_op.create_index("ix_user_library_permissions_user_id", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_table("user_library_permissions")
    op.drop_table("libraries")
    op.drop_table("import_jobs")
    op.drop_table("replication_manifests")
    op.drop_table("federated_track_refs")
    op.drop_table("host_profiles")
    op.drop_table("radio_feedback")
    op.drop_table("radio_sessions")
    op.drop_table("radio_stations")
    op.drop_table("audio_embeddings")
    op.drop_table("connectivity_sessions")
    op.drop_table("export_jobs")
    op.drop_table("offline_downloads")
    op.drop_table("transcode_cache_entries")
    op.drop_table("stream_sessions")
    op.drop_table("transcode_profiles")
    op.drop_table("device_invitations")
    op.drop_table("lyrics_assets")
    op.drop_table("artwork_assets")
    op.drop_table("metadata_revisions")
    op.drop_table("metadata_assertions")
    op.drop_table("fingerprints")
    op.drop_table("recordings")
    op.drop_table("discs")
    op.drop_table("releases")
    op.drop_table("release_groups")
