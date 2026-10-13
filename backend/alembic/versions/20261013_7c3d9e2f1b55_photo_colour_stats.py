"""photo colour stats

Revision ID: 7c3d9e2f1b55
Revises: 5e2b7c1d0a44
Create Date: 2026-10-13 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7c3d9e2f1b55'
down_revision: Union[str, Sequence[str], None] = '5e2b7c1d0a44'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('photos', schema=None) as batch_op:
        batch_op.add_column(sa.Column('colour_stats', sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('photos', schema=None) as batch_op:
        batch_op.drop_column('colour_stats')
