"""A33 §8 / A34-DATA-03 서비스리포트 데이터 실태 감사 — 읽기 전용.

운영 DB에서 Owner가 직접 실행할 수 있도록 설계했다.
- SELECT 만 수행하고 트랜잭션은 READ ONLY 로 연다(쓰기·승인·삭제 없음).
- 출력은 조직별 단계 수량뿐이다. 거래처명·증상 등 행 내용, 파일명, ID 는 출력하지 않는다.
- "원본 파일이 있다"를 "검색 가능"으로 간주하지 않는다. 단계별로 분리 집계한다.

실행: python -m scripts.audit_service_reports [--json 경로]
"""
import argparse
import json
import sys
from datetime import datetime, timezone

from sqlalchemy import func, select, text

from app.db import SessionLocal
from app.direct_records import trusted
from app.models import (Document, FailureCase, ImportBatch, Org, RecordCandidate, RecordRegistration,
                        ServiceReport)


def _n(db, q):
    return int(db.scalar(select(func.count()).select_from(q.subquery())) or 0)


def audit_org(db, org_id) -> dict:
    sr = select(ServiceReport).where(ServiceReport.org_id == org_id)
    cand = select(RecordCandidate).where(RecordCandidate.org_id == org_id, RecordCandidate.record_type == "SERVICE_REPORT")
    by_status = dict(db.execute(select(RecordCandidate.status, func.count()).where(
        RecordCandidate.org_id == org_id, RecordCandidate.record_type == "SERVICE_REPORT").group_by(RecordCandidate.status)).all())
    docs = select(Document).join(ImportBatch, ImportBatch.batch_id == Document.batch_id).where(Document.org_id == org_id)
    doc_by_type = dict(db.execute(select(Document.data_type, func.count()).where(Document.org_id == org_id).group_by(Document.data_type)).all())
    direct = select(RecordRegistration).where(RecordRegistration.org_id == org_id, RecordRegistration.report_id.is_not(None))
    review = dict(db.execute(select(RecordRegistration.review_status, func.count()).where(
        RecordRegistration.org_id == org_id, RecordRegistration.report_id.is_not(None)).group_by(RecordRegistration.review_status)).all())
    trusted_sr = sr.where(trusted(ServiceReport))
    total = _n(db, sr)
    t_total = _n(db, trusted_sr)
    with_customer = _n(db, trusted_sr.where(ServiceReport.customer_id.is_not(None)))
    with_device = _n(db, trusted_sr.where(ServiceReport.device_id.is_not(None)))
    with_source = _n(db, trusted_sr.where(ServiceReport.source_document_id.is_not(None)))
    cases = select(FailureCase).where(FailureCase.org_id == org_id, FailureCase.verification_status == "APPROVED")
    reports_in_cases = int(db.scalar(text(
        "select count(distinct v.report_id) from case_visits v join failure_cases f on f.failure_case_id=v.failure_case_id "
        "where f.org_id=:o and f.verification_status='APPROVED'"), {"o": org_id}) or 0)
    return {
        "source_documents_by_type": {k or "UNKNOWN": int(v) for k, v in doc_by_type.items()},
        "source_documents_total": _n(db, docs),
        "service_report_candidates_by_status": {k: int(v) for k, v in by_status.items()},
        "service_report_candidates_total": _n(db, cand),
        "service_reports_stored": total,
        "approved_legacy_trusted": t_total,
        "staff_direct_registered": _n(db, direct),
        "staff_direct_by_review_status": {k: int(v) for k, v in review.items()},
        "trusted_with_customer": with_customer,
        "trusted_with_device": with_device,
        "trusted_with_source_document": with_source,
        "searchable_in_service_history_tool": with_customer,  # search_service_history: trusted + 권한 범위 거래처
        "cbr_failure_cases_approved": _n(db, cases),
        "reports_used_by_cbr_cases": reports_in_cases,
        "excluded": {
            "no_device_link_not_in_cbr": t_total - with_device,
            "trusted_with_device_not_in_cbr_cases(routine_or_unclassified)": max(0, with_device - reports_in_cases),
            "staff_direct_pending_review_excluded_from_confirmed": _n(db, direct),
            "candidates_not_stored(failed/rejected/pending)": sum(int(v) for k, v in by_status.items() if k != "APPROVED"),
        },
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", help="결과 JSON 저장 경로(수량만 포함)")
    a = ap.parse_args(argv)
    with SessionLocal() as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        orgs = list(db.execute(select(Org.org_id)).scalars())
        out = {"generated_at": datetime.now(timezone.utc).isoformat(), "read_only": True,
               "orgs": [{"org_index": i + 1, **audit_org(db, o)} for i, o in enumerate(orgs)]}
        db.rollback()
    s = json.dumps(out, ensure_ascii=False, indent=1)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            f.write(s)
    print(s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
