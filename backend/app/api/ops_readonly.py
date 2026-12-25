"""운영 DB 읽기 전용 조회(조회 토큰). 정해진 조회만 실행하고 건수·분류만 돌려준다.

- 인증: 헤더 X-Ops-Token == 환경 변수 OPS_READONLY_TOKEN(32자 이상). 비어 있으면 기능 꺼짐(404).
- 실행: 읽기 전용 트랜잭션 + 로그인 불가 역할 lml_readonly(SELECT 만, users 표 제외) 두 겹. 임의 SQL 없음.
- 결과: 건수·분류·revision 만. 거래처명·내용 같은 실데이터 행은 반환하지 않는다.
- 역할은 프로세스당 첫 조회 때 1회 보장(멱등: 없으면 생성, 권한 재부여). 실패하면 읽기 전용 트랜잭션만으로 실행하고 role=false 로 알린다.
"""
import hmac
import logging
import threading
import time

from fastapi import APIRouter, Depends, Header
from sqlalchemy import text

from ..config import get_settings
from ..db import engine
from ..models import User
from ..security import require_admin
from ..sr_anchor import SURVEY_SQL as _SR_ANCHOR_SURVEY
from .common import err

log = logging.getLogger("ops_readonly")
router = APIRouter(prefix="/api/ops/readonly", tags=["ops-readonly"])

ROLE = "lml_readonly"
ROLE_SQL = [
    f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='{ROLE}') THEN CREATE ROLE {ROLE} NOLOGIN; END IF; END $$",
    f"GRANT USAGE ON SCHEMA public TO {ROLE}",
    f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {ROLE}",
    f"REVOKE ALL ON users FROM {ROLE}",          # 비밀번호 해시 등 계정 정보 제외
    f"GRANT {ROLE} TO CURRENT_USER",
]

_SR_ANCHOR = """
WITH r AS (
  SELECT sr.org_id, sr.customer_id, sr.device_id, sr.occurred_at, rc.lineage_id,
         CASE WHEN sr.source_document_id IS NOT NULL AND sr.source_sheet IS NOT NULL THEN 'xls:'||d.sha256||':'||sr.source_sheet||':'||sr.source_row
              WHEN sr.source_document_id IS NOT NULL AND coalesce(d.page_count,1)>1 THEN 'docwhole:'||d.sha256
              WHEN sr.source_document_id IS NOT NULL THEN 'doc:'||d.sha256||':'||coalesce(sr.source_page,1)
              WHEN sr.source_session_id IS NOT NULL THEN 'chat:'||sr.source_session_id||':'||coalesce(rc.lineage_id::text,'')
              ELSE NULL END AS anchor
  FROM service_reports sr LEFT JOIN documents d ON d.document_id=sr.source_document_id
  LEFT JOIN record_candidates rc ON rc.candidate_id=sr.candidate_id)
SELECT 'total' k, count(*) v FROM r
UNION ALL SELECT 'no_source', count(*) FROM r WHERE anchor IS NULL
UNION ALL SELECT 'multi_page_document', count(*) FROM r WHERE anchor LIKE 'docwhole:%'
UNION ALL SELECT 'chat_source', count(*) FROM r WHERE anchor LIKE 'chat:%'
UNION ALL SELECT 'anchor_conflict_groups', count(*) FROM (SELECT 1 FROM r WHERE anchor IS NOT NULL AND anchor NOT LIKE 'chat:%' GROUP BY org_id, anchor HAVING count(*)>1) x
UNION ALL SELECT 'anchor_conflict_reports', coalesce(sum(n),0) FROM (SELECT count(*) n FROM r WHERE anchor IS NOT NULL AND anchor NOT LIKE 'chat:%' GROUP BY org_id, anchor HAVING count(*)>1) x
UNION ALL SELECT 'same_lineage_multi_groups', count(*) FROM (SELECT 1 FROM r WHERE lineage_id IS NOT NULL GROUP BY lineage_id HAVING count(*)>1) x
UNION ALL SELECT 'business_key_dup_groups', count(*) FROM (SELECT 1 FROM r GROUP BY org_id, customer_id, device_id, occurred_at HAVING count(*)>1) x
"""

COUNT_TABLES = ("orgs", "customers", "devices", "service_reports", "qc_results", "cal_events", "failure_cases", "record_candidates",
                "record_registrations", "documents", "pages", "messages", "chat_sessions", "agent_runs", "run_events", "tool_calls",
                "work_jobs", "context_checkpoints", "web_sources", "work_activities", "asset_ledger_holdings", "master_change_requests",
                "sales_lines", "audit_logs")

