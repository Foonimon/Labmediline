"""P1-T8 S4 — SR 원본 쪽 앵커 고유 제약 격리 시험 (설계 검증 전용, 운영 migration 아님).

운영 적용 금지: 이 파일은 alembic/versions 밖에 있어 배포 시 자동 적용되지 않는다. 운영 적용은
백업 확보 + Owner 승인 후 같은 SQL 로 증분 migration(0020)을 만든다.

시험 절차(격리 QA DB 의 복제본에서만 — 원본 QA DB 도 바꾸지 않음):
 1) pg_dump → 새 drill DB 복원
 2) 조사: 기존 SR 후보를 앵커(doc:<sha>:<쪽> / docwhole:<sha>)로 분류, 앵커 충돌(한 앵커에 계보 2개+)·계보별 정본 2건+ 집계
 3) upgrade DDL 적용 → 충돌 없는 계보만 앵커 Backfill(충돌은 만들지 않고 목록만)
 4) 고유 제약 확인: 같은 앵커 두 번째 계보 / 같은 계보 두 번째 앵커 삽입이 DB 에서 거부되는지
 5) Backfill 재실행 멱등(추가 0건), 다운그레이드 보호(행이 있으면 거부) 확인
 6) drill DB 삭제. 결과는 JSON 한 줄(건수만, 업무 원문 없음)
사용: python -m scripts.s4_anchor_drill --container lml_qa_pg18 --db labmediline_qa_full12 --user labmediline
"""
import argparse
import json
import subprocess
import sys
import time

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


def sh(args):
    return subprocess.run(args, check=True, capture_output=True, text=True)


def psql(c, u, db, sql, ok_fail=False):
    r = subprocess.run(["docker", "exec", c, "psql", "-U", u, "-d", db, "-v", "ON_ERROR_STOP=1", "-Atc", sql], capture_output=True, text=True)
    if r.returncode and not ok_fail:
        raise RuntimeError(r.stderr.strip()[:300])
    return (r.returncode == 0, (r.stdout if r.returncode == 0 else r.stderr).strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--container", required=True)
    ap.add_argument("--db", required=True)
    ap.add_argument("--user", required=True)
    a = ap.parse_args()
    if "qa" not in a.db:
        sys.exit("격리 QA DB 이름(…qa…)만 허용")
    c, u = a.container, a.user
    drill = f"s4_anchor_drill_{int(time.time())}"
    dump = f"/tmp/{drill}.dump"
    rep: dict = {}
    sh(["docker", "exec", c, "pg_dump", "-U", u, "-Fc", "-f", dump, a.db])
    psql(c, u, "postgres", f'create database "{drill}"')
    try:
        sh(["docker", "exec", c, "pg_restore", "-U", u, "-d", drill, "--no-owner", "--exit-on-error", dump])
        rep["revision"] = psql(c, u, drill, "select string_agg(version_num, ',') from alembic_version")[1]
        rep["survey"] = json.loads(psql(c, u, drill, SURVEY_SQL)[1])
        # 충돌 검출 확인: drill 복제본에서만 한 후보를 다른 계보로 떼어 '같은 쪽 계보 2개'(R2 결함 형태)를 인위로 만든다
        psql(c, u, drill, """update record_candidates set lineage_id = gen_random_uuid() where candidate_id = (
            select candidate_id from record_candidates where record_type = 'SERVICE_REPORT' and source_type = 'DOCUMENT' and status <> 'REJECTED'
            and lineage_id in (select lineage_id from record_candidates group by 1 having count(*) > 1) order by version limit 1)""")
        rep["survey_with_injected_conflict"] = json.loads(psql(c, u, drill, SURVEY_SQL)[1])
        psql(c, u, drill, UPGRADE_SQL)
        psql(c, u, drill, BACKFILL_SQL)
        rep["backfilled"] = int(psql(c, u, drill, "select count(*) from sr_source_anchors")[1])
        psql(c, u, drill, BACKFILL_SQL)
        rep["backfill_rerun_added"] = int(psql(c, u, drill, "select count(*) from sr_source_anchors")[1]) - rep["backfilled"]
        row = psql(c, u, drill, "select org_id, anchor, document_id from sr_source_anchors limit 1")[1]
        if row:
            org, anchor, doc = row.split("|")
            dup_anchor = psql(c, u, drill, f"insert into sr_source_anchors (org_id, anchor, lineage_id, document_id) values ('{org}', '{anchor}', gen_random_uuid(), '{doc}')", ok_fail=True)
            lin = psql(c, u, drill, "select lineage_id from sr_source_anchors limit 1")[1]
            dup_lineage = psql(c, u, drill, f"insert into sr_source_anchors (org_id, anchor, lineage_id, document_id) values ('{org}', 'doc:drill:{time.time()}', '{lin}', '{doc}')", ok_fail=True)
            rep["unique_anchor_enforced"] = (not dup_anchor[0]) and "uq_sr_anchor" in dup_anchor[1]
            rep["unique_lineage_enforced"] = (not dup_lineage[0]) and "uq_sr_anchor_lineage" in dup_lineage[1]
        rep["downgrade_refused_with_rows"] = bool(psql(c, u, drill, DOWNGRADE_GUARD_SQL)[1])
        psql(c, u, drill, "delete from sr_source_anchors")
        rep["downgrade_ok_when_empty"] = not psql(c, u, drill, DOWNGRADE_GUARD_SQL)[1] and psql(c, u, drill, DOWNGRADE_SQL)[0]
    finally:
        psql(c, u, "postgres", f'drop database if exists "{drill}" with (force)', ok_fail=True)
        subprocess.run(["docker", "exec", c, "rm", "-f", dump], capture_output=True)
    s = rep["survey"]
    ok = (rep.get("unique_anchor_enforced", True) and rep.get("unique_lineage_enforced", True) and rep["backfill_rerun_added"] == 0
          and rep["downgrade_ok_when_empty"] and (rep["backfilled"] == 0 or rep["downgrade_refused_with_rows"])
          and rep["backfilled"] <= s["lineages"]
          and (rep["survey_with_injected_conflict"]["anchor_conflicts"] >= 1 and rep["backfilled"] < rep["survey_with_injected_conflict"]["lineages"]
               or s["lineages"] == 0))
    print(json.dumps({"result": "PASS" if ok else "FAIL", **rep}, ensure_ascii=False))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
