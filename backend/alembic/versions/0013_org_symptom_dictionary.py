"""N10: organization-scoped symptom dictionary PK, preserve all rows.

Revision ID: 0013
Revises: 0012
"""
from alembic import op
import sqlalchemy as sa

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("pk_symptom_codes", "symptom_codes", type_="primary")
    op.create_primary_key("pk_symptom_codes", "symptom_codes", ["code", "org_id"])


def downgrade():
    # Downgrading after multi-org use cannot safely restore the global PK.
    duplicate = op.get_bind().execute(sa.text(
        "SELECT 1 FROM symptom_codes GROUP BY code HAVING count(*) > 1 LIMIT 1"
    )).scalar()
    if duplicate:
        raise RuntimeError("N10 downgrade blocked: organization-specific codes would collide; no rows removed")
    op.drop_constraint("pk_symptom_codes", "symptom_codes", type_="primary")
    op.create_primary_key("pk_symptom_codes", "symptom_codes", ["code"])
