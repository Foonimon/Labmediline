"""mock model spec window

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-27 12:53:43.254957
"""
from alembic import op
import sqlalchemy as sa


revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 모의 모델 한도 제안값 조정(6000 → 12000): 도구 정의·근거·출력 예약만으로 6000 에 근접해 압축이 무의미했음(QA 발견). 여전히 PROPOSED.
    op.execute("""UPDATE model_specs SET context_window = 12000, note = note || ' · 2026-11-27 6000→12000 조정(고정 비용만으로 한도 근접, QA 발견)'
                  WHERE model_key = 'fixture-demo' AND context_window = 6000""")


def downgrade() -> None:
    op.execute("UPDATE model_specs SET context_window = 6000 WHERE model_key = 'fixture-demo' AND context_window = 12000")
