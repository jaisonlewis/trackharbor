"""S12 federated hosts table

Revision ID: a1b2c3d4e5f6
Revises: 6936dfcd003b
Create Date: 2026-08-13 19:45:00.000000
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = '6936dfcd003b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('federated_hosts',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('server_id', sa.String(length=64), nullable=False),
    sa.Column('display_name', sa.String(length=255), nullable=False),
    sa.Column('api_url', sa.Text(), nullable=False),
    sa.Column('api_version', sa.String(length=32), nullable=True),
    sa.Column('capabilities', sa.JSON(), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_federated_hosts')),
    sa.UniqueConstraint('server_id', name=op.f('uq_federated_hosts_server_id'))
    )
    with op.batch_alter_table('federated_hosts', schema=None) as batch_op:
        batch_op.create_index('ix_federated_hosts_server_id', ['server_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('federated_hosts', schema=None) as batch_op:
        batch_op.drop_index('ix_federated_hosts_server_id')

    op.drop_table('federated_hosts')
