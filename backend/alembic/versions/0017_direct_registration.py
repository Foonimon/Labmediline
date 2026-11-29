"""A32: direct registration is not an approval. Existing rows unchanged."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB
revision="0017"
down_revision="0016"
branch_labels=None
depends_on=None

def fk(n,t,nullable=False):
    return sa.Column(n,UUID(as_uuid=True),sa.ForeignKey(t),nullable=nullable)

def upgrade():
    op.alter_column("service_reports","approved_by",existing_type=UUID(as_uuid=True),nullable=True)
    op.alter_column("service_reports","approved_at",existing_type=sa.DateTime(timezone=True),nullable=True)
    op.create_table("record_registrations",
        fk("candidate_id","record_candidates.candidate_id"),
        fk("org_id","orgs.org_id"),fk("customer_id","customers.customer_id"),
        fk("device_id","devices.device_id",True),fk("registered_by","users.user_id"),
        fk("session_id","chat_sessions.session_id",True),
        fk("report_id","service_reports.report_id",True),fk("qc_id","qc_results.qc_id",True),
        fk("cal_id","cal_events.cal_id",True),fk("work_record_id","session_work_records.work_record_id",True),
        fk("basic_case_id","validation_cases.case_id"),
        sa.Column("version",sa.Integer,nullable=False),
        sa.Column("review_status",sa.String(30),nullable=False),
        sa.Column("source_digest",sa.String(64),nullable=False),
        sa.Column("registered_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.PrimaryKeyConstraint("candidate_id"),sa.UniqueConstraint("report_id"),sa.UniqueConstraint("qc_id"),sa.UniqueConstraint("cal_id"),
        sa.CheckConstraint("num_nonnulls(report_id,qc_id,cal_id)=1",name="ck_registration_target"),
        sa.CheckConstraint("review_status IN ('PENDING_AI','REVIEW_REQUIRED','AI_REVIEWED','CORRECTED')",name="ck_registration_review"),
        sa.CheckConstraint("version>=1",name="ck_registration_version"))
    op.create_index("ix_registration_org_review","record_registrations",["org_id","review_status","registered_at"])
def downgrade():
    if op.get_bind().execute(sa.text("select 1 from record_registrations limit 1")).first():
        raise RuntimeError("0017 contains direct records; downgrade refused")
    if op.get_bind().execute(sa.text("select 1 from service_reports where approved_by is null or approved_at is null limit 1")).first():
        raise RuntimeError("0017 contains unapproved reports; downgrade refused")
    op.drop_table("record_registrations")
    op.alter_column("service_reports","approved_at",existing_type=sa.DateTime(timezone=True),nullable=False)
    op.alter_column("service_reports","approved_by",existing_type=UUID(as_uuid=True),nullable=False)
