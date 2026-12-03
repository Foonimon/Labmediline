"""SR-PIPE 정본 중복 재현 시험 (격리 QA DB, 합성 데이터만, 외부 호출 없음).

목적: 신규 기능 구현 전에 현재 코드에서 서비스 리포트 정본이 중복 생성되거나
업무 데이터가 바뀌는 경로가 실제로 재현되는지 확인한다(수정 없음).
- 통과 시험 = 현재 코드가 안전하게 막는 것을 확인.
- xfail(strict=True) = 결함이 재현됨(고쳐지면 XPASS 로 실패해 알림).
"재처리"는 현재 API 경로가 없어 워커가 쓰는 함수(create_from_extraction)를 직접 호출해 모의한다.
"""
import threading
import uuid
from datetime import date
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import candidates as svc
from app.db import SessionLocal
from app.ingest.extract import norm_key
from app.main import app
from app.models import (Agent, Customer, CustomerAlias, Device, Document, EquipmentModel, HarnessVersion, ImportBatch, Org, Page,
                        RecordCandidate, ServiceReport, User, UserCustomerScope)
from app.harness import versions
from app.security import hash_password

PW = "SR-dup-synthetic-only!"
FIELDS = ("visit_date", "hospital", "model", "serial", "technician", "symptom", "suspected_cause", "confirmed_cause", "action", "outcome", "follow_up")


@pytest.fixture
def org():
    sfx = uuid.uuid4().hex[:8]
    with SessionLocal() as db:
        o = Org(name="SR-dup synthetic " + sfx); db.add(o); db.flush()
        v = "srdup-" + sfx
        db.add(HarnessVersion(org_id=o.org_id, version=v, config=dict(versions.DEFAULT_CONFIG), status="ACTIVE"))
        emails = {}
        for role in ("ADMIN", "STAFF"):
            u = User(org_id=o.org_id, email=f"srdup-{role.lower()}-{sfx}@demo.local", name="Synthetic " + role, role=role, password_hash=hash_password(PW))
            db.add(u); db.flush(); db.add(Agent(org_id=o.org_id, user_id=u.user_id, policy_version=v)); emails[role] = (u.email, u.user_id)
        m = EquipmentModel(org_id=o.org_id, standard_name="SX-100", manufacturer="Synthetic", synonyms=[]); db.add(m); db.flush()
        name = "합성중복병원" + sfx
        c = Customer(org_id=o.org_id, canonical_name=name, region="합성지역"); db.add(c); db.flush()
        db.add(CustomerAlias(org_id=o.org_id, customer_id=c.customer_id, alias=name, normalized=norm_key(name)))
        serial = f"SYN-SR-{sfx}".upper()
        d = Device(org_id=o.org_id, customer_id=c.customer_id, model_id=m.model_id, model="SX-100", serial_no=serial, status="ACTIVE", attributes={})
        db.add(d); db.flush()
        db.add(UserCustomerScope(user_id=emails["STAFF"][1], customer_id=c.customer_id))
        b = ImportBatch(org_id=o.org_id, name="srdup " + sfx, created_by=emails["ADMIN"][1]); db.add(b)
        db.commit()
        data = dict(org_id=o.org_id, batch_id=b.batch_id, customer_id=c.customer_id, device_id=d.device_id, hospital=name, serial=serial,
                    admin_id=emails["ADMIN"][1])
    clients = []

    def login():
        cl = TestClient(app)
        r = cl.post("/api/auth/login", json={"email": emails["ADMIN"][0], "password": PW}); assert r.status_code == 200, r.text
        cl.headers.update({"X-Requested-With": "labmediline"}); clients.append(cl); return cl
    data["login"] = login
    yield data
    for cl in clients:
        cl.close()


def _values(o, visit="2026-03-04", symptom="합성 누수 증상", action="합성 실링 교체"):
    return {"visit_date": visit, "hospital": o["hospital"], "model": "SX-100", "serial": o["serial"], "technician": "합성기사",
            "symptom": symptom, "suspected_cause": None, "confirmed_cause": None, "action": action, "outcome": "정상 작동 확인", "follow_up": None}


def make_doc(o, values):
    """원본 문서 1건(쪽 1) 등록. 호출마다 sha256 이 다르다(재스캔본 = 별도 문서)."""
    text = "\n".join(f"{k}: {v}" for k, v in values.items() if v)
    with SessionLocal() as db:
        doc = Document(org_id=o["org_id"], batch_id=o["batch_id"], filename="synthetic-sr.pdf", data_type="SERVICE_REPORT",
                       storage_key="synthetic/" + uuid.uuid4().hex, sha256=uuid.uuid4().hex + uuid.uuid4().hex, size_bytes=len(text),
                       mime="application/pdf", page_count=1, status="NEEDS_REVIEW")
        db.add(doc); db.flush()
        db.add(Page(document_id=doc.document_id, page_no=1, status="DONE", text_source="OCR", ocr_text=text, ocr_engine="synthetic"))
        db.commit()
        return doc.document_id