# Raw 후보: 달력 3개월(생성 시각 + interval '3 months') 지난 건수 — 삭제하지 않는다.
_RAW_AGE = """
SELECT 'messages' k, count(*) FILTER (WHERE created_at < now() - interval '3 months') old, count(*) total FROM messages
UNION ALL SELECT 'agent_runs', count(*) FILTER (WHERE created_at < now() - interval '3 months'), count(*) FROM agent_runs
UNION ALL SELECT 'run_events', count(*) FILTER (WHERE created_at < now() - interval '3 months'), count(*) FROM run_events
UNION ALL SELECT 'tool_calls', count(*) FILTER (WHERE created_at < now() - interval '3 months'), count(*) FROM tool_calls
UNION ALL SELECT 'context_checkpoints', count(*) FILTER (WHERE created_at < now() - interval '3 months'), count(*) FROM context_checkpoints
UNION ALL SELECT 'pages_ocr', count(*) FILTER (WHERE processed_at < now() - interval '3 months' AND ocr_text IS NOT NULL), count(*) FILTER (WHERE ocr_text IS NOT NULL) FROM pages
UNION ALL SELECT 'documents_chat_file', count(*) FILTER (WHERE created_at < now() - interval '3 months' AND data_type='CHAT_FILE'), count(*) FILTER (WHERE data_type='CHAT_FILE') FROM documents
UNION ALL SELECT 'documents_evidence', count(*) FILTER (WHERE created_at < now() - interval '3 months' AND data_type<>'CHAT_FILE'), count(*) FILTER (WHERE data_type<>'CHAT_FILE') FROM documents
UNION ALL SELECT 'web_sources', count(*) FILTER (WHERE retrieved_at < now() - interval '3 months'), count(*) FROM web_sources
UNION ALL SELECT 'web_search_queries', count(*) FILTER (WHERE created_at < now() - interval '3 months' AND sanitized_query IS NOT NULL), count(*) FILTER (WHERE sanitized_query IS NOT NULL) FROM web_search_requests
UNION ALL SELECT 'messages_web_evidence', count(*) FILTER (WHERE created_at < now() - interval '3 months'), count(*) FROM messages WHERE content_blocks #> '{evidence,web}' IS NOT NULL OR content_blocks #> '{evidence,web_sources}' IS NOT NULL
UNION ALL SELECT 'agent_runs_web', count(*) FILTER (WHERE created_at < now() - interval '3 months'), count(*) FROM agent_runs WHERE retrieval ? 'web'
"""
# P1-T9 R2: 95f4059~ 에서 대화 메시지에 저장된 Google 검색 제안 HTML(삭제 대상 범위 조사, 내용 반환 없음)
_CHIP_STORED = """
SELECT count(*), coalesce(sum(length((content_blocks #> '{evidence,web,search_suggestions}')::text)),0),
       count(DISTINCT session_id), to_char(min(created_at),'YYYY-MM-DD'), to_char(max(created_at),'YYYY-MM-DD')
FROM messages WHERE jsonb_typeof(content_blocks #> '{evidence,web,search_suggestions}') = 'array'
  AND jsonb_array_length(content_blocks #> '{evidence,web,search_suggestions}') > 0
"""


def _hermes_health(_conn):
    """Hermes 내부망 연결 확인(사이트 설정 HERMES_BASE_URL 의 /health 만, 데이터 없음). 연결 켜짐 여부와 무관하게 확인."""
    import httpx
    s = get_settings()
    base = (s.hermes_base_url or "").rstrip("/")
    if not base:
        return {"configured": False}
    try:
        r = httpx.get(base + "/health", timeout=5)
        return {"configured": True, "enabled": s.hermes_enabled, "status_code": r.status_code,
                "body": r.json() if r.headers.get("content-type", "").startswith("application/json") else None}
    except Exception as e:
        return {"configured": True, "enabled": s.hermes_enabled, "error": type(e).__name__}


def _backup_summary():
    from ..backup import summary
    from ..db import SessionLocal
    with SessionLocal() as db:
        return summary(db)


def _rows(conn, sql):
    return [list(r) for r in conn.execute(text(sql))]


_CMP_JOBS = """
SELECT d.doc_no, j.status, coalesce(j.checkpoint->>'outcome', '-'), count(*), sum(j.attempts),
       max((j.checkpoint->>'parts')::int), coalesce(sum((j.checkpoint->>'results')::int), 0),
       string_agg(DISTINCT substring(coalesce(j.last_error, '') from '([A-Za-z_]+(Error|Timeout|Exception|Unavailable|FAILED|OPEN))'), ',')
FROM work_jobs j JOIN documents d ON d.document_id = j.ref_id
WHERE j.kind = 'HERMES_COMPARISON' GROUP BY 1, 2, 3 ORDER BY 1, 2, 3"""
_CMP_STUDIES = """
SELECT d.doc_no, s.reader, s.status, count(DISTINCT s.study_id), count(r.result_id),
       count(r.result_id) FILTER (WHERE r.external_value IS NOT NULL AND r.internal_value IS NOT NULL),
       count(r.result_id) FILTER (WHERE r.external_in_range = false OR r.internal_in_range = false),
       count(r.result_id) FILTER (WHERE r.reference_raw IS NOT NULL), count(DISTINCT r.analyte),
       count(DISTINCT s.study_id) FILTER (WHERE s.reader_note IS NOT NULL),
       count(r.result_id) FILTER (WHERE r.external_raw IS NULL), count(r.result_id) FILTER (WHERE r.internal_raw IS NULL),
       count(r.result_id) FILTER (WHERE r.internal_raw IS NOT NULL AND r.internal_value IS NULL),
       count(r.result_id) FILTER (WHERE r.external_raw IS NOT NULL AND r.external_value IS NULL),
       count(DISTINCT s.study_id) FILTER (WHERE s.reader_note LIKE '%[서버 검증]%'),
       count(DISTINCT s.customer_id)
FROM comparison_studies s JOIN documents d ON d.document_id = s.document_id
LEFT JOIN comparison_results r ON r.study_id = s.study_id GROUP BY 1, 2, 3 ORDER BY 1, 2, 3"""
_CMP_AUDIT = """
SELECT action, status, count(*), max(created_at)::text FROM audit_logs
WHERE action IN ('hermes.comparison_read', 'comparison.hermes_read', 'comparison.convert', 'comparison.reread', 'comparison.approve', 'comparison.reject')
  AND created_at > now() - interval '3 days' GROUP BY 1, 2 ORDER BY 1, 2"""


