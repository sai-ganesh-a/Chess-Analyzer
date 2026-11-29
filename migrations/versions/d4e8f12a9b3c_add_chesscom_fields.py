"""add chesscom username and sync fields to users and games

Revision ID: d4e8f12a9b3c
Revises: c288786fdbfd
Create Date: 2026-11-06 22:30:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'd4e8f12a9b3c'
down_revision = 'c288786fdbfd'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('chess_com_username', sa.String(length=80), nullable=True))
        batch_op.add_column(sa.Column('last_synced_at', sa.DateTime(), nullable=True))
        batch_op.create_index(batch_op.f('ix_users_chess_com_username'), ['chess_com_username'], unique=False)

    with op.batch_alter_table('games', schema=None) as batch_op:
        batch_op.add_column(sa.Column('time_control', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('game_url', sa.String(length=500), nullable=True))
        batch_op.create_index(batch_op.f('ix_games_game_url'), ['game_url'], unique=False)


def downgrade():
    with op.batch_alter_table('games', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_games_game_url'))
        batch_op.drop_column('game_url')
        batch_op.drop_column('time_control')

    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_users_chess_com_username'))
        batch_op.drop_column('last_synced_at')
        batch_op.drop_column('chess_com_username')

