"""add watch channel to google_accounts

Revision ID: 8d2e5a1f6c90
Revises: 3b9f1c2d7e4a
Create Date: 2026-11-29 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '8d2e5a1f6c90'
down_revision: Union[str, Sequence[str], None] = '3b9f1c2d7e4a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('google_accounts', sa.Column('watch_channel_id', sa.String(length=64), nullable=True))
    op.add_column('google_accounts', sa.Column('watch_resource_id', sa.String(length=255), nullable=True))
    op.add_column('google_accounts', sa.Column('watch_expires_at', sa.DateTime(timezone=True), nullable=True))
    op.create_unique_constraint(op.f('uq_google_accounts_watch_channel_id'), 'google_accounts', ['watch_channel_id'])


def downgrade() -> None:
    op.drop_constraint(op.f('uq_google_accounts_watch_channel_id'), 'google_accounts', type_='unique')
    op.drop_column('google_accounts', 'watch_expires_at')
    op.drop_column('google_accounts', 'watch_resource_id')
    op.drop_column('google_accounts', 'watch_channel_id')