_MAN_DOCS = """
SELECT CASE WHEN d.mime LIKE '%pdf' THEN 'pdf' WHEN d.mime LIKE '%word%' THEN 'docx' WHEN d.mime LIKE '%hwp%' THEN 'hwp' ELSE d.mime END,
       d.status, count(*), coalesce(sum(d.page_count), 0),
       string_agg(DISTINCT substring(coalesce(d.last_error, '') from '^([A-Z_]+)'), ',')
FROM documents d WHERE d.data_type = 'MANUAL' AND d.created_at > now() - interval '7 days' GROUP BY 1, 2 ORDER BY 1, 2"""
_MAN_FAILS = """
SELECT d.doc_no, d.page_count, d.checkpoint_page, d.attempts, left(regexp_replace(coalesce(d.last_error, ''), '/[^ ]*', '<path>', 'g'), 160)
FROM documents d WHERE d.data_type = 'MANUAL' AND d.status = 'FAILED' AND d.created_at > now() - interval '7 days' ORDER BY d.doc_no"""
_SHEETS = """
SELECT d.doc_no, d.data_type, d.status, CASE WHEN d.mime LIKE '%pdf' THEN 'pdf' WHEN d.mime LIKE '%sheet' OR d.mime LIKE '%excel' THEN 'excel' ELSE 'other' END,
       d.page_count, count(p.page_id) FILTER (WHERE p.text_source = 'EXCEL_SHEET'), count(p.page_id) FILTER (WHERE p.ocr_engine = 'sheet-office'), min(p.width), max(p.width), min(p.height), max(p.height), max(p.engine_version),
       EXISTS (SELECT 1 FROM knowledge_documents k WHERE k.source_document_id = d.document_id),
       EXISTS (SELECT 1 FROM audit_logs a WHERE a.action = 'hermes.doc_structured' AND a.target_id = d.document_id::text AND a.detail->>'result' LIKE '공용 지식%'),
       left(split_part(coalesce(d.last_error, ''), ':', 1), 40)
FROM documents d LEFT JOIN pages p ON p.document_id = d.document_id
WHERE d.mime LIKE '%sheet' OR d.mime LIKE '%excel' OR d.doc_no IN (SELECT max(doc_no) - g FROM documents, generate_series(0, 3) g GROUP BY g)
GROUP BY d.document_id ORDER BY d.doc_no DESC LIMIT 40"""


def _sheet_images(c):
    from ..ingest import storage
    ids = dict(_rows(c, "SELECT doc_no, document_id::text FROM documents"))
    cols = ("doc_no", "type", "status", "format", "pages", "sheet_images", "exact_images", "w_min", "w_max", "h_min", "h_max", "renderer", "registered_manual", "shared", "error")
    return [dict(zip(cols, r)) | {"files": len(list(storage.derived_dir(ids[r[0]]).glob("view-*.png")))} for r in _rows(c, _SHEETS)]


_MAN_CANDS = """
SELECT c.status, count(*) FROM record_candidates c JOIN documents d ON d.document_id = c.document_id
WHERE d.data_type = 'MANUAL' AND d.created_at > now() - interval '7 days' GROUP BY 1 ORDER BY 1"""
_MAN_CODES = """
SELECT f.code, count(DISTINCT v.candidate_id) FROM failure_items f JOIN validation_cases v ON v.case_id = f.case_id
JOIN record_candidates c ON c.candidate_id = v.candidate_id JOIN documents d ON d.document_id = c.document_id
WHERE d.data_type = 'MANUAL' AND d.created_at > now() - interval '7 days' AND c.status <> 'SUPERSEDED'
GROUP BY 1 ORDER BY 2 DESC"""
_MAN_TEXT = """
SELECT p.text_source, count(*) FROM pages p JOIN documents d ON d.document_id = p.document_id
WHERE d.data_type = 'MANUAL' AND d.created_at > now() - interval '7 days' GROUP BY 1 ORDER BY 1"""
_MAN_KNOW = """
SELECT count(*), count(*) FILTER (WHERE jsonb_array_length(coalesce(k.models, '[]'::jsonb)) > 0), count(*) FILTER (WHERE k.doc_version IS NOT NULL),
       count(DISTINCT k.title), (SELECT count(*) FROM knowledge_chunks kc WHERE kc.knowledge_id IN (SELECT knowledge_id FROM knowledge_documents)),
       coalesce(max(t.n), 0)
FROM knowledge_documents k LEFT JOIN (SELECT title, count(*) n FROM knowledge_documents GROUP BY title) t ON t.title = k.title"""


