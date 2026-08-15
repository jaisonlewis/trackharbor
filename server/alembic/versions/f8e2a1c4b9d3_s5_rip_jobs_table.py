"""S5 cd ripping rip_jobs table

Revision ID: f8e2a1c4b9d3
Revises: 7b44a5639349, a1b2c3d4e5f6
Create Date: 2026-08-13 19:50:00.000000

Merges the P1 (7b44a5639349) and S12 (a1b2c3d4e5f6) branches and adds
the ``rip_jobs`` table for CD ripping (plan phase S5).
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f8e2a1c4b9d3'
down_revision: Union[str, Sequence[str], None] = ('7b44a5639349', 'a1b2c3d4e5f6')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('rip_jobs',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('device', sa.String(length=255), nullable=False),
    sa.Column('disc_id', sa.String(length=64), nullable=True),
    sa.Column('musicbrainz_release_id', sa.String(length=64), nullable=True),
    sa.Column('state', sa.String(length=32), nullable=False),
    sa.Column('output_path', sa.Text(), nullable=True),
    sa.Column('checksums', sa.JSON(), nullable=False),
    sa.Column('accuraterip', sa.JSON(), nullable=False),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rip_jobs'))
    )
    with op.batch_alter_table('rip_jobs', schema=None) as batch_op:
        batch_op.create_index('ix_rip_jobs_state', ['state'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('rip_jobs', schema=None) as batch_op:
        batch_op.drop_index('ix_rip_jobs_state')

    op.drop_table('rip_jobs')
