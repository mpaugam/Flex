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
    """Upgrade schema: an optional email per user, for password reset and reminders."""
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('email', sa.String(length=254), nullable=True))
        batch_op.add_column(
            sa.Column('email_reminders', sa.Boolean(), server_default='0', nullable=False)
        )
        batch_op.add_column(sa.Column('reminder_emailed_on', sa.Date(), nullable=True))
        batch_op.create_unique_constraint('uq_users_email', ['email'])


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_constraint('uq_users_email', type_='unique')
        batch_op.drop_column('reminder_emailed_on')
        batch_op.drop_column('email_reminders')
        batch_op.drop_column('email')
