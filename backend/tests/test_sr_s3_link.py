"""P1-T8 S3: 전산화본 가져오기 ↔ OCR 워커 같은 원본·같은 쪽 계보 연결 (합성 데이터, 격리 QA DB, 외부 호출 없음).

- 처리 순서(OCR→전산화본, 전산화본→OCR)와 동시 실행에서 쪽마다 계보 1개, 정본 최대 1건.
- 전산화본·OCR 은 별도 처리 버전으로 보존(이전 버전 삭제 없음), 불일치 필드는 비교로 노출.
- 같은 계보의 새 버전 승인은 기존 정본 개정(report_id 유지).
OCR 은 빈 합성 PDF 라 실제 판독 대신 워커와 같은 함수(create_from_pages)에 합성 OCR 텍스트를 넣어 모의한다.
"""
import random
import threading
import uuid
from datetime import date

import pytest
from sqlalchemy import func, select

from app import candidates as svc
from app.api.imports import register_file
from app.db import SessionLocal
from app.ingest import worker
from app.models import Document, ImportBatch, Page, RecordCandidate, ServiceReport, User
from tests.conftest import client_for
from tests.test_sr_transcript import make_pdf, make_pptx, setup, slide  # noqa: F401  (fixture 재사용)


def _dates(n):
    base = date(2001 + random.randint(0, 14), random.randint(1, 12), 1)
    return [base.replace(day=i + 1 + random.randint(0, 3) * 7) for i in range(n)]


def ocr_text(s, d: date, action):
    return "\n".join(["서비스 리포트  SERVICE REPORT", f"방문일: {d.isoformat()}", f"병원명: {s['customer'].canonical_name}",
                      f"장비 모델: {s['device'].model}", f"일련번호: {s['device'].serial_no}", "담당자: 합성기사",
                      "증상: 합성 증상", f"조치: {action}", "결과: 정상 작동 확인"])


def ppt_slide(s, d: date, action):
    return slide({"device_name": s["device"].model, "hospital": s["customer"].canonical_name, "serial": s["device"].serial_no,
                  "symptom": "합성 증상", "repair": action, "date": f"{d.year}년 {d.month}월 {d.day}일", "engineer": "합성기사"})


def register_doc(pdf: bytes, n: int):
    """원본 등록(업로드와 같은 함수). 빈 합성 PDF 를 실제 워커가 집어가지 않도록 같은 트랜잭션에서 검수 대기로 둔다."""
    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.email == "admin@demo.local"))
        b = ImportBatch(org_id=admin.org_id, name="S3 synthetic", created_by=admin.user_id); db.add(b); db.flush()
        reg = register_file(db, admin, b, "synthetic-s3.pdf", pdf, "SERVICE_REPORT")
        doc = db.get(Document, uuid.UUID(reg["document_id"]))
        doc.status, doc.page_count = "NEEDS_REVIEW", n
        db.commit()
        return doc.document_id


def run_ocr(doc_id, texts):
    """워커의 OCR 이후 단계 모의: 전산화본 텍스트 보존 → 쪽 OCR 원문 기록 → create_from_pages."""
    with SessionLocal() as db:
        doc = db.get(Document, doc_id)
        pages = {p.page_no: p for p in db.scalars(select(Page).where(Page.document_id == doc_id))}
        worker._keep_transcript_text(db, doc, pages)
        for i, t in enumerate(texts, 1):
            p = pages.get(i) or Page(document_id=doc_id, page_no=i)
            p.status, p.text_source, p.ocr_text, p.ocr_engine = "DONE", "OCR", t, "synthetic"
            db.add(p)
        db.flush()
        d = svc.create_from_pages(db, doc, [(i, t, None) for i, t in enumerate(texts, 1)])
        db.commit()
        return d


def import_ppt(admin, s, pdf, slides):
    return admin.post("/api/admin/sr-transcript/import", data={"reviewer_id": s["reviewer_id"]},
                      files={"pdf": ("synthetic-s3.pdf", pdf, "application/pdf"), "pptx": ("s3.pptx", make_pptx(slides), "application/octet-stream")})


def by_page(doc_id):
    with SessionLocal() as db:
        doc = db.get(Document, doc_id)
        out: dict = {}
        for c in db.scalars(select(RecordCandidate).where(RecordCandidate.document_id == doc_id).order_by(RecordCandidate.version)):
            out.setdefault(svc._norm_page(doc, svc._cand_page(c)), []).append(c)
        return out


