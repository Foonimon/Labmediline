"""0022: 거래처 온라인 점검 신청(Owner 2026-12-23 '온라인 접수 만들기'). 추가형(기존 표 변경 없음).

- service_requests: 로그인 없는 공개 화면에서 거래처가 낸 신청 1건. 직원이 맡고(CLAIMED) 접수(ACCEPTED)하면 기존 콜(practical_tasks)에 연결된다.
- 신청 내용만으로 거래처·장비 정본을 만들지 않는다(기관명·모델·S/N 은 적힌 그대로 보관, 연결은 직원이 확정).
- 연락처·사진은 보유 기간이 지나면 비운다(purged_at).
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("service_requests",
        sa.Column("request_id", UUID(as_uuid=True), primary_key=True),
        sa.Column("request_no", sa.BigInteger, sa.Identity(), nullable=False, unique=True),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("orgs.org_id"), nullable=False),
        sa.Column("client_key", sa.String(64), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="NEW"),
        sa.Column("hospital", sa.String(200), nullable=False),
        sa.Column("department", sa.String(100), nullable=False, server_default=""),
        sa.Column("requester", sa.String(100), nullable=False),
        sa.Column("phone", sa.String(30), nullable=False),
        sa.Column("email", sa.String(254), nullable=False, server_default=""),
        sa.Column("address", sa.String(300), nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("serial_no", sa.String(100), nullable=False),
        sa.Column("location", sa.String(100), nullable=False, server_default=""),
        sa.Column("error_code", sa.String(100), nullable=False, server_default=""),
        sa.Column("category", sa.String(12), nullable=False),
        sa.Column("device_state", sa.String(12), nullable=False),
        sa.Column("occurred", sa.String(100), nullable=False, server_default=""),
        sa.Column("symptom", sa.Text, nullable=False),
        sa.Column("tried", sa.Text, nullable=False, server_default=""),
        sa.Column("visit1_date", sa.Date, nullable=False),
        sa.Column("visit1_part", sa.String(2), nullable=False),
        sa.Column("visit2_date", sa.Date),
        sa.Column("visit2_part", sa.String(2)),
        sa.Column("visit_note", sa.String(300), nullable=False, server_default=""),
        sa.Column("photos", JSONB, nullable=False, server_default="[]"),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("call_id", UUID(as_uuid=True), sa.ForeignKey("practical_tasks.task_id"), unique=True),
        sa.Column("handled_by", UUID(as_uuid=True), sa.ForeignKey("users.user_id")),
        sa.Column("handled_at", sa.DateTime(timezone=True)),
        sa.Column("reject_reason", sa.String(300)),
        sa.Column("purged_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("org_id", "client_key", name="uq_service_request_key"),
        sa.CheckConstraint("status IN ('NEW','CLAIMED','ACCEPTED','REJECTED')", name="ck_service_request_status"),
        sa.CheckConstraint("status <> 'ACCEPTED' OR call_id IS NOT NULL", name="ck_service_request_call"),
        sa.CheckConstraint("status <> 'CLAIMED' OR handled_by IS NOT NULL", name="ck_service_request_claim"))
    op.create_index("ix_service_request_list", "service_requests", ["org_id", "status", "created_at"])


def downgrade():
    op.drop_table("service_requests")
