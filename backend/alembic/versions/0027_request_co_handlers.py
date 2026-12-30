"""0027: 온라인 접수 공동 담당자(Owner 2026-12-30) — 주담당(handled_by, 접수 뒤에는 콜 담당자) 외 직원 목록. 추가형, 이전 신청은 빈 목록."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("service_requests", sa.Column("co_handlers", postgresql.JSONB(), nullable=False, server_default="[]"))


def downgrade():
    op.drop_column("service_requests", "co_handlers")
