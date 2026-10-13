"""entry measurements and phase

Revision ID: 5e2b7c1d0a44
Revises: 93d37529e7b9
Create Date: 2026-10-13 09:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5e2b7c1d0a44'
down_revision: Union[str, Sequence[str], None] = '93d37529e7b9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('entries', schema=None) as batch_op:
        batch_op.add_column(sa.Column('waist_cm', sa.Float(), nullable=True))
        batch_op.add_column(sa.Column('chest_cm', sa.Float(), nullable=True))
        batch_op.add_column(sa.Column('arm_cm', sa.Float(), nullable=True))
        batch_op.add_column(sa.Column('thigh_cm', sa.Float(), nullable=True))
        batch_op.add_column(sa.Column('phase', sa.String(length=16), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('entries', schema=None) as batch_op:
        batch_op.drop_column('phase')
        batch_op.drop_column('thigh_cm')
        batch_op.drop_column('arm_cm')
        batch_op.drop_column('chest_cm')
        batch_op.drop_column('waist_cm')
