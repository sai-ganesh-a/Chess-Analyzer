"""add eval_cp_before and eval_mate_before to moves

Revision ID: e1a2b3c4d5e6
Revises: d4e8f12a9b3c
Create Date: 2026-11-29 21:25:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'e1a2b3c4d5e6'
down_revision = 'd4e8f12a9b3c'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('moves', schema=None) as batch_op:
        batch_op.add_column(sa.Column('eval_cp_before', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('eval_mate_before', sa.Integer(), nullable=True))


def downgrade():
    with op.batch_alter_table('moves', schema=None) as batch_op:
        batch_op.drop_column('eval_mate_before')
        batch_op.drop_column('eval_cp_before')
