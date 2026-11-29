"""Shared practical work and personal briefing data. Additive; no legacy rows changed."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID,JSONB
revision="0015"
down_revision="0014"
branch_labels=None
depends_on=None

def ident(name):return sa.Column(name,UUID(as_uuid=True),primary_key=True)
def fk(name,target,nullable=False,unique=False):
    return sa.Column(name,UUID(as_uuid=True),sa.ForeignKey(target),nullable=nullable,unique=unique)
def stamp(name="created_at"):return sa.Column(name,sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False)
def upgrade():
    op.create_table("practical_tasks",ident("task_id"),fk("org_id","orgs.org_id"),fk("created_by","users.user_id"),
        fk("assignee_id","users.user_id",True),fk("customer_id","customers.customer_id",True),fk("device_id","devices.device_id",True),
        sa.Column("title",sa.String(200),nullable=False),sa.Column("description",sa.Text,nullable=False),
        sa.Column("kind",sa.String(20),nullable=False),sa.Column("department",sa.String(100),nullable=False),
        sa.Column("status",sa.String(20),nullable=False),sa.Column("priority",sa.String(20),nullable=False),
        sa.Column("planned_date",sa.Date),sa.Column("due_date",sa.Date),sa.Column("completed_at",sa.DateTime(timezone=True)),
        sa.Column("result",sa.Text,nullable=False),sa.Column("follow_up",sa.Text,nullable=False),
        fk("parent_task_id","practical_tasks.task_id",True),sa.Column("request_key",sa.String(100),nullable=False),
        sa.Column("revision",sa.Integer,nullable=False),stamp(),stamp("updated_at"),
        sa.UniqueConstraint("org_id","created_by","request_key",name="uq_practical_request"),
        sa.CheckConstraint("status IN ('OPEN','ASSIGNED','IN_PROGRESS','WAITING','FOLLOW_UP','COMPLETED','CANCELLED')",name="ck_practical_status"),
        sa.CheckConstraint("priority IN ('LOW','NORMAL','HIGH','URGENT')",name="ck_practical_priority"))
    op.create_index("ix_practical_owner_status","practical_tasks",["org_id","assignee_id","status"])
    op.create_table("practical_task_revisions",ident("revision_id"),fk("task_id","practical_tasks.task_id"),
        fk("actor_id","users.user_id"),sa.Column("revision",sa.Integer,nullable=False),sa.Column("snapshot",JSONB,nullable=False),stamp(),
        sa.UniqueConstraint("task_id","revision",name="uq_practical_revision"))
    op.create_table("practical_task_links",ident("link_id"),fk("task_id","practical_tasks.task_id"),
        fk("event_id","team_events.event_id",True,True),fk("report_id","service_reports.report_id",True,True),
        fk("consult_id","consultations.consult_id",True,True),fk("work_record_id","session_work_records.work_record_id",True,True),
        fk("created_by","users.user_id"),stamp(),
        sa.CheckConstraint("num_nonnulls(event_id,report_id,consult_id,work_record_id)=1",name="ck_practical_link_one"))
    op.create_index("ix_practical_link_task","practical_task_links",["task_id"])
    op.create_table("personal_agent_settings",fk("agent_id","agents.agent_id"),
        sa.Column("briefing_enabled",sa.Boolean,nullable=False),sa.Column("briefing_time",sa.String(5),nullable=False),
        sa.Column("reminder_enabled",sa.Boolean,nullable=False),sa.Column("suggestion_enabled",sa.Boolean,nullable=False),
        fk("chat_session_id","chat_sessions.session_id",True),stamp("updated_at"),sa.PrimaryKeyConstraint("agent_id"))
    op.create_table("personal_briefings",ident("briefing_id"),fk("agent_id","agents.agent_id"),
        fk("org_id","orgs.org_id"),fk("user_id","users.user_id"),sa.Column("briefing_date",sa.Date,nullable=False),
        sa.Column("scheduled_at",sa.DateTime(timezone=True),nullable=False),sa.Column("payload",JSONB,nullable=False),
        stamp("generated_at"),sa.Column("read_at",sa.DateTime(timezone=True)),
        sa.UniqueConstraint("agent_id","briefing_date",name="uq_personal_briefing_day"))
    op.create_index("ix_personal_briefing_owner","personal_briefings",["org_id","user_id","briefing_date"])

def downgrade():
    # No destructive downgrade after user data exists.
    for t in ("personal_briefings","personal_agent_settings","practical_task_links","practical_task_revisions","practical_tasks"):
        if op.get_bind().execute(sa.text(f"SELECT 1 FROM {t} LIMIT 1")).first():
            raise RuntimeError("0015 contains user data; downgrade refused")
    for t in ("personal_briefings","personal_agent_settings","practical_task_links","practical_task_revisions","practical_tasks"):
        op.drop_table(t)
