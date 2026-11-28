"""team dashboard: members and shared events

Revision ID: 0012
Revises: 0011
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None

U = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        'team_members',
        sa.Column('member_id', U, primary_key=True),
        sa.Column('org_id', U, sa.ForeignKey('orgs.org_id'), nullable=False),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('title', sa.String(50), nullable=False, server_default=''),
        sa.Column('user_id', U, sa.ForeignKey('users.user_id')),
        sa.Column('color', sa.String(20), nullable=False, server_default=''),
        sa.Column('sort_order', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        'team_events',
        sa.Column('event_id', U, primary_key=True),
        sa.Column('org_id', U, sa.ForeignKey('orgs.org_id'), nullable=False),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('note', sa.Text(), nullable=False, server_default=''),
        sa.Column('kind', sa.String(20), nullable=False, server_default='TASK'),
        sa.Column('start_date', sa.Date()),
        sa.Column('end_date', sa.Date()),
        sa.Column('start_time', sa.String(5), nullable=False, server_default=''),
        sa.Column('assignee_ids', postgresql.JSONB(), nullable=False, server_default='[]'),
        sa.Column('customer_id', U, sa.ForeignKey('customers.customer_id')),
        sa.Column('status', sa.String(20), nullable=False, server_default='TODO'),
        sa.Column('created_by', U, sa.ForeignKey('users.user_id'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True)),
        sa.Column('active', sa.Boolean(), nullable=False, server_default='true'),
    )
    op.create_index('ix_team_events_org_date', 'team_events', ['org_id', 'start_date'])


def downgrade() -> None:
    op.drop_index('ix_team_events_org_date', table_name='team_events')
    op.drop_table('team_events')
    op.drop_table('team_members')
