"""0023: 온라인 점검 신청에 '사전 방문 필요 여부'(Owner 2026-12-23). 추가형 — 이전 신청은 비어 있다(묻지 않았음)."""
from alembic import op
import sqlalchemy as sa

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("service_requests", sa.Column("pre_visit", sa.String(3)))
    op.create_check_constraint("ck_service_request_pre_visit", "service_requests", "pre_visit IN ('YES','NO')")


def downgrade():
    op.drop_constraint("ck_service_request_pre_visit", "service_requests")
    op.drop_column("service_requests", "pre_visit")
