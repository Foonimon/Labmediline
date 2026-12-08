"""관리자 SR OCR 재분석 시험(Owner 2026-12-08) — 격리 QA DB, 합성 문서만, 외부 호출 없음.

- 강화 OCR: 저대비·조명 얼룩/거꾸로 스캔 합성 SR 에서 기본 경로가 못 읽는 필수 필드를 복원
- 재분석 = 같은 계보의 새 버전(두 번째 계보·정본 없음), VERIFIED → 관리자 명의 직접 등록 1회(재실행·재시도 멱등)
- 필수 필드 누락은 NEEDS_INPUT 유지(값 생성 없음), 승인 정본은 덮어쓰지 않고 새 버전 검토 대기
- 비관리자 403, 장애 후 재시도 중복 없음
"""
import hashlib
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from app import jobs
from app.db import SessionLocal
from app.harness import versions
from app.ingest import ocr, storage, worker
from app.ingest.extract import norm_key
from app.main import app
from app.models import (Agent, AuditLog, Customer, CustomerAlias, Device, Document, EquipmentModel, HarnessVersion, ImportBatch, Org, RecordCandidate,
                        RecordRegistration, ServiceReport, User, WorkJob)
from app.security import hash_password
from tests.sr_ocr_synth import degrade, render, to_pdf

PW = "SR-reprocess-synthetic-only!"


@pytest.fixture
def org():
    sfx = uuid.uuid4().hex[:8]
    with SessionLocal() as db:
        o = Org(name="SR-reprocess synthetic " + sfx); db.add(o); db.flush()
        v = "srrx-" + sfx
        db.add(HarnessVersion(org_id=o.org_id, version=v, config=dict(versions.DEFAULT_CONFIG), status="ACTIVE"))
        users = {}
        for role in ("ADMIN", "STAFF"):
            u = User(org_id=o.org_id, email=f"srrx-{role.lower()}-{sfx}@demo.local", name="Synthetic " + role, role=role, password_hash=hash_password(PW))
            db.add(u); db.flush(); db.add(Agent(org_id=o.org_id, user_id=u.user_id, policy_version=v)); users[role] = u
        m = EquipmentModel(org_id=o.org_id, standard_name="AFIAS-6", manufacturer="Synthetic", synonyms=[]); db.add(m); db.flush()
        name = "합성재분석병원"  # 조직별 고유(새 조직) — OCR 이 안정적으로 읽는 고정 이름
        c = Customer(org_id=o.org_id, canonical_name=name, region="합성지역"); db.add(c); db.flush()
        db.add(CustomerAlias(org_id=o.org_id, customer_id=c.customer_id, alias=name, normalized=norm_key(name)))
        serial = "SYN-RX-4827"
        d = Device(org_id=o.org_id, customer_id=c.customer_id, model_id=m.model_id, model="AFIAS-6", serial_no=serial, status="ACTIVE", attributes={})
        db.add(d); db.flush()
        b = ImportBatch(org_id=o.org_id, name="srrx " + sfx, created_by=users["STAFF"].user_id)  # 직원이 올린 원본(관리자 실행 등록 확인)
        db.add(b); db.commit()
        data = dict(org_id=o.org_id, batch_id=b.batch_id, customer_id=c.customer_id, device_id=d.device_id, hospital=name, serial=serial,
                    admin_id=users["ADMIN"].user_id, emails={r: u.email for r, u in users.items()})
    clients = []

    def login(role="ADMIN"):
        cl = TestClient(app)
        r = cl.post("/api/auth/login", json={"email": data["emails"][role], "password": PW}); assert r.status_code == 200, r.text
        cl.headers.update({"X-Requested-With": "labmediline"}); clients.append(cl); return cl
    data["login"] = login
    yield data
    for cl in clients:
        cl.close()


def values(o, **kw):
    v = {"visit_date": "2026-03-04", "hospital": o["hospital"], "model": "AFIAS-6", "serial": o["serial"], "technician": "합성기사",
         "symptom": "합성 누수 증상", "action": "합성 실링 교체", "outcome": "정상 작동 확인"}
    v.update(kw)
    return {k: x for k, x in v.items() if x is not None}


