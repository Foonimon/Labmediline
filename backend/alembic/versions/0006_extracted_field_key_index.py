"""extracted field key index

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-28 05:01:48.990317
"""
from alembic import op
import sqlalchemy as sa


revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # DUP-03(파일 내 중복) 조회용 — 필드명 + 대문자 정규값. 대량 Excel 성능(2026-11-28 실측) 개선. 데이터 변경 없음
    op.execute("CREATE INDEX IF NOT EXISTS ix_extracted_fields_key ON extracted_fields (field_name, upper(normalized_value))")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_extracted_fields_key")
