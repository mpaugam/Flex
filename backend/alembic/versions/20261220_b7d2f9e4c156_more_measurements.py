"""more tape measurements, left and right, skinfolds and conditions

Revision ID: b7d2f9e4c156
Revises: a1c4e7f2d903
Create Date: 2026-12-20 19:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b7d2f9e4c156'
down_revision: Union[str, Sequence[str], None] = 'a1c4e7f2d903'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_NUMBERS = (
    'neck_cm',
    'shoulders_cm',
    'hips_cm',
    'abdomen_cm',
    'arm_left_cm',
    'arm_right_cm',
    'forearm_left_cm',
    'forearm_right_cm',
    'thigh_left_cm',
    'thigh_right_cm',
    'calf_left_cm',
    'calf_right_cm',
    'skinfold_abdominal_mm',
    'skinfold_suprailiac_mm',
    'skinfold_thigh_mm',
)


def upgrade() -> None:
    """Upgrade schema: plain ADD COLUMN only, no table rebuild (see env.py).

    arm_cm and thigh_cm stay as they are ("side not specified"): no value is moved to a side."""
    for name in NEW_NUMBERS:
        op.add_column('entries', sa.Column(name, sa.Float(), nullable=True))
    op.add_column('entries', sa.Column('conditions', sa.String(length=16), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('entries', schema=None) as batch_op:
        batch_op.drop_column('conditions')
        for name in reversed(NEW_NUMBERS):
            batch_op.drop_column(name)