def upload(o, img, process=True) -> uuid.UUID:
    """스캔 PDF 원본 저장 + 업로드 기본 처리(worker.process: 기본 OCR → 후보)."""
    with tempfile.TemporaryDirectory() as td:
        data = to_pdf(img, Path(td) / "s.pdf").read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    key = storage.originals_key(sha, "synthetic-sr.pdf")
    storage.save_original(key, data)
    with SessionLocal() as db:
        doc = Document(org_id=o["org_id"], batch_id=o["batch_id"], filename="synthetic-sr.pdf", data_type="SERVICE_REPORT", storage_key=key,
                       sha256=sha, size_bytes=len(data), mime="application/pdf",
                       # 시험이 직접 처리: 동시에 떠 있는 업로드 worker 가 가져가지 않도록 점유 표시(실제 업로드 = worker 점유 후 같은 process 호출)
                       status="PROCESSING" if process else "FAILED", locked_by="test-sr-reprocess",
                       lease_until=datetime.now(timezone.utc) + timedelta(hours=1))
        db.add(doc); db.commit()
        did = doc.document_id
    if process:
        worker.process(did)
    return did


def run_jobs(o, body, client=None):
    cl = client or o["login"]()
    r = cl.post("/api/admin/sr-reprocess", json=body)
    assert r.status_code == 202, r.text
    out = r.json()
    with SessionLocal() as db:
        ids = list(db.scalars(select(WorkJob.job_id).where(WorkJob.kind == "SR_REPROCESS", WorkJob.checkpoint["run_id"].astext == out["run_id"])))
    results = [jobs.claim_and_process(j) for j in ids]
    return out, results, cl


def lineage_rows(doc_id):
    with SessionLocal() as db:
        return db.scalars(select(RecordCandidate).where(RecordCandidate.document_id == doc_id).order_by(RecordCandidate.version)).all()


def count(model, **kw):
    with SessionLocal() as db:
        q = select(func.count()).select_from(model)
        for k, v in kw.items():
            q = q.where(getattr(model, k) == v)
        return db.scalar(q)


# ------------------------------------------------------------------ OCR
@pytest.mark.parametrize("case", [{"low_contrast": True}, {"upside_down": True}, {"upside_down": True, "angle": -6, "low_contrast": True}])
def test_enhanced_ocr_recovers_fields_default_misses(org, case):
    v = values(org)
    with tempfile.TemporaryDirectory() as td:
        pdf = to_pdf(degrade(render(v), **case), Path(td) / "s.pdf")
        base = ocr.process_page(pdf, "application/pdf", 1, Path(td))
        enh = ocr.process_page_enhanced(pdf, "application/pdf", 1, Path(td))
    sb, se = ocr.score_text(base.text, base.words, base.confidence), ocr.score_text(enh.text, enh.words, enh.confidence)
    assert sb[0] < 4 and se[0] == 4 and se > sb, (case, sb, se)
    assert "2026-03-04" in enh.text and org["hospital"] in enh.text.replace(" ", "")


def test_enhanced_ocr_is_deterministic(org):
    with tempfile.TemporaryDirectory() as td:
        pdf = to_pdf(degrade(render(values(org)), low_contrast=True), Path(td) / "s.pdf")
        a = ocr.process_page_enhanced(pdf, "application/pdf", 1, Path(td))
        b = ocr.process_page_enhanced(pdf, "application/pdf", 1, Path(td))
    assert (a.text, a.engine, a.confidence) == (b.text, b.engine, b.confidence)


