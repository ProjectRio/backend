"""Add team logos to the game table

Rio 2.3.0 clients write "Away Logo" and "Home Logo" into the stat file. Games
from older clients take them from their ongoing game row when it exists. Both
columns are nullable: games stored before this have no logos.

Revision ID: c8d1e4f2a9b6
Revises: a7c3e9f10b24
Create Date: 2026-12-19

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'c8d1e4f2a9b6'
down_revision = 'a7c3e9f10b24'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('game', schema=None) as batch_op:
        batch_op.add_column(sa.Column('away_logo', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('home_logo', sa.Integer(), nullable=True))


def downgrade():
    with op.batch_alter_table('game', schema=None) as batch_op:
        batch_op.drop_column('home_logo')
        batch_op.drop_column('away_logo')
