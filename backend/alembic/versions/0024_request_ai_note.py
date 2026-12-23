"""0024: 온라인 점검 신청의 Hermes 사전 검토 메모(Owner 2026-12-23). 추가형 — 이전 신청은 비어 있다."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("service_requests", sa.Column("ai_note", JSONB))


def downgrade():
    op.drop_column("service_requests", "ai_note")
