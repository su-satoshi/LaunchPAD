"""human-check blockers, reply tracking on outreach, interview practice sessions

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('queue_items') as b:
        b.add_column(sa.Column('blocker', sa.String(), nullable=False, server_default=''))
    with op.batch_alter_table('outreach') as b:
        b.add_column(sa.Column('thread_ref', sa.String(), nullable=False, server_default=''))
        b.add_column(sa.Column('reply_count', sa.Integer(), nullable=False, server_default='0'))
        b.add_column(sa.Column('last_reply_at', sa.DateTime(), nullable=True))
        b.add_column(sa.Column('replies', sa.JSON(), nullable=False, server_default='[]'))
        b.add_column(sa.Column('replies_seen', sa.Integer(), nullable=False, server_default='0'))
        b.add_column(sa.Column('checked_at', sa.DateTime(), nullable=True))
        b.add_column(sa.Column('auto', sa.Boolean(), nullable=False, server_default=sa.false()))
        b.add_column(sa.Column('post_author', sa.String(), nullable=False, server_default=''))
        b.add_column(sa.Column('post_text', sa.Text(), nullable=False, server_default=''))
    op.create_table(
        'interview_sessions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('job_id', sa.Integer(), nullable=True),
        sa.Column('audience', sa.String(), nullable=False),
        sa.Column('turns', sa.JSON(), nullable=False),
        sa.Column('score', sa.Float(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['job_id'], ['jobs.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_interview_sessions_job_id', 'interview_sessions', ['job_id'])


def downgrade() -> None:
    op.drop_index('ix_interview_sessions_job_id', 'interview_sessions')
    op.drop_table('interview_sessions')
    with op.batch_alter_table('outreach') as b:
        for c in ('post_text', 'post_author', 'auto', 'checked_at', 'replies_seen', 'replies', 'last_reply_at',
                  'reply_count', 'thread_ref'):
            b.drop_column(c)
    with op.batch_alter_table('queue_items') as b:
        b.drop_column('blocker')
