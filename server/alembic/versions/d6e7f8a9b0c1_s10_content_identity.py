"""S10: content identity and fingerprint columns on audio_files

Revision ID: d6e7f8a9b0c1
Revises: c5d6e7f8a9b0
Create Date: 2026-08-14 12:00:00.000000

Adds `fingerprint` and `content_identity` columns to the `audio_files`
table for Chromaprint-based acoustic identification and duplicate
detection across formats.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d6e7f8a9b0c1"
down_revision: str | None = "c5d6e7f8a9b0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("audio_files", sa.Column("fingerprint", sa.Text(), nullable=True))
    op.add_column("audio_files", sa.Column("content_identity", sa.String(64), nullable=True))
    op.create_index(
        "ix_audio_files_content_identity",
        "audio_files",
        ["content_identity"],
    )


def downgrade() -> None:
    op.drop_index("ix_audio_files_content_identity", table_name="audio_files")
    op.drop_column("audio_files", "content_identity")
    op.drop_column("audio_files", "fingerprint")