def _man_status(c):
    return {"documents": [dict(zip(("format", "status", "files", "pages_or_sections", "errors"), r)) for r in _rows(c, _MAN_DOCS)],
            "failed": [dict(zip(("doc_no", "pages", "checkpoint_page", "attempts", "error"), r)) for r in _rows(c, _MAN_FAILS)],
            "candidates": dict(_rows(c, _MAN_CANDS)), "finding_codes": dict(_rows(c, _MAN_CODES)), "text_source": dict(_rows(c, _MAN_TEXT)),
            "knowledge": dict(zip(("approved_docs", "with_models", "with_version", "distinct_titles", "chunks", "max_same_title"), _rows(c, _MAN_KNOW)[0]))}


def _storage_usage(_conn):
    """운영 저장 공간 사용량(최상위 폴더별 합계 MB·파일 수만, 파일명 없음) + 남은 공간."""
    import os
    import shutil
    root = get_settings().storage_dir
    out = {}
    try:
        du = shutil.disk_usage(root)
        out["disk"] = {"total_mb": round(du.total / 1e6, 1), "used_mb": round(du.used / 1e6, 1), "free_mb": round(du.free / 1e6, 1)}
    except OSError as e:
        out["disk"] = {"error": type(e).__name__}
    dirs = {}
    for top in sorted(p for p in root.iterdir()) if root.exists() else []:
        size = n = 0
        for dp, _, fs in os.walk(top) if top.is_dir() else [(str(root), [], [top.name])]:
            for f in fs:
                try:
                    size += os.path.getsize(os.path.join(dp, f)); n += 1
                except OSError:
                    pass
        dirs[top.name if top.is_dir() else "(files)"] = {"mb": round(size / 1e6, 1), "files": n}
    out["dirs"] = dirs
    kinds = {}
    for dp, _, fs in os.walk(root / "derived") if (root / "derived").exists() else []:
        for f in fs:
            k = f.split("-")[0] if "-" in f else "other"
            k = {"rx": "rx-raster"}.get(k, k)
            try:
                kinds.setdefault(k, [0, 0]); kinds[k][0] += os.path.getsize(os.path.join(dp, f)); kinds[k][1] += 1
            except OSError:
                pass
    out["derived_kinds"] = {k: {"mb": round(v[0] / 1e6, 1), "files": v[1]} for k, v in kinds.items()}   # raster(중간 이미지)·view(열람 이미지) 등
    try:   # 문서 상태별 파생 이미지 용량(반려·실패 문서 열람 이미지는 원본에서 다시 만들 수 있음 — 정리 판단용, 이름 없음)
        st = {str(d): s_ for d, s_ in _rows(_conn, "SELECT document_id::text, status FROM documents")}
        by: dict = {}
        base = root / "derived"
        for d in base.iterdir() if base.exists() else []:
            if not d.is_dir():
                continue
            size = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(d) for f in fs)
            k = st.get(d.name, "NO_DOCUMENT")
            by.setdefault(k, [0, 0]); by[k][0] += size; by[k][1] += 1
        out["derived_by_document_status"] = {k: {"mb": round(v[0] / 1e6, 1), "documents": v[1]} for k, v in by.items()}
    except Exception as e:   # noqa: BLE001
        out["derived_by_document_status"] = {"error": type(e).__name__}
    import tempfile
    try:
        tu = shutil.disk_usage(tempfile.gettempdir())
        out["tmp"] = {"free_mb": round(tu.free / 1e6, 1), "total_mb": round(tu.total / 1e6, 1)}
    except OSError:
        pass
    return out


_SR_DOCS = """
SELECT CASE WHEN d.mime LIKE '%pdf' THEN 'pdf' WHEN d.mime LIKE 'image%' THEN 'image' WHEN d.mime LIKE '%sheet%' OR d.mime LIKE '%excel%' THEN 'excel' ELSE d.mime END,
       d.status, count(*), coalesce(sum(d.page_count), 0), min(d.created_at)::date::text, max(d.created_at)::date::text
FROM documents d WHERE d.data_type = 'SERVICE_REPORT' GROUP BY 1, 2 ORDER BY 1, 2"""
_SR_CANDS = """
SELECT c.source_type, c.status, count(*), count(DISTINCT c.document_id), count(DISTINCT c.lineage_id)
FROM record_candidates c WHERE c.record_type = 'SERVICE_REPORT' AND c.status <> 'SUPERSEDED' GROUP BY 1, 2 ORDER BY 1, 2"""
_SR_REPORTS = """
SELECT r.source_type, (rr.candidate_id IS NOT NULL) AS direct, count(*), count(DISTINCT r.source_document_id),
       count(*) FILTER (WHERE r.revision > 1), min(r.approved_at)::date::text, max(r.approved_at)::date::text
FROM service_reports r LEFT JOIN record_registrations rr ON rr.report_id = r.report_id GROUP BY 1, 2 ORDER BY 1, 2"""
_SR_PER_DOC = """
SELECT n, count(*) FROM (SELECT c.document_id, count(DISTINCT c.lineage_id) n FROM record_candidates c
  WHERE c.record_type = 'SERVICE_REPORT' AND c.document_id IS NOT NULL AND c.status <> 'SUPERSEDED' GROUP BY 1) x GROUP BY 1 ORDER BY 1"""


