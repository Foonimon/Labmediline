"""0018 (A33 C11·C13 / A34 C14): 실무 팀장 역할 이력, 공용 메모리 승인, QC·Cal 물질/Lot, 공통 업무 활동.

추가형(add-only): 기존 행·열 의미 변경 없음. 기존 customer_notes 는 LEGACY_ACTIVE(지금처럼 표시).
운영 적용 전 Railway Postgres 백업 확보 필수(Owner).
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def fk(n, t, nullable=False):
    return sa.Column(n, UUID(as_uuid=True), sa.ForeignKey(t), nullable=nullable)


def ts(n, nullable=True, now=False):
    return sa.Column(n, sa.DateTime(timezone=True), nullable=nullable, **({"server_default": sa.func.now()} if now else {}))


def upgrade():
    # C11 실무 팀장 역할(ADMIN 과 독립, 이력 보존)
    op.create_table("user_practice_roles",
        sa.Column("role_id", UUID(as_uuid=True), primary_key=True),
        fk("org_id", "orgs.org_id"), fk("user_id", "users.user_id"),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("department_scope", sa.String(100)),
        fk("granted_by", "users.user_id"), ts("granted_at", False, True),
        fk("revoked_by", "users.user_id", True), ts("revoked_at"),
        sa.Column("reason", sa.Text),
        sa.CheckConstraint("role IN ('TEAM_LEAD')", name="ck_practice_role"))
    op.create_index("ix_practice_roles_active", "user_practice_roles", ["org_id", "user_id", "revoked_at"])

    # C11 공용 메모리 승인(기존 행은 LEGACY_ACTIVE)
    op.add_column("customer_notes", sa.Column("status", sa.String(20), nullable=False, server_default="LEGACY_ACTIVE"))
    op.add_column("customer_notes", fk("reviewed_by", "users.user_id", True))
    op.add_column("customer_notes", ts("reviewed_at"))
    op.add_column("customer_notes", sa.Column("review_reason", sa.Text))
    op.add_column("customer_notes", sa.Column("valid_until", sa.Date))
    op.create_check_constraint("ck_customer_note_status", "customer_notes",
                               "status IN ('PROPOSED','APPROVED','REJECTED','LEGACY_ACTIVE')")

    # C13 물질·Lot
    op.create_table("materials",
        sa.Column("material_id", UUID(as_uuid=True), primary_key=True),
        fk("org_id", "orgs.org_id"),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("manufacturer", sa.String(200), nullable=False, server_default=""),
        sa.Column("product_name", sa.String(200), nullable=False),
        sa.Column("lot_no", sa.String(100), nullable=False),
        sa.Column("level_or_point", sa.String(50), nullable=False, server_default=""),
        sa.Column("analyte", sa.String(100)),
        sa.Column("expires_on", sa.Date),
        fk("source_document_id", "documents.document_id", True),
        sa.Column("page_no", sa.Integer), sa.Column("source_row", sa.Integer),
        fk("created_by", "users.user_id"), ts("created_at", False, True),
        sa.CheckConstraint("kind IN ('CONTROL','CALIBRATOR','REAGENT')", name="ck_material_kind"),
        sa.UniqueConstraint("org_id", "kind", "manufacturer", "product_name", "lot_no", "level_or_point", name="uq_material"))
    op.create_table("record_materials",
        sa.Column("link_id", UUID(as_uuid=True), primary_key=True),
        fk("org_id", "orgs.org_id"),
        sa.Column("record_type", sa.String(10), nullable=False),
        sa.Column("record_id", UUID(as_uuid=True), nullable=False),
        fk("material_id", "materials.material_id"),
        sa.Column("role", sa.String(30)),
        sa.Column("source_ref", sa.String(200)),
        fk("created_by", "users.user_id"), ts("created_at", False, True),
        sa.CheckConstraint("record_type IN ('QC','CAL')", name="ck_record_material_type"),
        sa.UniqueConstraint("record_type", "record_id", "material_id", name="uq_record_material"))
    op.create_index("ix_record_materials_record", "record_materials", ["record_type", "record_id"])

    # C14 공통 업무 활동(A34)
    op.create_table("work_activities",
        sa.Column("activity_id", UUID(as_uuid=True), primary_key=True),
        fk("org_id", "orgs.org_id"),
        sa.Column("request_key", sa.String(100), nullable=False, unique=True),
        sa.Column("incident_ref_type", sa.String(30)), sa.Column("incident_ref_id", UUID(as_uuid=True)),
        fk("performer_user_id", "users.user_id"),
        sa.Column("performer_department", sa.String(100)),
        sa.Column("co_performer_ids", JSONB, nullable=False, server_default="[]"),
        sa.Column("occurred_on", sa.Date, nullable=False),
        ts("start_at"), ts("end_at"),
        sa.Column("duration_min", sa.Integer), sa.Column("travel_min", sa.Integer), sa.Column("wait_min", sa.Integer),
        fk("customer_id", "customers.customer_id", True),
        sa.Column("activity_type", sa.String(30), nullable=False),
        sa.Column("purpose", sa.Text), sa.Column("face_to_face", sa.Boolean),
        sa.Column("detail", sa.Text), sa.Column("action", sa.Text), sa.Column("result", sa.Text),
        sa.Column("progress_status", sa.String(20)), sa.Column("resolution_status", sa.String(20)),
        sa.Column("follow_up", sa.Text),
        sa.Column("confirmation_status", sa.String(20), nullable=False, server_default="DRAFT"),
        fk("confirmed_by", "users.user_id", True), ts("confirmed_at"),
        sa.Column("review_status", sa.String(20), nullable=False, server_default="PENDING_AI"),
        fk("source_session_id", "chat_sessions.session_id", True),
        sa.Column("source_message_ids", JSONB, nullable=False, server_default="[]"),
        sa.Column("source_attachment_ids", JSONB, nullable=False, server_default="[]"),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        ts("created_at", False, True), ts("updated_at", False, True),
        sa.CheckConstraint("confirmation_status IN ('DRAFT','CONFIRMED','CANCELLED')", name="ck_activity_confirm"),
        sa.CheckConstraint("review_status IN ('PENDING_AI','REVIEWED','FLAGGED')", name="ck_activity_review"),
        sa.CheckConstraint("end_at IS NULL OR start_at IS NULL OR end_at >= start_at", name="ck_activity_time"))
    op.create_index("ix_activities_org_date", "work_activities", ["org_id", "occurred_on"])
    op.create_index("ix_activities_performer", "work_activities", ["performer_user_id", "occurred_on"])
    op.create_table("work_activity_revisions",
        sa.Column("revision_id", UUID(as_uuid=True), primary_key=True),
        fk("activity_id", "work_activities.activity_id"),
        sa.Column("version", sa.Integer, nullable=False),
        fk("actor_id", "users.user_id"),
        sa.Column("before", JSONB), sa.Column("after", JSONB, nullable=False),
        sa.Column("note", sa.Text), ts("created_at", False, True),
        sa.UniqueConstraint("activity_id", "version", name="uq_activity_revision"))
    op.create_table("work_activity_links",
        fk("activity_id", "work_activities.activity_id"),
        sa.Column("target_type", sa.String(20), nullable=False),
        sa.Column("target_id", UUID(as_uuid=True), nullable=False),
        sa.PrimaryKeyConstraint("activity_id", "target_type", "target_id"),
        sa.CheckConstraint("target_type IN ('REPORT','EVENT','CONSULT','TASK','DEVICE','SALE')", name="ck_activity_link"))


def downgrade():
    bind = op.get_bind()
    for t in ("work_activities", "materials", "user_practice_roles"):
        if bind.execute(sa.text(f"select 1 from {t} limit 1")).first():
            raise RuntimeError(f"0018 contains rows in {t}; downgrade refused")
    if bind.execute(sa.text("select 1 from customer_notes where status <> 'LEGACY_ACTIVE' limit 1")).first():
        raise RuntimeError("0018 contains reviewed notes; downgrade refused")
    op.drop_table("work_activity_links")
    op.drop_table("work_activity_revisions")
    op.drop_table("work_activities")
    op.drop_table("record_materials")
    op.drop_table("materials")
    op.drop_constraint("ck_customer_notes_ck_customer_note_status", "customer_notes")  # naming convention 접두어
    for c in ("valid_until", "review_reason", "reviewed_at", "reviewed_by", "status"):
        op.drop_column("customer_notes", c)
    op.drop_table("user_practice_roles")