# ------------------------------------------------------------------ 재분석 → 같은 계보 새 버전 → 등록
def test_reprocess_new_version_same_lineage_registers_once(org):
    doc = upload(org, degrade(render(values(org)), upside_down=True))
    before = lineage_rows(doc)
    assert len(before) == 1 and before[0].status in ("NEEDS_INPUT", "FAILED")  # 기본 OCR 은 거꾸로 스캔에서 필드를 못 읽음
    out, res, cl = run_jobs(org, {"document_ids": [str(doc)]})
    assert out["queued"] == 1 and res == ["SUCCEEDED"]
    rows = lineage_rows(doc)
    assert len({c.lineage_id for c in rows}) == 1 and [c.version for c in rows] == [1, 2]
    assert rows[0].status == "SUPERSEDED" and rows[1].status == "REGISTERED"
    with SessionLocal() as db:
        reg = db.get(RecordRegistration, rows[1].candidate_id)
        assert reg.registered_by == org["admin_id"] and reg.report_id
        rep = db.get(ServiceReport, reg.report_id)
        assert rep.occurred_at.isoformat() == "2026-03-04" and rep.customer_id == org["customer_id"] and rep.device_id == org["device_id"]
        assert rep.action == "합성 실링 교체"
        assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "sr.reprocess.document", AuditLog.target_id == str(doc))) == 1
    st = cl.get("/api/admin/sr-reprocess/status", params={"run_id": out["run_id"]}).json()
    assert st["state"] == "DONE" and st["counts"]["done"] == 1 and st["counts"]["registered"] == 1 and st["counts"]["pages_improved"] == 1
    # 재실행: 판독이 나아지지 않으면 새 버전·등록 없음(멱등)
    out2, res2, _ = run_jobs(org, {"document_ids": [str(doc)]}, cl)
    assert res2 == ["SUCCEEDED"]
    assert len(lineage_rows(doc)) == 2
    assert count(ServiceReport, source_document_id=doc) == 1 and count(RecordRegistration, candidate_id=rows[1].candidate_id) == 1
    st2 = cl.get("/api/admin/sr-reprocess/status").json()
    assert st2["run_id"] == out2["run_id"] and st2["counts"]["registered"] == 0 and st2["counts"]["unchanged"] == 1


def test_missing_required_field_stays_needs_input(org):
    doc = upload(org, degrade(render(values(org, action=None)), upside_down=True))
    out, res, cl = run_jobs(org, {"document_ids": None, "status_filter": "NEEDS_INPUT"})
    assert str(doc) in out["document_ids"] and "SUCCEEDED" in res
    rows = lineage_rows(doc)
    assert rows[-1].version == 2 and rows[-1].status == "NEEDS_INPUT" and len({c.lineage_id for c in rows}) == 1
    with SessionLocal() as db:
        from app import candidates as svc
        f = {x.field_name: x for x in svc.fields_of(db, rows[-1].candidate_id)}
        assert f["action"].raw_value is None and f["visit_date"].normalized_value == "2026-03-04"  # 없는 값은 만들지 않음
    assert count(ServiceReport, source_document_id=doc) == 0 and count(RecordRegistration, candidate_id=rows[-1].candidate_id) == 0
    st = cl.get("/api/admin/sr-reprocess/status").json()
    assert st["counts"]["needs_input"] >= 1


def test_failed_ocr_document_recovered(org):
    """기본 OCR 이 글자를 전혀 못 읽어 실패(FAILED)한 저대비 스캔 → 재분석으로 쪽 판독·후보 생성·등록."""
    doc = upload(org, degrade(render(values(org)), low_contrast=True), process=False)  # 업로드 OCR 재시도 한도 소진(FAILED) 상태 모의
    with tempfile.TemporaryDirectory() as td:  # 기본 경로는 이 원본에서 글자를 읽지 못함(그래서 FAILED)
        with SessionLocal() as db:
            d = db.get(Document, doc)
            assert not ocr.process_page(storage.original_path(d.storage_key), d.mime, 1, Path(td)).text.strip()
    assert lineage_rows(doc) == []
    out, res, _ = run_jobs(org, {"status_filter": "FAILED"})
    assert str(doc) in out["document_ids"] and res == ["SUCCEEDED"]
    rows = lineage_rows(doc)
    assert [c.version for c in rows] == [1] and rows[0].status == "REGISTERED"
    with SessionLocal() as db:
        assert db.get(Document, doc).status == "REGISTERED"
    assert count(ServiceReport, source_document_id=doc) == 1