def extract(o, doc_id, values):
    """워커의 추출 결과 반영(create_from_extraction)을 같은 문서·쪽에 대해 다시 실행 = '재처리' 모의."""
    ex = SimpleNamespace(rows=[], fields={k: {"raw": values.get(k), "normalized": values.get(k), "page_no": 1 if values.get(k) else None,
                                              "bbox": None, "source_text": values.get(k), "confidence": 0.99} for k in FIELDS})
    with SessionLocal() as db:
        c = svc.create_from_extraction(db, db.get(Document, doc_id), ex)
        db.commit()
        return c.candidate_id, c.lineage_id, c.status


def approve(cl, cid):
    return cl.post(f"/api/candidates/{cid}/approve", json={})


def reports(o, **flt):
    with SessionLocal() as db:
        q = select(func.count()).select_from(ServiceReport).where(ServiceReport.org_id == o["org_id"])
        for k, v in flt.items():
            q = q.where(getattr(ServiceReport, k) == v)
        return db.scalar(q)


# ---------------------------------------------------------------- R1·R2 같은 원본 반복 추출
def test_r1_same_page_reextract_reuses_lineage_and_revises_report(org):
    """D-1 수정: 같은 원본 재처리는 같은 계보의 새 버전, 승인은 기존 정본 개정(report_id·report_no 유지)."""
    o, admin = org, org["login"]()
    v = _values(org)
    doc = make_doc(o, {**v, "action_note": "합성 실링 교체 및 재점검"})   # 원본 쪽에 두 판독 근거가 모두 있음
    c1, l1, s1 = extract(o, doc, v)
    assert s1 == "VERIFIED", s1
    r1 = approve(admin, c1).json()
    c2, l2, s2 = extract(o, doc, {**v, "action": "합성 실링 교체 및 재점검"})   # 같은 문서·같은 쪽 재처리
    assert l2 == l1 and s2 == "VERIFIED"
    with SessionLocal() as db:
        assert db.get(RecordCandidate, c2).version == 2
    r2 = approve(admin, c2)
    assert r2.status_code == 200, r2.text
    assert r2.json()["report_id"] == r1["report_id"] and r2.json()["code"] == r1["code"]
    assert reports(o, source_document_id=doc) == 1
    with SessionLocal() as db:
        sr = db.get(ServiceReport, uuid.UUID(r1["report_id"]))
        assert sr.revision == 2 and sr.action == "합성 실링 교체 및 재점검" and sr.candidate_id == c2
        from app.models import AuditLog
        aud = db.query(AuditLog).filter(AuditLog.action == "report.revise", AuditLog.target_id == r1["report_id"]).one()
        assert aud.detail["changed"]["action"]["before"] == "합성 실링 교체"


def test_r2_same_page_reextract_with_ocr_variance_must_not_create_second_report(org):
    """R2 수정(OD-07): 재처리에서 날짜가 다르게 판독돼도 같은 원본 쪽은 정본 1건 — 날짜는 개정으로 바뀌고 이력이 남는다."""
    o, admin = org, org["login"]()
    v = _values(org)
    doc = make_doc(o, {**v, "visit_date2": "2026-03-05"})   # 원문에 두 날짜 표기(판독 흔들림 근거)
    c1, _, _ = extract(o, doc, v)
    assert approve(admin, c1).status_code == 200
    c2, _, s2 = extract(o, doc, {**v, "visit_date": "2026-03-05"})   # 재처리에서 방문일을 하루 다르게 판독
    assert s2 == "VERIFIED"
    assert approve(admin, c2).status_code == 200
    assert reports(o, source_document_id=doc) == 1
    with SessionLocal() as db:
        sr = db.scalar(select(ServiceReport).where(ServiceReport.source_document_id == doc))
        assert sr.occurred_at == date(2026, 3, 5) and sr.revision == 2


def test_r2b_superseded_old_version_cannot_be_approved_and_old_candidate_does_not_revert(org):
    o, admin = org, org["login"]()
    v = _values(org)
    doc = make_doc(o, {**v, "action_note": "합성 3차"})
    c1, _, _ = extract(o, doc, v)
    c2, _, _ = extract(o, doc, v)                       # 승인 전 재처리 → v1 은 SUPERSEDED
    with SessionLocal() as db:
        assert db.get(RecordCandidate, c1).status == "SUPERSEDED"
    assert approve(admin, c1).status_code == 409
    assert approve(admin, c2).status_code == 200
    c3, _, _ = extract(o, doc, {**v, "action": "합성 3차"})
    assert approve(admin, c3).status_code == 200
    assert approve(admin, c2).status_code == 409            # 이미 반영된 옛 버전으로 되돌리기 없음
    assert reports(o, source_document_id=doc) == 1


