"""0021: 장비별 시약 PARAMETER(Owner 2026-12-18 — 구조만 먼저). 추가형(기존 표 변경 없음).

- reagent_parameter_sets: 장비 모델 × 검사 항목 × 시약 × 버전 = 파라미터 묶음 1개. 원본(엑셀 매뉴얼 시트) 추적, 상태(제안→사용→대체/무효).
  같은 모델·항목·시약에 '사용 중(ACTIVE)' 묶음은 1개만(부분 고유 색인). 새 버전은 이전 묶음을 SUPERSEDED 로 남긴다(삭제 없음).
- reagent_parameters: 묶음 안 항목 1줄(이름·원문 값·숫자 값·단위·원본 행/열). 원문 값(value_text)을 항상 보존한다.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("reagent_parameter_sets",
        sa.Column("set_id", UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("orgs.org_id"), nullable=False),
        sa.Column("model_id", UUID(as_uuid=True), sa.ForeignKey("equipment_models.model_id")),
        sa.Column("model_name", sa.String(100), nullable=False),
        sa.Column("manufacturer", sa.String(100)),
        sa.Column("test_item", sa.String(100), nullable=False),
        sa.Column("reagent_name", sa.String(200), nullable=False, server_default=""),
        sa.Column("reagent_maker", sa.String(100)),
        sa.Column("catalog_no", sa.String(100)),
        sa.Column("parameter_version", sa.String(50)),
        sa.Column("effective_from", sa.Date),
        sa.Column("status", sa.String(12), nullable=False, server_default="PROPOSED"),
        sa.Column("supersedes_set_id", UUID(as_uuid=True), sa.ForeignKey("reagent_parameter_sets.set_id")),
        sa.Column("source_knowledge_id", UUID(as_uuid=True), sa.ForeignKey("knowledge_documents.knowledge_id")),
        sa.Column("source_document_id", UUID(as_uuid=True), sa.ForeignKey("documents.document_id")),
        sa.Column("source_sheet", sa.String(120)),
        sa.Column("source_page", sa.Integer),
        sa.Column("note", sa.Text),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("users.user_id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("approved_by", UUID(as_uuid=True), sa.ForeignKey("users.user_id")),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('PROPOSED','ACTIVE','SUPERSEDED','VOID')", name="ck_reagent_set_status"),
        sa.CheckConstraint("status <> 'ACTIVE' OR approved_at IS NOT NULL", name="ck_reagent_set_active_approved"))
    op.create_index("ix_reagent_set_lookup", "reagent_parameter_sets", ["org_id", "model_name", "test_item", "status"])
    op.create_index("ix_reagent_set_model", "reagent_parameter_sets", ["model_id"])
    op.create_index("ix_reagent_set_source", "reagent_parameter_sets", ["source_document_id", "source_sheet"])
    op.create_index("uq_reagent_set_active", "reagent_parameter_sets",
                    ["org_id", sa.text("lower(model_name)"), sa.text("lower(test_item)"), sa.text("lower(reagent_name)")],
                    unique=True, postgresql_where=sa.text("status = 'ACTIVE'"))
    op.create_table("reagent_parameters",
        sa.Column("param_id", UUID(as_uuid=True), primary_key=True),
        sa.Column("set_id", UUID(as_uuid=True), sa.ForeignKey("reagent_parameter_sets.set_id"), nullable=False),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("orgs.org_id"), nullable=False),
        sa.Column("seq", sa.Integer, nullable=False),
        sa.Column("section", sa.String(100)),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("value_text", sa.Text, nullable=False),
        sa.Column("value_num", sa.Numeric(18, 6)),
        sa.Column("unit", sa.String(40)),
        sa.Column("source_row", sa.Integer),
        sa.Column("source_col", sa.String(10)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("set_id", "seq", name="uq_reagent_param_seq"))
    op.create_index("ix_reagent_param_set", "reagent_parameters", ["set_id"])
    op.create_index("ix_reagent_param_name", "reagent_parameters", ["org_id", "name"])


def downgrade():
    op.drop_table("reagent_parameters")
    op.drop_table("reagent_parameter_sets")
