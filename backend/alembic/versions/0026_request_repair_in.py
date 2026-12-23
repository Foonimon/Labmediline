"""0026: 온라인 접수의 '입고수리' 표시(Owner 2026-12-23) — 표시한 때와 직원. 추가형, 이전 신청은 표시 없음."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("service_requests", sa.Column("repair_in_at", sa.DateTime(timezone=True)))
    op.add_column("service_requests", sa.Column("repair_in_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id")))


def downgrade():
    op.drop_column("service_requests", "repair_in_by")
    op.drop_column("service_requests", "repair_in_at")
