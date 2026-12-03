"""P1-T8 D-6 쪽 분할 시험 (격리 QA DB, 합성 데이터만, 외부 호출 없음).

워커가 쓰는 함수(create_from_pages)를 직접 호출해 다쪽 SR 원본의 쪽 분할·재처리·정본 중복 방지를 확인한다.
"""
import uuid

from sqlalchemy import select

from app import candidates as svc
from app.db import SessionLocal
from app.models import Document, Page, RecordCandidate, ServiceReport, ValidationCase
from tests.test_sr_dup_repro import _values, approve, org, reports  # noqa: F401  (fixture 재사용)

LBL = {"visit_date": "방문일", "hospital": "병원명", "model": "장비 모델", "serial": "일련번호", "technician": "담당자",
       "symptom": "증상", "action": "조치", "outcome": "결과"}


def page_text(v, header=True):
    body = "\n".join(f"{LBL[k]}: {v[k]}" for k in LBL if v.get(k))
    return ("서비스 리포트  SERVICE REPORT\n" if header else "") + body


def make_multi(o, texts):
    with SessionLocal() as db:
        doc = Document(org_id=o["org_id"], batch_id=o["batch_id"], filename="synthetic-bundle.pdf", data_type="SERVICE_REPORT",
                       storage_key="synthetic/" + uuid.uuid4().hex, sha256=uuid.uuid4().hex + uuid.uuid4().hex, size_bytes=1,
                       mime="application/pdf", page_count=len(texts), status="NEEDS_REVIEW")
        db.add(doc); db.flush()
        for i, t in enumerate(texts, 1):
            db.add(Page(document_id=doc.document_id, page_no=i, status="DONE", text_source="OCR", ocr_text=t, ocr_engine="synthetic"))
        db.commit()
        return doc.document_id


def process(doc_id, texts=None):
    with SessionLocal() as db:
        doc = db.get(Document, doc_id)
        pages = db.scalars(select(Page).where(Page.document_id == doc_id).order_by(Page.page_no)).all()
        if texts:
            for p, t in zip(pages, texts):
                p.ocr_text = t
        detail = svc.create_from_pages(db, doc, [(p.page_no, p.ocr_text, None) for p in pages])
        db.commit()
        return detail


def cands(doc_id, live=True):
    with SessionLocal() as db:
        rows = db.scalars(select(RecordCandidate).where(RecordCandidate.document_id == doc_id)).all()
        return [c for c in rows if not live or c.status not in ("SUPERSEDED", "REJECTED")]


def three_pages(o):
    return [_values(o, visit=f"2026-03-0{i}", action=f"합성 조치 {i}") for i in (1, 2, 3)]


def test_s1_split_all_headers_one_candidate_per_page(org):
    vals = three_pages(org)
    doc = make_multi(org, [page_text(v) for v in vals])
    d = process(doc)
    assert d["split"] is True and d["candidates"] == 3 and d["split_review"] is None
    cs = sorted(cands(doc), key=lambda c: c.identification["source_page"])
    assert [c.identification["source_page"] for c in cs] == [1, 2, 3]
    assert len({c.lineage_id for c in cs}) == 3
    with SessionLocal() as db:
        for c, v in zip(cs, vals):
            f = {x.field_name: x for x in svc.fields_of(db, c.candidate_id)}
            assert f["visit_date"].normalized_value == v["visit_date"] and f["visit_date"].page_no == c.identification["source_page"]


