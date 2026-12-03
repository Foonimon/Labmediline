"""P1-T8 S4 SR 원본 쪽 앵커 — 설계 SQL(조사·Backfill·제약). 운영 migration 0020 은 백업 확보 + Owner 승인 후에만.
조사(SURVEY_SQL)는 읽기 전용이라 운영 조회(ops_readonly)에서도 쓴다. 계보 키 규칙은 app.candidates._cand_page/_norm_page 와 같다."""

UPGRADE_SQL = """
CREATE TABLE sr_source_anchors (
    anchor_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(org_id),
    anchor varchar(200) NOT NULL,
    lineage_id uuid NOT NULL,
    document_id uuid NOT NULL REFERENCES documents(document_id),
    source_page integer,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_sr_anchor UNIQUE (org_id, anchor),
    CONSTRAINT uq_sr_anchor_lineage UNIQUE (lineage_id)
);
"""
DOWNGRADE_GUARD_SQL = "select 1 from sr_source_anchors limit 1"
DOWNGRADE_SQL = "DROP TABLE sr_source_anchors"

# 후보 → 앵커. 계보 키 규칙은 app.candidates._cand_page/_norm_page 와 같다.
ANCHOR_CTE = """
with c as (
  select rc.org_id, rc.lineage_id, rc.document_id, d.sha256,
         coalesce((rc.identification->>'source_page')::int, (rc.identification->'transcript'->>'slide')::int,
                  case when coalesce(d.page_count, 1) = 1 then 1 end) as page
  from record_candidates rc join documents d on d.document_id = rc.document_id
  where rc.record_type = 'SERVICE_REPORT' and rc.source_type = 'DOCUMENT' and rc.status <> 'REJECTED'
), a as (
  select distinct org_id, lineage_id, document_id, page,
         case when page is null then 'docwhole:' || sha256 else 'doc:' || sha256 || ':' || page end as anchor
  from c
)
"""
SURVEY_SQL = ANCHOR_CTE + """
select json_build_object(
  'lineages', (select count(distinct lineage_id) from a),
  'anchors', (select count(distinct (org_id, anchor)) from a),
  'whole_doc_anchors', (select count(*) from a where page is null),
  'anchor_conflicts', (select count(*) from (select org_id, anchor from a group by 1, 2 having count(distinct lineage_id) > 1) x),
  'lineage_multi_anchor', (select count(*) from (select lineage_id from a group by 1 having count(distinct anchor) > 1) x),
  'lineage_multi_report', (select count(*) from (select rc.lineage_id from service_reports sr join record_candidates rc on rc.candidate_id = sr.candidate_id
                                                  group by 1 having count(*) > 1) x))
"""
BACKFILL_SQL = ANCHOR_CTE + """
, ok as (
  select a.* from a
  where (a.org_id, a.anchor) in (select org_id, anchor from a group by 1, 2 having count(distinct lineage_id) = 1)
    and a.lineage_id in (select lineage_id from a group by 1 having count(distinct anchor) = 1)
)
insert into sr_source_anchors (org_id, anchor, lineage_id, document_id, source_page)
select org_id, anchor, lineage_id, document_id, page from ok
on conflict do nothing
"""