def _sr_breakdown(c):
    return {"documents": [dict(zip(("format", "status", "files", "pages", "first_day", "last_day"), r)) for r in _rows(c, _SR_DOCS)],
            "candidates": [dict(zip(("source", "status", "candidates", "documents", "lineages"), r)) for r in _rows(c, _SR_CANDS)],
            "candidates_per_document": {str(n): k for n, k in _rows(c, _SR_PER_DOC)},
            "reports": [dict(zip(("source", "direct_registration", "reports", "documents", "revised", "first_day", "last_day"), r))
                        for r in _rows(c, _SR_REPORTS)]}


_HERMES_INSTR = """
SELECT j.status, count(*), max(j.attempts), max(j.created_at)::text,
       round(avg(extract(epoch FROM (j.updated_at - j.created_at)))::numeric, 1),
       count(*) FILTER (WHERE j.checkpoint ? 'answer'), count(*) FILTER (WHERE j.checkpoint ? 'error'),
       string_agg(DISTINCT j.checkpoint->>'error_code', ',')
FROM work_jobs j WHERE j.kind = 'HERMES_INSTRUCT' AND j.created_at > now() - interval '2 days' GROUP BY 1 ORDER BY 1"""


_HERMES_READ = """
SELECT j.status, coalesce(split_part(j.checkpoint->>'outcome', ':', 1), '-'), count(*),
       count(*) FILTER (WHERE (j.checkpoint->>'image_seen')::boolean), coalesce(sum((j.checkpoint->>'images_sent')::int), 0)
FROM work_jobs j WHERE j.kind = 'HERMES_READ' AND j.created_at > now() - interval '7 days' GROUP BY 1, 2 ORDER BY 1, 2"""


def _hermes_activity(c):
    return {"read_jobs": [dict(zip(("status", "outcome", "jobs", "image_seen", "images_sent"), r)) for r in _rows(c, _HERMES_READ)],
            "instruct_jobs": [dict(zip(("status", "jobs", "max_attempts", "last_created", "avg_seconds", "answered", "errored", "error_codes"), r))
                              for r in _rows(c, _HERMES_INSTR)]}


_MAIL_LOG = """
SELECT a.status, coalesce(a.detail->>'reason', left(a.detail->>'error', 80), '-'), count(*), max(a.created_at)::text
FROM audit_logs a WHERE a.action = 'records.report_email' AND a.created_at > now() - interval '3 days' GROUP BY 1, 2 ORDER BY 4 DESC"""


def _mail_status(c):
    """메일 설정 여부(값은 호스트·포트·SSL 만, 계정·비밀번호 없음) + 최근 발송 결과."""
    from ..mailer import mail_configured
    s = get_settings()
    return {"configured": mail_configured(), "enabled": s.report_email_enabled, "provider": s.mail_provider, "resend_key_set": bool(s.resend_api_key), "host": s.smtp_host or None, "port": s.smtp_port,
            "ssl": s.smtp_ssl, "starttls": s.smtp_starttls, "user_set": bool(s.smtp_user), "password_set": bool(s.smtp_password),
            "from_set": bool(s.smtp_from),
            "recent": [dict(zip(("status", "reason", "count", "last"), r)) for r in _rows(c, _MAIL_LOG)]}


def _cmp_status(c):
    return {"jobs": [dict(zip(("doc_no", "status", "outcome", "jobs", "attempts", "parts", "results", "errors"), r)) for r in _rows(c, _CMP_JOBS)],
            "studies": [dict(zip(("doc_no", "reader", "status", "studies", "results", "both_numeric", "out_of_range", "with_reference",
                                  "distinct_analytes", "with_note", "external_empty", "internal_empty", "internal_text", "external_text",
                                  "server_flagged_studies", "customers"), r)) for r in _rows(c, _CMP_STUDIES)],
            "audit": [dict(zip(("action", "status", "count", "last_at"), r)) for r in _rows(c, _CMP_AUDIT)]}


_SR_FORCE = """
SELECT 'SR-' || lpad(r.report_no::text, 4, '0'), r.source_page, coalesce(a.detail->>'customer_method', '-'), a.detail->>'device_linked',
       a.created_at::text
FROM audit_logs a JOIN service_reports r ON r.report_id::text = a.target_id
WHERE a.action = 'candidate.owner_force_approve' ORDER BY a.created_at"""


def _sr_force(c):
    rows = [dict(zip(("code", "source_page", "customer_method", "device_linked", "at"), r)) for r in _rows(c, _SR_FORCE)]
    methods: dict = {}
    for r in rows:
        methods[r["customer_method"]] = methods.get(r["customer_method"], 0) + 1
    return {"total": len(rows), "by_customer_method": methods, "items": rows}


