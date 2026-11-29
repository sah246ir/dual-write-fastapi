"""add outbox columns to events

Revision ID: e5b8f3a92c41
Revises: c4a7e9b2d1f3
Create Date: 2026-11-29 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = 'e5b8f3a92c41'
down_revision: Union[str, Sequence[str], None] = 'c4a7e9b2d1f3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

pending_operation = postgresql.ENUM('create', 'update', 'delete', name='pending_operation', create_type=False)


def upgrade() -> None:
    pending_operation.create(op.get_bind(), checkfirst=True)
    op.add_column('events', sa.Column('google_account_id', sa.Integer(), nullable=True))
    op.add_column('events', sa.Column('pending_operation', pending_operation, nullable=True))
    op.add_column('events', sa.Column('remaining_attempts', sa.Integer(), server_default='3', nullable=False))
    op.add_column('events', sa.Column('last_error', sa.Text(), nullable=True))
    op.create_index(op.f('ix_events_google_account_id'), 'events', ['google_account_id'], unique=False)
    op.create_foreign_key(
        op.f('fk_events_google_account_id_google_accounts'),
        'events', 'google_accounts', ['google_account_id'], ['id'], ondelete='SET NULL',
    )


def downgrade() -> None:
    op.drop_constraint(op.f('fk_events_google_account_id_google_accounts'), 'events', type_='foreignkey')
    op.drop_index(op.f('ix_events_google_account_id'), table_name='events')
    op.drop_column('events', 'last_error')
    op.drop_column('events', 'remaining_attempts')
    op.drop_column('events', 'pending_operation')
    op.drop_column('events', 'google_account_id')
    pending_operation.drop(op.get_bind(), checkfirst=True)
