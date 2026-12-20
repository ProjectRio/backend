"""Add client_announcement, the popups the client shows at launch

Revision ID: c4d8e2a6f913
Revises: a7c3e9f10b24
Create Date: 2026-12-19

"""
from alembic import op
import sqlalchemy as sa


revision = 'c4d8e2a6f913'
down_revision = 'a7c3e9f10b24'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'client_announcement',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('active', sa.Boolean(), nullable=False),
        sa.Column('min_version', sa.String(length=20), nullable=True),
        sa.Column('max_version', sa.String(length=20), nullable=True),
        sa.Column('starts_at', sa.Integer(), nullable=True),
        sa.Column('expires_at', sa.Integer(), nullable=True),
        sa.Column('action', sa.String(length=30), nullable=True),
        sa.Column('date_created', sa.Integer(), nullable=False),
        sa.Column('created_by', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['created_by'], ['rio_user.id']),
        sa.PrimaryKeyConstraint('id'),
    )


def downgrade():
    op.drop_table('client_announcement')