def assert_one_lineage_per_page(doc_id, n):
    pages = by_page(doc_id)
    assert set(pages) == set(range(1, n + 1)), pages.keys()
    for p, cs in pages.items():
        assert len({c.lineage_id for c in cs}) == 1, f"page {p}: lineages {len({c.lineage_id for c in cs})}"
        assert sorted(c.version for c in cs) == list(range(1, len(cs) + 1)), f"page {p}: versions {[c.version for c in cs]}"
        assert sum(1 for c in cs if c.status not in ("SUPERSEDED", "REJECTED", "APPROVED")) <= 1
    return pages


def reports_of(doc_id):
    with SessionLocal() as db:
        lin = select(RecordCandidate.candidate_id).where(RecordCandidate.document_id == doc_id)
        return db.scalars(select(ServiceReport).where(ServiceReport.candidate_id.in_(lin))).all()


def test_ocr_then_transcript_same_lineage_versions_preserved_and_report_kept(setup):
    s, admin = setup, client_for("admin@demo.local")
    d1, d2 = _dates(2)
    pdf = make_pdf(2)
    doc = register_doc(pdf, 2)
    run_ocr(doc, [ocr_text(s, d1, "합성 OCR 조치 1"), ocr_text(s, d2, "합성 OCR 조치 2")])
    ocr = {p: cs[-1] for p, cs in by_page(doc).items()}
    assert ocr[1].status == "VERIFIED", ocr[1].status
    rep = admin.post(f"/api/candidates/{ocr[1].candidate_id}/approve", json={}).json()
    # 같은 원본 PDF 의 전산화본 가져오기 → 같은 쪽 계보의 새 처리 버전(새 계보·새 정본 없음)
    r = import_ppt(admin, s, pdf, [ppt_slide(s, d1, "합성 전산화 조치 1"), ppt_slide(s, d2, "합성 전산화 조치 2")])
    assert r.status_code == 200, r.text
    pages = assert_one_lineage_per_page(doc, 2)
    for p in (1, 2):
        cs = pages[p]
        assert [svc.processing_origin(c) for c in cs] == ["OCR", "TRANSCRIPT_PPT"]
        assert cs[0].status in ("APPROVED", "SUPERSEDED")             # OCR 버전 보존(삭제 없음)
        assert cs[1].identification["transcript"]["page_text"]          # 전산화본 근거 텍스트 별도 보존
    with SessionLocal() as db:   # 쪽 OCR 원문은 전산화본으로 덮어쓰지 않음
        assert all(p.text_source == "OCR" and "합성 OCR 조치" in p.ocr_text for p in db.scalars(select(Page).where(Page.document_id == doc)))
    # 검수 화면: 처리 버전 비교와 불일치(조치) 표시
    det = admin.get(f"/api/candidates/{pages[1][1].candidate_id}").json()
    cmp = det["origin_compare"]
    assert set(cmp["versions"]) == {"OCR", "TRANSCRIPT_PPT"}
    act = next(m for m in cmp["mismatches"] if m["field"] == "action")
    assert act["kind"] == "DIFFERENT" and act["values"] == {"OCR": "합성 OCR 조치 1", "TRANSCRIPT_PPT": "합성 전산화 조치 1"}
    assert len(reports_of(doc)) == 1
    # OCR 재처리 → 같은 계보 v3, 승인 = 기존 정본 개정(report_id 유지)
    assert admin.post(f"/api/imports/documents/{doc}/reprocess").status_code == 200
    with SessionLocal() as db:
        db.get(Document, doc).status = "NEEDS_REVIEW"; db.commit()   # 실제 워커 대신 모의 처리
    run_ocr(doc, [ocr_text(s, d1, "합성 전산화 조치 1"), ocr_text(s, d2, "합성 OCR 조치 2")])
    pages = assert_one_lineage_per_page(doc, 2)
    v3 = pages[1][-1]
    assert v3.version == 3 and v3.status == "VERIFIED", v3.status
    ap = admin.post(f"/api/candidates/{v3.candidate_id}/approve", json={}).json()
    assert ap["report_id"] == rep["report_id"]
    reps = reports_of(doc)
    assert len(reps) == 1 and reps[0].revision == 3 and reps[0].action == "합성 전산화 조치 1"


