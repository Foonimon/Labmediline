"""A27 source-bound visit constraints and explicit event planning metadata."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID,JSONB
revision="0016"
down_revision="0015"
branch_labels=None
depends_on=None

def fk(n,t,nullable=False):return sa.Column(n,UUID(as_uuid=True),sa.ForeignKey(t),nullable=nullable)
def stamp(n):return sa.Column(n,sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False)
def upgrade():
    op.create_table("visit_constraints",sa.Column("rule_id",UUID(as_uuid=True),primary_key=True),
        fk("org_id","orgs.org_id"),fk("customer_id","customers.customer_id"),fk("source_note_id","customer_notes.note_id"),
        sa.Column("source_hash",sa.String(64),nullable=False),sa.Column("source_text",sa.Text,nullable=False),
        sa.Column("kind",sa.String(20),nullable=False),sa.Column("daypart",sa.String(20),nullable=False),
        sa.Column("weekdays",JSONB,nullable=False),sa.Column("valid_from",sa.Date),sa.Column("valid_until",sa.Date),
        sa.Column("status",sa.String(20),nullable=False),fk("created_by","users.user_id"),
        fk("approved_by","users.user_id",True),fk("memory_version_id","memory_versions.memory_version_id",True),
        fk("supersedes_id","visit_constraints.rule_id",True),stamp("created_at"),stamp("updated_at"),
        sa.CheckConstraint("kind IN ('FORBID','PREFER','ALLOW_ONLY')",name="ck_visit_kind"),
        sa.CheckConstraint("daypart IN ('MORNING','AFTERNOON','ALL')",name="ck_visit_part"),
        sa.CheckConstraint("status IN ('DRAFT','APPROVED','RETIRED')",name="ck_visit_status"),
        sa.CheckConstraint("valid_from IS NULL OR valid_until IS NULL OR valid_from<=valid_until",name="ck_visit_dates"),
        sa.CheckConstraint("status!='APPROVED' OR (approved_by IS NOT NULL AND memory_version_id IS NOT NULL)",name="ck_visit_approval"))
    op.create_index("ix_visit_customer_status","visit_constraints",["org_id","customer_id","status"])
    op.create_table("event_planning",fk("event_id","team_events.event_id"),
        sa.Column("duration_minutes",sa.Integer,nullable=False),sa.Column("movable",sa.Boolean,nullable=False),
        sa.Column("confirmed_appointment",sa.Boolean,nullable=False),fk("updated_by","users.user_id"),stamp("updated_at"),
        sa.PrimaryKeyConstraint("event_id"),sa.CheckConstraint("duration_minutes BETWEEN 1 AND 1440",name="ck_event_duration"))
def downgrade():
    for t in ("event_planning","visit_constraints"):
        if op.get_bind().execute(sa.text(f"select 1 from {t} limit 1")).first():
            raise RuntimeError("0016 contains records; downgrade refused")
    op.drop_table("event_planning")
    op.drop_table("visit_constraints")
