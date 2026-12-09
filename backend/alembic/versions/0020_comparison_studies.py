"""0020: 장비 비교검사(Hermes 판독 → 관리자 승인)(타 기관·원내 결과 비교) — 업로드 시트의 열 매핑 결과를 구조화해 저장. 추가형(기존 표 변경 없음).
환자 이름 등 개인정보는 저장하지 않는다(검체는 '검체 1'처럼 시트 안 순번으로만 구분)."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("comparison_studies",
        sa.Column("study_id", UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("orgs.org_id"), nullable=False),
        sa.Column("document_id", UUID(as_uuid=True), sa.ForeignKey("documents.document_id")),
        sa.Column("mapping_id", UUID(as_uuid=True), sa.ForeignKey("import_mappings.mapping_id")),
        sa.Column("sheet_name", sa.String(120)),
        sa.Column("sample_no", sa.Integer, nullable=False, server_default="1"),
        sa.Column("sample_label", sa.String(60), nullable=False),
        sa.Column("title", sa.String(300)),
        sa.Column("external_lab", sa.String(100)),
        sa.Column("instrument", sa.String(200)),
        sa.Column("customer_id", UUID(as_uuid=True), sa.ForeignKey("customers.customer_id")),
        sa.Column("device_id", UUID(as_uuid=True), sa.ForeignKey("devices.device_id")),
        sa.Column("study_date", sa.Date),
        sa.Column("status", sa.String(12), nullable=False, server_default="PROPOSED"),
        sa.Column("reader", sa.String(12), nullable=False, server_default="MAPPING"),
        sa.Column("reader_note", sa.Text),
        sa.Column("approved_by", UUID(as_uuid=True), sa.ForeignKey("users.user_id")),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("review_note", sa.Text),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("users.user_id")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('PROPOSED','ACTIVE','REJECTED','VOID')", name="ck_comparison_status"),
        sa.CheckConstraint("reader IN ('MAPPING','HERMES')", name="ck_comparison_reader"))
    op.create_index("ix_comparison_org_status", "comparison_studies", ["org_id", "status", "created_at"])
    op.create_index("ix_comparison_doc", "comparison_studies", ["document_id", "sheet_name"])
    op.create_table("comparison_results",
        sa.Column("result_id", UUID(as_uuid=True), primary_key=True),
        sa.Column("study_id", UUID(as_uuid=True), sa.ForeignKey("comparison_studies.study_id"), nullable=False),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("orgs.org_id"), nullable=False),
        sa.Column("seq", sa.Integer, nullable=False),
        sa.Column("source_row", sa.Integer),
        sa.Column("instrument", sa.String(200)),
        sa.Column("analyte", sa.String(200), nullable=False),
        sa.Column("hl_flag", sa.String(20)), sa.Column("dp_flag", sa.String(20)),
        sa.Column("external_raw", sa.String(60)), sa.Column("external_value", sa.Numeric(18, 6)),
        sa.Column("internal_raw", sa.String(60)), sa.Column("internal_value", sa.Numeric(18, 6)),
        sa.Column("unit", sa.String(40)),
        sa.Column("reference_raw", sa.String(80)),
        sa.Column("reference_low", sa.Numeric(18, 6)), sa.Column("reference_high", sa.Numeric(18, 6)),
        sa.Column("diff", sa.Numeric(18, 6)), sa.Column("diff_pct", sa.Numeric(18, 4)),
        sa.Column("external_in_range", sa.Boolean), sa.Column("internal_in_range", sa.Boolean),
        sa.UniqueConstraint("study_id", "seq", name="uq_comparison_result_seq"))
    op.create_index("ix_comparison_result_analyte", "comparison_results", ["org_id", "analyte"])


def downgrade():
    op.drop_table("comparison_results")
    op.drop_table("comparison_studies")
