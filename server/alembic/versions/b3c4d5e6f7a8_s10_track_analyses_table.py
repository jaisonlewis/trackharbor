"""S10 track analyses table

Revision ID: b3c4d5e6f7a8
Revises: f8e2a1c4b9d3
Create Date: 2026-08-13 19:50:00.000000

Adds the ``track_analyses`` table for S10 Music Intelligence. Analysis rows are
keyed by ``(track_id, model_version)`` so re-analysis with a new model
version coexists with older results.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b3c4d5e6f7a8"
down_revision: Union[str, None] = "f8e2a1c4b9d3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "track_analyses",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("track_id", sa.Integer(), nullable=False),
        sa.Column("audio_file_id", sa.Integer(), nullable=False),
        sa.Column("bpm", sa.Float(), nullable=True),
        sa.Column("key", sa.String(length=16), nullable=True),
        sa.Column("loudness", sa.Float(), nullable=True),
        sa.Column("valence", sa.Float(), nullable=True),
        sa.Column("arousal", sa.Float(), nullable=True),
        sa.Column("danceability", sa.Float(), nullable=True),
        sa.Column("party_score", sa.Float(), nullable=True),
        sa.Column("moods", sa.JSON(), nullable=False),
        sa.Column("styles", sa.JSON(), nullable=False),
        sa.Column("embedding", sa.JSON(), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("provenance", sa.JSON(), nullable=False),
        sa.Column("override", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["audio_file_id"],
            ["audio_files.id"],
            name=op.f("fk_track_analyses_audio_file_id_audio_files"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["track_id"],
            ["tracks.id"],
            name=op.f("fk_track_analyses_track_id_tracks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_track_analyses")),
        sa.UniqueConstraint(
            "track_id", "model_version", name="uq_track_analyses_track_model"
        ),
    )
    with op.batch_alter_table("track_analyses", schema=None) as batch_op:
        batch_op.create_index("ix_track_analyses_track_id", ["track_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("track_analyses", schema=None) as batch_op:
        batch_op.drop_index("ix_track_analyses_track_id")

    op.drop_table("track_analyses")
