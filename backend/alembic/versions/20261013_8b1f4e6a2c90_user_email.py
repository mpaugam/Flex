"""user email and email reminders

Revision ID: 8b1f4e6a2c90
Revises: 7c3d9e2f1b55
Create Date: 2026-10-13 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8b1f4e6a2c90'
down_revision: Union[str, Sequence[str], None] = '7c3d9e2f1b55'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema: an optional email per user, for password reset and reminders.

    Plain ADD COLUMN and a unique index: no rebuild of the users table (see env.py)."""
    op.add_column('users', sa.Column('email', sa.String(length=254), nullable=True))
    op.add_column(
        'users', sa.Column('email_reminders', sa.Boolean(), server_default='0', nullable=False)
    )
    op.add_column('users', sa.Column('reminder_emailed_on', sa.Date(), nullable=True))
    op.create_index('ix_users_email', 'users', ['email'], unique=True)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_users_email', table_name='users')
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('reminder_emailed_on')
        batch_op.drop_column('email_reminders')
        batch_op.drop_column('email')
