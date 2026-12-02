"""hiring signals, graduate program calendar, recruitment agencies, undo window on sends

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa


revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('outreach') as b:
        b.add_column(sa.Column('send_after', sa.DateTime(), nullable=True))
    op.create_table(
        'signals',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('key', sa.String(), nullable=False, unique=True),
        sa.Column('company', sa.String(), nullable=False, server_default=''),
        sa.Column('kind', sa.String(), nullable=False, server_default=''),
        sa.Column('title', sa.Text(), nullable=False, server_default=''),
        sa.Column('url', sa.String(), nullable=False, server_default=''),
        sa.Column('source', sa.String(), nullable=False, server_default=''),
        sa.Column('published_at', sa.DateTime(), nullable=True),
        sa.Column('score', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('why', sa.Text(), nullable=False, server_default=''),
        sa.Column('domain', sa.String(), nullable=False, server_default=''),
        sa.Column('email', sa.String(), nullable=False, server_default=''),
        sa.Column('careers_url', sa.String(), nullable=False, server_default=''),
        sa.Column('outreach_id', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(), nullable=False, server_default='new'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_signals_company', 'signals', ['company'])
    op.create_index('ix_signals_status', 'signals', ['status'])
    op.create_table(
        'grad_programs',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(), nullable=False, unique=True),
        sa.Column('org', sa.String(), nullable=False, server_default=''),
        sa.Column('group', sa.String(), nullable=False, server_default=''),
        sa.Column('url', sa.String(), nullable=False, server_default=''),
        sa.Column('opens', sa.String(), nullable=False, server_default=''),
        sa.Column('closes', sa.String(), nullable=False, server_default=''),
        sa.Column('confirmed', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('eligibility', sa.String(), nullable=False, server_default=''),
        sa.Column('streams', sa.String(), nullable=False, server_default=''),
        sa.Column('status', sa.String(), nullable=False, server_default='watching'),
        sa.Column('job_id', sa.Integer(), nullable=True),
        sa.Column('page_state', sa.String(), nullable=False, server_default=''),
        sa.Column('checked_at', sa.DateTime(), nullable=True),
        sa.Column('reminded_for', sa.String(), nullable=False, server_default=''),
        sa.Column('notes', sa.Text(), nullable=False, server_default=''),
    )
    op.create_table(
        'agencies',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(), nullable=False, unique=True),
        sa.Column('focus', sa.String(), nullable=False, server_default=''),
        sa.Column('url', sa.String(), nullable=False, server_default=''),
        sa.Column('search_url', sa.String(), nullable=False, server_default=''),
        sa.Column('registered_at', sa.DateTime(), nullable=True),
        sa.Column('consultant', sa.String(), nullable=False, server_default=''),
        sa.Column('consultant_email', sa.String(), nullable=False, server_default=''),
        sa.Column('refresh_days', sa.Integer(), nullable=False, server_default='30'),
        sa.Column('last_update_at', sa.DateTime(), nullable=True),
        sa.Column('directory_id', sa.Integer(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=False, server_default=''),
        sa.Column('enabled', sa.Boolean(), nullable=False, server_default=sa.true()),
    )


def downgrade() -> None:
    op.drop_table('agencies')
    op.drop_table('grad_programs')
    op.drop_index('ix_signals_status', 'signals')
    op.drop_index('ix_signals_company', 'signals')
    op.drop_table('signals')
    with op.batch_alter_table('outreach') as b:
        b.drop_column('send_after')