def test_r2c_rejected_lineage_is_not_continued(org):
    o, admin = org, org["login"]()
    v = _values(org)
    doc = make_doc(o, v)
    c1, l1, _ = extract(o, doc, v)
    assert admin.post(f"/api/candidates/{c1}/reject", json={"reason": "합성 반려"}).status_code == 200
    c2, l2, _ = extract(o, doc, v)
    assert l2 != l1                                          # 반려만 남은 계보는 잇지 않음


# ---------------------------------------------------------------- R3 등록 후 정정·재처리
def test_r3_approved_report_cannot_be_corrected_and_stays_unchanged(org):
    o, admin = org, org["login"]()
    v = _values(org)
    doc = make_doc(o, v)
    c1, _, _ = extract(o, doc, v)
    rep = approve(admin, c1).json()
    r = admin.patch(f"/api/candidates/{c1}", json={"fields": {"action": {"value": "합성 정정 조치", "verified_against_original": True}}, "reason": "정정 시도"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "NOT_EDITABLE", r.text   # 정본 정정 경로 없음(D-3, 기능 공백)
    with SessionLocal() as db:
        sr = db.get(ServiceReport, uuid.UUID(rep["report_id"]))
        assert sr.action == "합성 실링 교체" and sr.revision == 1
    assert reports(o, source_document_id=doc) == 1


# ---------------------------------------------------------------- R4 같은 후보 반복 승인
def test_r4_repeat_approve_same_candidate_is_idempotent(org):
    o, admin = org, org["login"]()
    v = _values(org)
    doc = make_doc(o, v)
    c1, _, _ = extract(o, doc, v)
    a = approve(admin, c1); b = approve(admin, c1)
    assert a.status_code == 200, a.text
    assert b.status_code in (200, 409), b.text
    if b.status_code == 200:
        assert b.json()["report_id"] == a.json()["report_id"]
    assert reports(o, source_document_id=doc) == 1


# ---------------------------------------------------------------- R5 동시 승인
def test_r5_concurrent_approve_of_two_candidates_same_key_creates_one_report(org):
    o = org
    v = _values(org)
    d1, d2 = make_doc(o, v), make_doc(o, v)      # 같은 리포트의 두 업로드(재스캔본) — 둘 다 아직 정본 없음
    c1, _, s1 = extract(o, d1, v)
    c2, _, s2 = extract(o, d2, v)
    assert s1 == s2 == "VERIFIED"                # 정본이 없을 때는 둘 다 통과(대기 후보끼리 중복 규칙 없음)
    a1, a2 = o["login"](), o["login"]()
    out = {}
    barrier = threading.Barrier(2)

    def go(cl, cid):
        barrier.wait(); out[cid] = approve(cl, cid)
    ts = [threading.Thread(target=go, args=(a1, c1)), threading.Thread(target=go, args=(a2, c2))]
    [t.start() for t in ts]; [t.join(60) for t in ts]
    codes = sorted(r.status_code for r in out.values())
    assert codes == [200, 409], {k: (r.status_code, r.text[:200]) for k, r in out.items()}
    assert reports(o, customer_id=o["customer_id"], occurred_at=date(2026, 3, 4)) == 1


def test_r5b_sequential_approve_of_two_pending_candidates_same_key(org):
    o, admin = org, org["login"]()
    v = _values(org)
    d1, d2 = make_doc(o, v), make_doc(o, v)
    c1, _, _ = extract(o, d1, v)
    c2, _, _ = extract(o, d2, v)
    assert approve(admin, c1).status_code == 200
    r = approve(admin, c2)                        # 승인 직전 재검증이 DUP-01 로 막는지
    assert r.status_code == 409, r.text
    assert reports(o, customer_id=o["customer_id"], occurred_at=date(2026, 3, 4)) == 1


# ---------------------------------------------------------------- R6 재스캔본
def test_r6_rescan_of_existing_report_flagged_and_not_registered(org):
    o, admin = org, org["login"]()
    v = _values(org)
    d1 = make_doc(o, v)
    c1, _, _ = extract(o, d1, v)
    assert approve(admin, c1).status_code == 200
    d2 = make_doc(o, v)   # 해시 다른 재스캔본
    c2, _, s2 = extract(o, d2, v)
    assert s2 == "NEEDS_INPUT"
    det = admin.get(f"/api/candidates/{c2}").json()
    assert "DUP-01" in [i["code"] for i in det["latest_case"]["items"]]
    assert approve(admin, c2).status_code == 409
    assert reports(o, customer_id=o["customer_id"]) == 1


def test_r6b_rescan_with_unreadable_serial_blocked_by_device_identification(org):
    o, admin = org, org["login"]()
    v = _values(org)
    d1 = make_doc(o, v)
    c1, _, _ = extract(o, d1, v)
    assert approve(admin, c1).status_code == 200
    v2 = {**v, "serial": None}
    d2 = make_doc(o, v2)
    c2, _, s2 = extract(o, d2, v2)
    assert s2 == "NEEDS_INPUT"                      # 장비 미식별(ENT-02)로 차단 — 장비를 확정하면 DUP-01 이 이어서 판정
    assert "ENT-02" in [i["code"] for i in admin.get(f"/api/candidates/{c2}").json()["latest_case"]["items"]]
    assert approve(admin, c2).status_code == 409
    assert reports(o, customer_id=o["customer_id"]) == 1


# ---------------------------------------------------------------- R7 업무 데이터 불변
def test_r7_blocked_duplicates_do_not_change_existing_business_data(org):
    o, admin = org, org["login"]()
    v = _values(org)
    d1 = make_doc(o, v)
    c1, _, _ = extract(o, d1, v)
    rep = approve(admin, c1).json()
    with SessionLocal() as db:
        before = {k: getattr(db.get(ServiceReport, uuid.UUID(rep["report_id"])), k) for k in ("symptom", "action", "outcome", "revision", "candidate_id", "occurred_at")}
    v2 = _values(org, symptom="합성 다른 증상", action="합성 다른 조치")
    d2 = make_doc(o, v2)
    c2, _, _ = extract(o, d2, v2)
    approve(admin, c2)
    with SessionLocal() as db:
        after = {k: getattr(db.get(ServiceReport, uuid.UUID(rep["report_id"])), k) for k in before}
        cand_status = db.get(RecordCandidate, c1).status
    assert after == before and cand_status == "APPROVED"
    assert reports(o, customer_id=o["customer_id"]) == 1


# ---------------------------------------------------------------- R8 Excel 매핑 재적용(같은 원본 반복 추출의 실제 API 경로)
def _wait(pred, timeout=60):
    import time
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        x = pred()
        if x:
            return x
        time.sleep(.2)
    raise AssertionError("timeout")


def test_r8_excel_mapping_reapply_does_not_duplicate_approved_rows(org):
    import io
    from openpyxl import Workbook
    from app.models import ImportMapping
    o, admin = org, org["login"]()
    w = Workbook(); q = w.active; q.title = "SR"
    q.append(["방문일", "병원명", "장비 모델", "일련번호", "담당자", "증상", "조치", "결과"])
    q.append(["2026-03-04", o["hospital"], "SX-100", o["serial"], "합성기사", "합성 누수 증상", "합성 실링 교체", "정상 작동 확인"])
    q.append(["2026-03-11", o["hospital"], "SX-100", o["serial"], "합성기사", "합성 소음", "합성 팬 청소", "정상 작동 확인"])
    buf = io.BytesIO(); w.save(buf)
    r = admin.post("/api/imports", data={"data_type": "SERVICE_REPORT", "attested": "true"},
                   files={"files": (f"srdup-{uuid.uuid4().hex}.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert r.status_code == 200, r.text
    doc = uuid.UUID(r.json()["results"][0]["document_id"])

    def cands():
        with SessionLocal() as db:
            xs = db.scalars(select(RecordCandidate).where(RecordCandidate.document_id == doc, RecordCandidate.status != "SUPERSEDED")).all()
            return [(x.candidate_id, x.row_no, x.status) for x in xs] if len(xs) == 2 and all(x.status != "VALIDATING" for x in xs) else None
    first = sorted(_wait(cands), key=lambda x: x[1])
    assert first[0][2] == "VERIFIED", first
    assert approve(admin, first[0][0]).status_code == 200            # 1행 승인
    with SessionLocal() as db:
        m = db.scalar(select(ImportMapping).where(ImportMapping.document_id == doc).order_by(ImportMapping.version.desc()))
        body = {"record_type": m.record_type, "header_row": m.header_row, "mapping": m.mapping}
    r = admin.put(f"/api/integration/mappings/{m.mapping_id}", json=body)   # 같은 매핑 재적용 = 같은 원본 재추출
    assert r.status_code == 200, r.text
    assert r.json()["candidates_created"] == 1                       # 승인 행은 재생성하지 않음
    assert reports(o, source_document_id=doc) == 1
    with SessionLocal() as db:
        rows = db.scalars(select(RecordCandidate.row_no).where(RecordCandidate.document_id == doc, RecordCandidate.status.not_in(("SUPERSEDED",)))).all()
    assert sorted(rows) == sorted({first[0][1], first[1][1]})
