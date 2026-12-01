"""0019: 자산 대장 보류함 — DB 에 바로 넣지 못한 대장 행(거래처 미식별·S/N 없음/손상/중복·자사 보관)을 보관했다가,
직원이 필요할 때 AI 가 구조화해 DB 에 등록한다. 추가형(기존 행·열 변경 없음)."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("asset_ledger_holdings",
        sa.Column("holding_id", UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("orgs.org_id"), nullable=False),
        sa.Column("dedupe_key", sa.String(64), nullable=False),
        sa.Column("source_token", sa.String(32), nullable=False),
        sa.Column("ledger_row", sa.Integer, nullable=False),
        sa.Column("reason", sa.String(20), nullable=False),
        sa.Column("sn_raw", sa.String(200)), sa.Column("sn_issue", sa.String(200)),
        sa.Column("category", sa.String(100)), sa.Column("maker", sa.String(200)), sa.Column("model_raw", sa.String(300)),
        sa.Column("location", sa.String(300)), sa.Column("note", sa.String(300)),
        sa.Column("raw", JSONB, nullable=False, server_default="{}"),
        sa.Column("status", sa.String(12), nullable=False, server_default="HOLD"),
        sa.Column("resolved_device_id", UUID(as_uuid=True), sa.ForeignKey("devices.device_id")),
        sa.Column("resolved_by", UUID(as_uuid=True), sa.ForeignKey("users.user_id")),
        sa.Column("resolved_at", sa.DateTime(timezone=True)), sa.Column("resolution_note", sa.Text),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("users.user_id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("org_id", "dedupe_key", name="uq_asset_holding"),
        sa.CheckConstraint("status IN ('HOLD','RESOLVED','DISMISSED')", name="ck_asset_holding_status"))
    op.create_index("ix_asset_holdings_org_status", "asset_ledger_holdings", ["org_id", "status"])


def downgrade():
    if op.get_bind().execute(sa.text("select 1 from asset_ledger_holdings limit 1")).first():
        raise RuntimeError("0019 contains holdings; downgrade refused")
    op.drop_table("asset_ledger_holdings")