_REVIEW_Q = """
SELECT c.record_type, c.source_type, c.status, count(*), min(c.created_at)::date::text
FROM record_candidates c WHERE c.status IN ('VALIDATING','VERIFIED','NEEDS_INPUT','FAILED')
  AND NOT EXISTS (SELECT 1 FROM record_candidates n WHERE n.lineage_id = c.lineage_id AND n.version > c.version)
GROUP BY 1, 2, 3 ORDER BY 1, 2, 3"""
_REVIEW_CODES = """
SELECT c.record_type, f.code, count(DISTINCT c.candidate_id)
FROM record_candidates c JOIN validation_cases v ON v.candidate_id = c.candidate_id
JOIN failure_items f ON f.case_id = v.case_id
WHERE c.status IN ('NEEDS_INPUT','FAILED')
  AND v.case_no = (SELECT max(v2.case_no) FROM validation_cases v2 WHERE v2.candidate_id = c.candidate_id)
GROUP BY 1, 2 ORDER BY 1, 3 DESC"""
_DOC_STATUS = "SELECT data_type, status, count(*) FROM documents GROUP BY 1, 2 ORDER BY 1, 2"


def _review_queue(c):
    return {"candidates": [dict(zip(("record_type", "source", "status", "count", "oldest"), r)) for r in _rows(c, _REVIEW_Q)],
            "blocking_codes": [dict(zip(("record_type", "code", "candidates"), r)) for r in _rows(c, _REVIEW_CODES)],
            "documents": [dict(zip(("data_type", "status", "count"), r)) for r in _rows(c, _DOC_STATUS)]}


_HERMES_OA = """
SELECT a.created_at::text, a.status, a.detail->>'tool', coalesce(a.detail->>'instruct_job', ''), left(coalesce(a.detail->>'error', ''), 160),
       coalesce((a.detail->'summary')::text, '')
FROM audit_logs a WHERE a.action = 'hermes.owner_action' AND a.created_at > now() - interval '2 days' ORDER BY a.created_at DESC LIMIT 60"""
_HERMES_MCP = """
SELECT t.caller || ':' || t.tool, t.status, count(*), max(t.created_at)::text FROM tool_calls t
WHERE t.created_at > now() - interval '2 days' GROUP BY 1, 2 ORDER BY 4 DESC LIMIT 40"""


def _hermes_owner_actions(c):
    out = {"actions": [dict(zip(("at", "status", "tool", "instruct_job", "error", "summary"), r)) for r in _rows(c, _HERMES_OA)]}
    try:
        out["read_tool_calls"] = [dict(zip(("tool", "status", "count", "last"), r)) for r in _rows(c, _HERMES_MCP)]
    except Exception as e:   # noqa: BLE001
        out["read_tool_calls"] = {"error": type(e).__name__}
    return out


_GEMINI_DAY = """SELECT breakdown->>'mode', breakdown->>'purpose', count(*), coalesce(sum((breakdown->>'usd')::numeric), 0)::text,
coalesce(sum((breakdown->>'web_queries')::int), 0) FROM context_usage
WHERE breakdown->>'kind' = 'gemini_cost' AND created_at >= (date_trunc('day', now() AT TIME ZONE 'Asia/Seoul') AT TIME ZONE 'Asia/Seoul')
GROUP BY 1, 2 ORDER BY 1, 2"""


def _gemini_budget(c):
    """v2.4 Gemini 하루 비용 상한: 오늘(KST) 경로·용도별 호출 수·비용, 상한·무료 키 설정 여부(키 값 없음)."""
    from .. import gemini_budget as gb
    s = get_settings()
    rows = [dict(zip(("mode", "purpose", "calls", "usd", "web_queries"), r)) for r in _rows(c, _GEMINI_DAY)]
    paid = sum(float(r["usd"]) for r in rows if r["mode"] == "PAID")
    return {"today": rows, "paid_usd": round(paid, 4), "cap_usd": s.gemini_daily_budget_usd, "free_key_set": bool((s.gemini_free_api_key or "").strip()),
            "free_models": gb.free_models(), "web_search_enabled": s.gemini_web_search_enabled, "web_search_model": s.gemini_web_search_model,
            "web_search_daily_limit": s.gemini_web_search_daily_limit, "history_max_chars": s.chat_agent_history_max_chars}


_HERMES_RECENT = """SELECT j.created_at::text, j.status, j.attempts, coalesce(j.checkpoint->>'auto', 'false'),
       CASE WHEN j.checkpoint ? 'document_id' THEN 'doc_triage'
            WHEN (j.checkpoint->>'auto') = 'true' THEN 'auto_check' ELSE 'owner' END,
       coalesce(j.checkpoint->>'error_code', split_part(coalesce(j.checkpoint->>'error', ''), ':', 1)), length(coalesce(j.checkpoint->>'answer', '')),
       coalesce(j.checkpoint->>'fingerprint', ''), round(extract(epoch FROM (j.updated_at - j.created_at))::numeric, 0)
FROM work_jobs j WHERE j.kind = 'HERMES_INSTRUCT' ORDER BY j.created_at DESC LIMIT 20"""


def _hermes_recent(c):
    """Hermes 지시·자동 점검 최근 20건(시각·상태·종류·오류 코드·답 길이·자동 점검 지문 — 내용 없음)."""
    keys = ("created", "status", "attempts", "auto", "kind", "error_code", "answer_chars", "fingerprint", "seconds")
    return [dict(zip(keys, r)) for r in _rows(c, _HERMES_RECENT)]


_CHAT_FAILURES = """SELECT (created_at AT TIME ZONE 'Asia/Seoul')::date::text, coalesce(error_code, 'UNKNOWN'), count(*),
       string_agg(DISTINCT plan->'ai_first_failed'->>'calls', ' | ')
FROM agent_runs WHERE status = 'FAILED' AND created_at >= now() - interval '30 days' GROUP BY 1, 2 ORDER BY 1 DESC, 2"""


