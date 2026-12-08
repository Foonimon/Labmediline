"""SR 진단(관리자 읽기 전용) 시험 — 격리 QA DB, 합성 데이터만, 외부 호출 없음.

워커가 쓰는 함수(create_from_pages / create_from_extraction)로 후보를 만든 뒤
GET /api/admin/sr-diagnostics 가 원본별 후보 수·다건 원인·보완 필요 사유를 맞게 보이는지, 쓰기가 없는지, 권한·조직 경계를 확인한다.
"""
from sqlalchemy import func, select

from app import candidates as svc
from app.db import SessionLocal
from app.models import AuditLog, Document, RecordCandidate, ValidationCase
from tests.test_sr_dup_repro import _values, extract, make_doc, org  # noqa: F401  (fixture 재사용)
from tests.test_sr_page_split import make_multi, page_text, process

URL = "/api/admin/sr-diagnostics"


def _doc(body, doc_id):
    return next(d for d in body["documents"] if d["document_id"] == str(doc_id))


def _counts(o):
    with SessionLocal() as db:
        return tuple(db.scalar(select(func.count()).select_from(m).where(m.org_id == o["org_id"])) for m in (RecordCandidate, ValidationCase, AuditLog))


def test_two_page_pdf_two_candidates_page_split(org):
    vals = [_values(org, visit=f"2026-04-0{i}", action=f"합성 조치 {i}") for i in (1, 2)]
    doc = make_multi(org, [page_text(v) for v in vals])
    d = process(doc)
    assert d["split"] is True and d["candidates"] == 2
    admin = org["login"]()
    before = _counts(org)
    r = admin.get(URL)
    assert r.status_code == 200, r.text
    assert _counts(org) == before  # 읽기 전용: 후보·검증·감사 기록 변화 없음
    body = r.json()
    row = _doc(body, doc)
    assert row["page_count"] == 2 and row["candidate_count"] == 2 and row["lineage_count"] == 2
    assert row["multi_reasons"] == ["PAGE_SPLIT"]
    assert sorted(c["page_no"] for c in row["candidates"]) == [1, 2]
    assert all(c["review_url"] == f"/review/{c['candidate_id']}" for c in row["candidates"])
    s = body["summary"]
    assert s["documents"] == 1 and s["pages"] == 2 and s["candidates"] == 2 and s["candidates_per_document"] == {"2": 1}
    assert s["multi_candidate_reasons"][0]["reason"] == "PAGE_SPLIT"
    assert "ocr_text" not in r.text and "words" not in body["documents"][0]


def test_missing_customer_needs_input_reason_listed(org):
    v = {**_values(org), "hospital": "미등록합성의원"}
    doc = make_doc(org, v)
    cid, _, st = extract(org, doc, v)
    assert st == "NEEDS_INPUT"
    body = org["login"]().get(URL, params={"status": "NEEDS_INPUT"}).json()
    c = _doc(body, doc)["candidates"][0]
    assert c["candidate_id"] == str(cid) and c["status"] == "NEEDS_INPUT"
    assert c["customer"]["identified"] is False and c["customer"]["status"] == "EMPTY"
    assert any(f["code"] == "ENT-01" and f["severity"] == "MAJOR" for f in c["findings"])
    assert c["values"]["hospital"] == "미등록합성의원" and c["missing_fields"] == []
    hist = {(x["code"], x["field"]): x["count"] for x in body["summary"]["needs_input_reasons"]}
    assert hist.get(("ENT-01", None)) == 1


def test_missing_fields_and_status_filter(org):
    v = {**_values(org), "visit_date": None, "action": None}
    doc = make_doc(org, {k: x for k, x in v.items() if x})
    extract(org, doc, v)
    admin = org["login"]()
    body = admin.get(URL).json()
    c = _doc(body, doc)["candidates"][0]
    assert c["status"] == "NEEDS_INPUT" and set(c["missing_fields"]) == {"visit_date", "action"}
    miss = {x["field"]: x["count"] for x in body["summary"]["needs_input_missing_fields"]}
    assert miss == {"visit_date": 1, "action": 1}
    assert {(x["code"], x["field"]) for x in body["summary"]["needs_input_reasons"]} >= {("EXT-01", "visit_date"), ("EXT-01", "action")}
    assert admin.get(URL, params={"status": "VERIFIED"}).json()["documents"] == []
    assert admin.get(URL, params={"date_from": "2999-01-01"}).json()["summary"]["documents"] == 0
    assert admin.get(URL, params={"date_from": "bad"}).status_code == 422


def test_whole_and_page_overlap_and_new_lineage_after_reject(org):
    """35장→42건 재현 경로: ① 다쪽 원본을 문서 전체 1건으로 처리한 뒤 같은 원본의 쪽별 후보(전산화본 가져오기와 같은 계보 규칙)가 추가되면
    문서 전체 계보는 대체되지 않아 1장=1건이 아니게 된다. ② 반려만 남은 계보 뒤 재처리는 새 계보."""
    vals = [_values(org, visit=f"2026-05-0{i}") for i in (1, 2)]
    doc = make_multi(org, [page_text(v, header=False) for v in vals])
    assert process(doc)["split"] is False  # 머리글 판독 안 됨 → 문서 전체 1건
    with SessionLocal() as db:
        d = db.get(Document, doc)
        from app.ingest.extract import extract as ex
        from app.models import Page
        pages = db.scalars(select(Page).where(Page.document_id == doc).order_by(Page.page_no)).all()
        for p in pages:
            svc.create_from_extraction(db, d, ex([(p.page_no, p.ocr_text, None)]), source_page=p.page_no)
        db.commit()
    admin = org["login"]()
    row = _doc(admin.get(URL).json(), doc)
    assert row["candidate_count"] == 3 and "WHOLE_AND_PAGES" in row["multi_reasons"]

    v = _values(org, visit="2026-05-09")
    one = make_doc(org, v)
    cid, lin, _ = extract(org, one, v)
    assert admin.post(f"/api/candidates/{cid}/reject", json={"reason": "합성 반려"}).status_code == 200
    cid2, lin2, _ = extract(org, one, v)
    assert lin2 != lin
    row = _doc(admin.get(URL).json(), one)
    assert row["candidate_count"] == 2 and row["multi_reasons"] == ["NEW_LINEAGE_AFTER_REJECT"]


def test_non_admin_forbidden(staff_a):
    assert staff_a.get(URL).status_code == 403


def test_org_isolation(org, admin):
    v = _values(org)
    doc = make_doc(org, v)
    cid, _, _ = extract(org, doc, v)
    r = admin.get(URL)  # 시드 조직 관리자
    assert r.status_code == 200
    assert str(doc) not in r.text and str(cid) not in r.text
    assert str(doc) in org["login"]().get(URL).text
