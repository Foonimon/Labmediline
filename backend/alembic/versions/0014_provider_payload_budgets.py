"""Proposed local safety budgets; vendor limits and token counts unverified."""
from alembic import op
import sqlalchemy as sa
revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

def upgrade():
    op.execute(sa.text("""INSERT INTO model_specs
      (model_key,provider,context_window,max_output_tokens,compaction_ratio,token_counter,is_mock,spec_status,note)
      VALUES
      ('gemini-3.8-flash','test_gemini',65536,4000,0.70,'UTF8_BYTES_ESTIMATE',true,'PROPOSED','Local safety budget; vendor context/tokenizer NOT verified'),
      ('gemini-3.6-flash','test_gemini',65536,4000,0.70,'UTF8_BYTES_ESTIMATE',true,'PROPOSED','Local safety budget; vendor context/tokenizer NOT verified'),
      ('gemini-3.5-flash-lite','test_gemini',32768,4000,0.70,'UTF8_BYTES_ESTIMATE',true,'PROPOSED','Local safety budget; vendor context/tokenizer NOT verified'),
      ('gemini-flash-lite-latest','test_gemini',32768,4000,0.70,'UTF8_BYTES_ESTIMATE',true,'PROPOSED','Local safety budget; alias must be reverified before live use')
      ON CONFLICT(model_key) DO NOTHING"""))

def downgrade():
    # Preserve existing or operator-edited model specifications.
    op.execute(sa.text("""DELETE FROM model_specs WHERE provider='test_gemini'
       AND model_key IN ('gemini-3.8-flash','gemini-3.6-flash','gemini-3.5-flash-lite','gemini-flash-lite-latest')
       AND spec_status='PROPOSED' AND token_counter='UTF8_BYTES_ESTIMATE'
       AND note IN ('Local safety budget; vendor context/tokenizer NOT verified','Local safety budget; alias must be reverified before live use')
       AND max_output_tokens=4000 AND compaction_ratio=0.70
       AND ((model_key IN ('gemini-3.8-flash','gemini-3.6-flash') AND context_window=65536)
       OR (model_key IN ('gemini-3.5-flash-lite','gemini-flash-lite-latest') AND context_window=32768))"""))
