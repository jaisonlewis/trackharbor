"""S12: play_events, connectivity_providers, job worker safety fields

Revision ID: e7f8a9b0c1d2
Revises: d6e7f8a9b0c1
Create Date: 2026-08-14 14:00:00.000000

Adds:
  - play_events table (canonical play event model, §15.1)
  - connectivity_providers table (persistent provider state with
    secret_refs for secret references, never plaintext secrets)
  - jobs table columns: worker_id, heartbeat_at, lease_expires_at,
    attempts, max_attempts (worker safety / crash recovery)
  - jobs index on lease_expires_at for abandoned-job recovery
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e7f8a9b0c1d2"
down_revision: str | None = "d6e7f8a9b0c1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # --- play_events ---
    op.create_table(
        "play_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("track_id", sa.Integer(), sa.ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("audio_file_id", sa.Integer(), sa.ForeignKey("audio_files.id", ondelete="SET NULL"), nullable=True),
        sa.Column("played_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("source", sa.String(32), nullable=False, server_default="user"),
        sa.Column("position_seconds", sa.Float(), nullable=True),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("completed", sa.Boolean(), server_default=sa.text("0")),
        sa.Column("device_id", sa.String(64), nullable=True),
    )
    op.create_index("ix_play_events_user_played", "play_events", ["user_id", "played_at"])
    op.create_index("ix_play_events_track_id", "play_events", ["track_id"])

    # --- connectivity_providers ---
    op.create_table(
        "connectivity_providers",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("provider_name", sa.String(64), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("0")),
        sa.Column("config", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("secret_refs", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("endpoint_url", sa.Text(), nullable=True),
        sa.Column("last_healthy", sa.Boolean(), nullable=True),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("provider_name", name="uq_connectivity_providers_name"),
    )

    # --- jobs: worker safety columns ---
    op.add_column("jobs", sa.Column("worker_id", sa.String(128), nullable=True))
    op.add_column("jobs", sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("jobs", sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("jobs", sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("jobs", sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"))
    op.create_index("ix_jobs_lease_expires", "jobs", ["lease_expires_at"])


def downgrade() -> None:
    # --- jobs ---
    op.drop_index("ix_jobs_lease_expires", table_name="jobs")
    op.drop_column("jobs", "max_attempts")
    op.drop_column("jobs", "attempts")
    op.drop_column("jobs", "lease_expires_at")
    op.drop_column("jobs", "heartbeat_at")
    op.drop_column("jobs", "worker_id")

    # --- connectivity_providers ---
    op.drop_table("connectivity_providers")

    # --- play_events ---
    op.drop_index("ix_play_events_track_id", table_name="play_events")
    op.drop_index("ix_play_events_user_played", table_name="play_events")
    op.drop_table("play_events")
