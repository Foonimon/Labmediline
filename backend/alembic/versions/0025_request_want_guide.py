"""0025: 신청자가 'AI 사전 안내 받기'를 골랐는지(Owner 2026-12-23). 추가형 — 이전 신청은 받지 않음."""
from alembic import op
import sqlalchemy as sa

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("service_requests", sa.Column("want_guide", sa.Boolean(), nullable=False, server_default="false"))


def downgrade():
    op.drop_column("service_requests", "want_guide")
