"""Owner 2026-12-09: 검수 통과(VERIFIED) 매뉴얼 일괄 승인 — 관리자만, 매뉴얼만, 건마다 기존 승인 경로(재검증·중복 차단). 합성 데이터만."""
import uuid

from sqlalchemy import select

from app.db import SessionLocal
from app.models import KnowledgeDocument, RecordCandidate
from tests import office_synth as S
from tests.test_h01_s014 import scenario  # noqa: F401
from tests.test_pilot_office_formats import DOCX, _rand_token, _upload_and_wait


def _doc(admin, head):
    tok = _rand_token()
    lines = [head, "목차"] + [f"{i}. 합성 점검 절차 {head} {tok} 시약과 배수 라인을 확인합니다" for i in range(1, 10)]
    return _upload_and_wait(admin, f"bulk_{uuid.uuid4().hex[:8]}.docx", S.make_docx("".join(S.p(t) for t in lines)), DOCX)


def test_bulk_approve_verified_manuals(scenario):
    data, staff, admin = scenario
    dids = [_doc(admin, f"합성 장비 {k} 사용 설명서") for k in ("가", "나")]
    with SessionLocal() as db:
        st = {c.document_id: c.status for c in db.scalars(select(RecordCandidate).where(RecordCandidate.document_id.in_(dids),
                                                                                         RecordCandidate.status != "SUPERSEDED"))}
    assert set(st.values()) == {"VERIFIED"}, st
    assert staff.post("/api/candidates/approve-verified", json={"record_type": "MANUAL"}).status_code == 403   # 관리자만
    assert admin.post("/api/candidates/approve-verified", json={"record_type": "SERVICE_REPORT"}).status_code == 422   # 매뉴얼만
    r = admin.post("/api/candidates/approve-verified", json={"record_type": "MANUAL"})
    assert r.status_code == 200 and r.json()["approved"] >= 2, r.text
    with SessionLocal() as db:
        assert db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.source_document_id == dids[0])) is not None
        assert all(c.status == "APPROVED" for c in db.scalars(select(RecordCandidate).where(RecordCandidate.document_id.in_(dids),
                                                                                             RecordCandidate.status != "SUPERSEDED")))
    again = admin.post("/api/candidates/approve-verified", json={"record_type": "MANUAL"})
    assert again.status_code == 200 and again.json()["approved"] == 0                                   # 재실행 멱등
