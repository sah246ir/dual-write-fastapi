"""add api_token_hash to google_accounts

Revision ID: 3b9f1c2d7e4a
Revises: ffba6ced76b3
Create Date: 2026-11-28 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '3b9f1c2d7e4a'
down_revision: Union[str, Sequence[str], None] = 'ffba6ced76b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('google_accounts', sa.Column('api_token_hash', sa.String(length=64), nullable=True))
    op.create_unique_constraint(op.f('uq_google_accounts_api_token_hash'), 'google_accounts', ['api_token_hash'])


def downgrade() -> None:
    op.drop_constraint(op.f('uq_google_accounts_api_token_hash'), 'google_accounts', type_='unique')
    op.drop_column('google_accounts', 'api_token_hash')