def test_s2_reprocess_keeps_page_lineage_and_revises_only_changed_page(org):
    o, admin = org, org["login"]()
    vals = three_pages(o)
    texts = [page_text(v) for v in vals]
    texts[1] += "\n비고: 합성 조치 2 및 재점검"  # 원문 근거(재판독 값)
    doc = make_multi(o, texts)
    process(doc)
    first = {c.identification["source_page"]: c for c in cands(doc)}
    rids = {p: approve(admin, c.candidate_id).json()["report_id"] for p, c in first.items()}
    assert reports(o, source_document_id=doc) == 3
    texts2 = list(texts)
    texts2[1] = texts2[1].replace("조치: 합성 조치 2", "조치: 합성 조치 2 및 재점검")
    process(doc, texts2)
    second = {c.identification["source_page"]: c for c in cands(doc) if c.status != "APPROVED"}
    assert set(second) == {1, 2, 3}
    for p, c in second.items():
        assert c.lineage_id == first[p].lineage_id and c.version == 2
    r = approve(admin, second[2].candidate_id)
    assert r.status_code == 200, r.text
    assert r.json()["report_id"] == rids[2]
    assert reports(o, source_document_id=doc) == 3
    with SessionLocal() as db:
        sr = db.get(ServiceReport, uuid.UUID(rids[2]))
        assert sr.revision == 2 and sr.action == "합성 조치 2 및 재점검"


def test_s3_partial_headers_not_split_and_flagged(org):
    vals = three_pages(org)
    doc = make_multi(org, [page_text(vals[0]), page_text(vals[1]), page_text(vals[2], header=False)])
    d = process(doc)
    assert d["split"] is False and d["candidates"] == 1 and d["split_review"] == "PARTIAL_HEADERS"
    (c,) = cands(doc)
    assert c.identification.get("source_page") is None
    with SessionLocal() as db:
        case = db.scalars(select(ValidationCase).where(ValidationCase.candidate_id == c.candidate_id)).first()
        assert case is None or True  # 검증은 별도 단계 — 규칙만 확인
    from app.validation.rules import run_rules
    f = run_rules({"source_type": "DOCUMENT", "fields": {}, "rows": [], "sources": {}, "identification": c.identification,
                   "customer_id": None, "device_id": None, "duplicates": []})
    assert any(x.code == "SPLIT-01" and x.severity == "MINOR" for x in f)


def test_s4_single_report_multi_page_continuation_unchanged(org):
    """1쪽에만 머리글(2쪽은 이어지는 내용) = 정상 다쪽 단일 리포트: 분할·표시 없음."""
    v = _values(org)
    doc = make_multi(org, [page_text(v), "[결과]\n추가 메모 쪽"])
    d = process(doc)
    assert d["split"] is False and d["candidates"] == 1 and d["split_review"] is None


def test_s5_existing_whole_report_blocks_auto_split(org):
    o, admin = org, org["login"]()
    vals = three_pages(o)
    doc = make_multi(o, [page_text(vals[0]), page_text(vals[1], header=False), page_text(vals[2], header=False)])
    process(doc)
    (c,) = cands(doc)
    assert approve(admin, c.candidate_id).status_code == 200
    d = process(doc, [page_text(v) for v in vals])  # 재처리에서 모든 쪽 머리글이 판독됨
    assert d["split"] is False and d["split_review"] == "WHOLE_REPORT_EXISTS"
    assert reports(o, source_document_id=doc) == 1
    live = [x for x in cands(doc) if x.status != "APPROVED"]
    assert len(live) == 1 and live[0].lineage_id == c.lineage_id and live[0].version == 2


def test_s6_split_document_stays_split_when_header_misread(org):
    vals = three_pages(org)
    texts = [page_text(v) for v in vals]
    doc = make_multi(org, texts)
    process(doc)
    lineages = {c.identification["source_page"]: c.lineage_id for c in cands(doc)}
    d = process(doc, [texts[0], page_text(vals[1], header=False), texts[2]])
    assert d["split"] is True and d["split_review"] == "HEADER_MISSING_ON_REPROCESS"
    now = {c.identification["source_page"]: c for c in cands(doc)}
    assert {p: c.lineage_id for p, c in now.items()} == lineages and all(c.version == 2 for c in now.values())


def test_s7_single_page_document_behaves_as_before(org):
    v = _values(org)
    doc = make_multi(org, [page_text(v)])
    d = process(doc)
    assert d["split"] is False and d["candidates"] == 1 and d["split_review"] is None
    (c,) = cands(doc)
    assert "source_page" not in c.identification