def _chat_failures(c):
    """HT-602 직원 AI 답변 실패(30일): 날짜·사유 코드·건수·호출별 상태만(대화·오류 문구 없음)."""
    return [dict(zip(("day", "code", "count", "calls"), r)) for r in _rows(c, _CHAT_FAILURES)]


_COACH = """SELECT created_at::text, status, coalesce(last_error, '') <> '', checkpoint->'result'->>'reviewed', checkpoint->'result'->>'signals', checkpoint->'result'->>'unhappy',
       checkpoint->'result'->'changes', checkpoint->'result'->'dropped', checkpoint->'result'->>'error'
FROM work_jobs WHERE kind = 'HERMES_COACH' ORDER BY created_at DESC LIMIT 20"""


def _answer_coach(c):
    """직원 대화 답변 개선 검토 최근 20건(건수·상태만 — 대화·규칙 문장·직원 없음)."""
    from .. import answer_coach
    keys = ("created", "status", "had_error", "reviewed", "signals", "unhappy", "changes", "dropped", "error")
    return {"on": answer_coach.on(), "runs": [dict(zip(keys, r)) for r in _rows(c, _COACH)]}


def _assignment_managers(c):
    """배정 추천 받는 사람 설정 확인 — 항목 수·찾은 직원 수·못 찾은 항목 수만(이름·이메일 없음)."""
    from .. import assignment as asg
    from ..db import SessionLocal
    from ..models import Org
    with SessionLocal() as db:
        out = []
        for org in db.query(Org).all():
            found, missing = asg.resolve_managers(db, org.org_id)
            if found or missing:
                out.append({"configured": len(asg._manager_entries()), "found": len(found), "missing": len(missing),
                            "will_receive": len(asg.managers(db, org.org_id))})
        return {"orgs": out, "configured_entries": len(asg._manager_entries())}


_POST_REVIEW = """SELECT r.review_status, count(*), min(r.registered_at)::text FROM record_registrations r GROUP BY 1"""
_REVIEW_Q = """SELECT status, count(*) FROM practical_tasks WHERE kind = 'QUESTION' AND left(follow_up, 7) = 'review:' GROUP BY 1"""


def _post_review(c):
    """v2.4 Hermes 사후 검수: 등록 검수 상태별 건수·가장 오래된 등록 시각, 직원 확인 요청 상태(내용 없음)."""
    return {"registrations": [dict(zip(("review_status", "count", "oldest"), r)) for r in _rows(c, _POST_REVIEW)],
            "staff_requests": {st: int(n) for st, n in _rows(c, _REVIEW_Q)}}


QUERIES = {
    "revision": ("운영 DB migration revision", lambda c: {"alembic_version": [r[0] for r in _rows(c, "SELECT version_num FROM alembic_version")]}),
    "sr-inventory": ("서비스 리포트 출처 앵커·중복 분류 건수(SR-PIPE §13.1)", lambda c: {k: int(v) for k, v in _rows(c, _SR_ANCHOR)}),
    "table-counts": ("주요 테이블 행 수", lambda c: {t: int(_rows(c, f"SELECT count(*) FROM {t}")[0][0]) for t in COUNT_TABLES}),
    "hermes-health": ("Hermes 내부망 연결 상태(/health, 데이터 없음)", _hermes_health),
    "search-suggestion-stored": ("저장된 Google 검색 제안 HTML 범위(P1-T9 R2, 건수·크기만)", lambda c: dict(zip(("messages", "bytes", "sessions", "first_day", "last_day"), _rows(c, _CHIP_STORED)[0]))),
    "sr-anchor-survey": ("SR 원본 쪽 앵커 Backfill 조사(P1-T8 S4, 건수만)", lambda c: _rows(c, _SR_ANCHOR_SURVEY)[0][0]),
    "backup-status": ("논리 백업·복원 시험 최근 결과(구조화 요약, P1-T7)", lambda c: _backup_summary()),
    "comparison-read": ("비교검사 Hermes 판독 진행·결과 건수(원본 번호·상태·건수만, 값·이름 없음)", _cmp_status),
    "sheet-images": ("엑셀 시트 이미지 저장 상태(문서 번호·건수·크기만, 파일명·시트명·본문 없음)", _sheet_images),
    "manual-import": ("매뉴얼 수입 최근 7일 상태 건수(형식·상태·검수 소견 코드·승인 문서, 파일명·본문 없음)", _man_status),
    "storage-usage": ("운영 저장 공간 사용량(폴더별 합계·파일 수, 파일명 없음)", _storage_usage),
    "sr-breakdown": ("서비스 리포트 원본·후보·정본 출처별 건수(문서당 후보 수 분포, 이름·내용 없음)", _sr_breakdown),
    "hermes-activity": ("Hermes Owner 지시 작업 최근 2일 상태·소요 시간·응답/오류 건수(내용 없음)", _hermes_activity),
    "hermes-owner-actions": ("Hermes Owner 지시 실행 기록 최근 2일(도구·결과·건수 요약·오류, 내용 없음)", _hermes_owner_actions),
    "review-queue": ("검수 대기 후보 유형·출처·상태별 건수, 차단 소견 코드, 문서 상태(이름·내용 없음)", _review_queue),
    "sr-force-approve": ("SR Owner 강제 승인 내역(리포트 번호·원본 쪽·거래처 결정 방식, 이름·내용 없음)", _sr_force),
    "mail-status": ("메일 발송 설정 여부·최근 발송 결과(계정·비밀번호·주소 없음)", _mail_status),
    "gemini-budget": ("Gemini 하루 비용 상한 — 오늘 경로·용도별 호출 수·비용, 무료 키 설정 여부(키 값 없음)", _gemini_budget),
    "chat-failures": ("직원 AI 답변 실패 30일(날짜·사유 코드·건수·호출별 상태만)", _chat_failures),
    "answer-coach": ("직원 대화 답변 개선 검토 최근 20건(건수·상태만, 대화·규칙 내용 없음)", _answer_coach),
    "hermes-recent": ("Hermes 지시·자동 점검 최근 20건(시각·상태·종류·오류 코드·답 길이·지문, 내용 없음)", _hermes_recent),
    "assignment-managers": ("배정 추천 받는 사람 설정 확인(건수만, 이름 없음)", _assignment_managers),
    "post-review": ("Hermes 사후 검수 — 등록 검수 상태별 건수, 직원 확인 요청 상태(내용 없음)", _post_review),
    "raw-age": ("Raw 후보 중 달력 3개월 경과 건수(삭제 없음, RQ-02)", lambda c: {k: {"older_than_3_months": int(o), "total": int(t)} for k, o, t in _rows(c, _RAW_AGE)}),
}