def test_transcript_then_ocr_same_lineage_and_ocr_really_reprocesses_transcript_pages(setup):
    s, admin = setup, client_for("admin@demo.local")
    d1, d2 = _dates(2)
    pdf = make_pdf(2)
    r = import_ppt(admin, s, pdf, [ppt_slide(s, d1, "합성 전산화 조치 1"), ppt_slide(s, d2, "합성 전산화 조치 2")])
    assert r.status_code == 200, r.text
    doc = uuid.UUID(r.json()["document_id"])
    with SessionLocal() as db:   # 전산화본만 있는 쪽은 워커가 '처리 완료'로 건너뛰지 않아야 함(전산화본 텍스트 표시)
        assert all(p.text_source == "TRANSCRIPT" for p in db.scalars(select(Page).where(Page.document_id == doc)))
    run_ocr(doc, [ocr_text(s, d1, "합성 OCR 조치 1"), ocr_text(s, d2, "합성 OCR 조치 2")])
    pages = assert_one_lineage_per_page(doc, 2)
    for p in (1, 2):
        cs = pages[p]
        assert [svc.processing_origin(c) for c in cs] == ["TRANSCRIPT_PPT", "OCR"]
        assert cs[0].status == "SUPERSEDED" and cs[0].identification["transcript"]["page_text"]
        assert cs[1].identification["transcript"]["reviewer_user_id"] == s["reviewer_id"]   # 지정 검토자 유지
        assert "markers" not in cs[1].identification["transcript"]                          # 전산화본 판독 메타는 복사 안 함
    # 지정 검토자가 OCR 버전도 열람·검수(전산화본 버전과 비교 표시)
    staff_a = client_for("staff.a@demo.local")
    det = staff_a.get(f"/api/candidates/{pages[2][1].candidate_id}")
    assert det.status_code == 200 and det.json()["origin_compare"]["mismatches"]
    q = staff_a.get("/api/sr-review/mine").json()
    assert {str(pages[1][1].candidate_id), str(pages[2][1].candidate_id)} <= {i["candidate_id"] for i in q["items"]}
    rep = admin.post(f"/api/candidates/{pages[1][1].candidate_id}/approve", json={})
    assert rep.status_code == 200, rep.text
    # 전산화본 재가져오기 = 같은 계보 다음 버전, 정본 1건 유지
    r2 = import_ppt(admin, s, pdf, [ppt_slide(s, d1, "합성 전산화 조치 1b"), ppt_slide(s, d2, "합성 전산화 조치 2b")])
    assert r2.status_code == 200, r2.text
    pages = assert_one_lineage_per_page(doc, 2)
    assert [c.version for c in pages[1]] == [1, 2, 3]
    assert len(reports_of(doc)) == 1


def test_transcript_reimport_blocked_while_transcript_candidates_live(setup):
    s, admin = setup, client_for("admin@demo.local")
    d1, = _dates(1)
    pdf = make_pdf(1)
    assert import_ppt(admin, s, pdf, [ppt_slide(s, d1, "합성 조치")]).status_code == 200
    assert import_ppt(admin, s, pdf, [ppt_slide(s, d1, "합성 조치")]).status_code == 422   # 기존 차단 유지


@pytest.mark.parametrize("round_", range(3))
def test_concurrent_ocr_and_transcript_no_duplicate_lineage_or_report(setup, round_):
    s, admin = setup, client_for("admin@demo.local")
    d1, d2 = _dates(2)
    pdf = make_pdf(2)
    doc = register_doc(pdf, 2)
    errors = []
    barrier = threading.Barrier(2)

    def ocr():
        try:
            barrier.wait(); run_ocr(doc, [ocr_text(s, d1, "합성 OCR 조치 1"), ocr_text(s, d2, "합성 OCR 조치 2")])
        except Exception as e:  # noqa: BLE001
            errors.append(repr(e))

    def ppt():
        try:
            barrier.wait()
            r = import_ppt(client_for("admin@demo.local"), s, pdf, [ppt_slide(s, d1, "합성 전산화 조치 1"), ppt_slide(s, d2, "합성 전산화 조치 2")])
            if r.status_code != 200:
                errors.append(r.text)
        except Exception as e:  # noqa: BLE001
            errors.append(repr(e))
    ts = [threading.Thread(target=ocr), threading.Thread(target=ppt)]
    [t.start() for t in ts]; [t.join(60) for t in ts]
    assert not errors, errors
    pages = assert_one_lineage_per_page(doc, 2)
    assert all(len(cs) == 2 and {svc.processing_origin(c) for c in cs} == {"OCR", "TRANSCRIPT_PPT"} for cs in pages.values())
    # 두 처리 버전 중 무엇을 승인하든 정본은 쪽당 1건
    latest = [cs[-1] for cs in pages.values()]
    for c in latest:
        admin.post(f"/api/candidates/{c.candidate_id}/approve", json={})
    for cs in pages.values():
        admin.post(f"/api/candidates/{cs[0].candidate_id}/approve", json={})   # 옛 버전 승인 시도 → 차단(409)
    with SessionLocal() as db:
        per_lineage = db.execute(select(RecordCandidate.lineage_id, func.count(ServiceReport.report_id))
                                 .join(ServiceReport, ServiceReport.candidate_id == RecordCandidate.candidate_id)
                                 .where(RecordCandidate.document_id == doc).group_by(RecordCandidate.lineage_id)).all()
    assert all(n == 1 for _, n in per_lineage)
