"""direct apply routes: job boards only find jobs

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('jobs') as b:
        b.add_column(sa.Column('company_site', sa.String(), nullable=False, server_default=''))
        b.add_column(sa.Column('route', sa.String(), nullable=False, server_default=''))
        b.add_column(sa.Column('route_url', sa.String(), nullable=False, server_default=''))
        b.add_column(sa.Column('route_email', sa.String(), nullable=False, server_default=''))
        b.add_column(sa.Column('route_note', sa.String(), nullable=False, server_default=''))
        b.create_index('ix_jobs_route', ['route'])
    # LinkedIn, Seek and Indeed are only used to find jobs from now on
    op.execute("UPDATE directories SET mode = 'search' WHERE lower(name) IN ('linkedin', 'seek', 'indeed')")


def downgrade() -> None:
    with op.batch_alter_table('jobs') as b:
        b.drop_index('ix_jobs_route')
        for c in ('route_note', 'route_email', 'route_url', 'route', 'company_site'):
            b.drop_column(c)