_role_ok: bool | None = None
_lock = threading.Lock()
_calls: list[float] = []


def _ensure_role() -> bool:
    global _role_ok
    with _lock:
        if _role_ok is None:
            try:
                with engine.begin() as conn:
                    for s in ROLE_SQL:
                        conn.execute(text(s))
                _role_ok = True
            except Exception as e:  # 권한 부족 등 — 읽기 전용 트랜잭션만으로 계속
                log.warning("ops_readonly role setup failed: %s", type(e).__name__)
                _role_ok = False
        return _role_ok


def _rate() -> None:
    """분당 30회(토큰·관리자 경로 공통). 잘못된 토큰 시도도 센다 — 추측 대입을 같은 한도로 막는다."""
    now = time.monotonic()
    with _lock:
        _calls[:] = [t for t in _calls if now - t < 60]
        if len(_calls) >= 30:
            raise err(429, "RATE_LIMITED", "잠시 후 다시 시도하세요")
        _calls.append(now)


def _auth(token: str | None) -> None:
    expected = get_settings().ops_readonly_token
    if len(expected) < 32:
        raise err(404, "NOT_FOUND", "없음")
    _rate()
    if not token or not hmac.compare_digest(token.encode(), expected.encode()):
        raise err(401, "UNAUTHORIZED", "조회 토큰이 올바르지 않습니다")


def execute_readonly(fn):
    """읽기 전용 트랜잭션 + 읽기 전용 역할 안에서 fn(conn) 실행, 항상 롤백."""
    role = _ensure_role()
    with engine.connect() as conn:
        trans = conn.begin()
        try:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            conn.execute(text("SET LOCAL statement_timeout = '20s'"))
            if role:
                conn.execute(text(f"SET LOCAL ROLE {ROLE}"))
            return role, fn(conn)
        finally:
            trans.rollback()


def run_query(name: str) -> dict:
    title, fn = QUERIES[name]
    role, result = execute_readonly(fn)
    return {"query": name, "title": title, "read_only": True, "role": role, "result": result}


@router.get("")
def list_queries(x_ops_token: str | None = Header(None)):
    _auth(x_ops_token)
    return {"queries": [{"name": k, "title": v[0]} for k, v in QUERIES.items()]}


@router.get("/{name}")
def query(name: str, x_ops_token: str | None = Header(None)):
    _auth(x_ops_token)
    if name not in QUERIES:
        raise err(404, "UNKNOWN_QUERY", "정해진 조회만 실행할 수 있습니다")
    log.info("ops_readonly query=%s", name)
    return run_query(name)


# 관리자 세션(로그인 쿠키) 경로 — 웹 프록시는 /api/ops/readonly·/api/hermes/mcp 를 인터넷에 내지 않는다(frontend/middleware.ts).
# 운영 읽기 조회를 웹 주소로 하려면 관리자로 로그인한 뒤 이 경로를 쓴다(같은 고정 조회·같은 읽기 전용 실행).
arouter = APIRouter(prefix="/api/admin/ops-readonly", tags=["ops-readonly"])


@arouter.get("")
def admin_list_queries(_admin: User = Depends(require_admin)):
    _rate()
    return {"queries": [{"name": k, "title": v[0]} for k, v in QUERIES.items()]}


@arouter.get("/{name}")
def admin_query(name: str, admin: User = Depends(require_admin)):
    _rate()
    if name not in QUERIES:
        raise err(404, "UNKNOWN_QUERY", "정해진 조회만 실행할 수 있습니다")
    log.info("ops_readonly(admin) query=%s", name)
    return run_query(name)