def test_approved_report_not_overwritten(org):
    doc = upload(org, render(values(org)))  # 깨끗한 스캔 → 기본 OCR 로 VERIFIED
    first = lineage_rows(doc)[-1]
    assert first.status == "VERIFIED", first.status
    admin = org["login"]()
    r = admin.post(f"/api/candidates/{first.candidate_id}/approve", json={"expected_version": first.version})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        rep = db.scalar(select(ServiceReport).where(ServiceReport.source_document_id == doc))
        rid, rcand, rrev = rep.report_id, rep.candidate_id, rep.revision
    # 강화 판독이 더 나으면(신뢰도) 새 버전만 생기고 정본은 그대로
    with SessionLocal() as db:
        db.execute(text("update pages set confidence=50 where document_id=:d"), {"d": doc}); db.commit()
    out, res, _ = run_jobs(org, {"document_ids": [str(doc)]}, admin)
    assert res == ["SUCCEEDED"]
    rows = lineage_rows(doc)
    assert len({c.lineage_id for c in rows}) == 1 and rows[-1].version == 2 and rows[-1].status == "VERIFIED"
    with SessionLocal() as db:
        reps = db.scalars(select(ServiceReport).where(ServiceReport.source_document_id == doc)).all()
        assert len(reps) == 1 and reps[0].report_id == rid and reps[0].candidate_id == rcand and reps[0].revision == rrev
        assert db.get(RecordRegistration, rows[-1].candidate_id) is None
        j = db.scalar(select(WorkJob).where(WorkJob.checkpoint["run_id"].astext == out["run_id"]))
        assert j.checkpoint["result"]["revision_review"] == 1 and j.checkpoint["result"]["registered"] == 0
        assert j.checkpoint["previous_pages"]["1"]["ocr_text"]  # 이전 판독 원문 보존


def test_non_admin_forbidden(org):
    staff = org["login"]("STAFF")
    assert staff.post("/api/admin/sr-reprocess", json={"document_ids": None}).status_code == 403
    assert staff.get("/api/admin/sr-reprocess/status").status_code == 403
    assert staff.get("/api/admin/sr-reprocess/candidates").status_code == 403


def test_other_org_document_not_selected(org):
    doc = upload(org, render(values(org)), process=False)
    other = TestClient(app)
    r = other.post("/api/auth/login", json={"email": "admin@demo.local", "password": "Demo!2026"}); assert r.status_code == 200
    other.headers.update({"X-Requested-With": "labmediline"})
    out = other.post("/api/admin/sr-reprocess", json={"document_ids": [str(doc)]}).json()
    assert out["queued"] == 0
    other.close()


def test_crash_before_commit_retry_no_duplicates(org):
    doc = upload(org, degrade(render(values(org)), upside_down=True))
    assert lineage_rows(doc)[-1].status in ("NEEDS_INPUT", "FAILED")
    admin = org["login"]()
    out = admin.post("/api/admin/sr-reprocess", json={"document_ids": [str(doc)]}).json()
    with SessionLocal() as db:
        jid = db.scalar(select(WorkJob.job_id).where(WorkJob.checkpoint["run_id"].astext == out["run_id"]))
    jobs.inject_fault("sr_reprocess_before_commit")
    try:
        assert jobs.claim_and_process(jid) == "CRASHED"
    finally:
        jobs.clear_faults()
    assert len(lineage_rows(doc)) == 1 and count(ServiceReport, source_document_id=doc) == 0  # 반영 트랜잭션 롤백
    with SessionLocal() as db:
        j = db.get(WorkJob, jid)
        assert j.status == "RUNNING" and "page:1" in j.checkpoint["steps_done"]  # 쪽 OCR 결과는 checkpoint 에 남음
        db.execute(text("update work_jobs set lease_until=now()-interval '1 second' where job_id=:j"), {"j": jid}); db.commit()
    assert jobs.claim_and_process(jid) == "SUCCEEDED"
    assert jobs.claim_and_process(jid) is None  # 완료 업무 재실행 없음
    rows = lineage_rows(doc)
    assert [c.version for c in rows] == [1, 2] and rows[-1].status == "REGISTERED"
    assert count(ServiceReport, source_document_id=doc) == 1 and count(RecordRegistration, candidate_id=rows[-1].candidate_id) == 1
    with SessionLocal() as db:
        assert db.get(WorkJob, jid).attempts == 2
