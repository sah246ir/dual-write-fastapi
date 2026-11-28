"""add sync_token to google_accounts

Revision ID: c4a7e9b2d1f3
Revises: 8d2e5a1f6c90
Create Date: 2026-11-29 12:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c4a7e9b2d1f3'
down_revision: Union[str, Sequence[str], None] = '8d2e5a1f6c90'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('google_accounts', sa.Column('sync_token', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('google_accounts', 'sync_token')
