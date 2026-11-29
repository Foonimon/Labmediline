"""필수 QA (실행 프롬프트 §4, Owner A1~A6 QA 항목) — 합성 데이터 기준 결과이며 운영 무오류 보장이 아님."""
import shutil
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import select

from app import cbr
from app.config import REPO_DIR, get_settings
from app.db import SessionLocal
from app.harness import orchestrator
from app.ingest import ocr, storage, worker
from app.models import (Document, FailureCase, JobLog, OrchestratorRequest, Page, RecordCandidate, RegressionCase, ServiceReport, SessionInbox,
                        User, WebSearchRequest, WebSource)
from app.security import allowed_customer_ids

from .conftest import run_chat

SCANS = get_settings().fixtures_dir / "scans"


def _db():
    return SessionLocal()


# ------------------------------------------------------------------ 인증·권한·세션
def test_unauthenticated_and_csrf(staff_a):
    from fastapi.testclient import TestClient
    from app.main import app

    anon = TestClient(app)
    assert anon.get("/api/sessions").status_code == 401
    assert anon.get("/api/auth/session").json() == {"authenticated": False}
    no_csrf = TestClient(app)
    no_csrf.post("/api/auth/login", json={"email": "staff.a@demo.local", "password": "Demo!2026"})
    assert no_csrf.post("/api/sessions", json={}).status_code == 403  # CSRF 헤더 없음


def test_session_isolation_and_restore(staff_a, staff_b):
    sid, run = run_chat(staff_a, "A병원 DPH20-1001 QC가 또 이상하대.")
    assert run["status"] == "COMPLETED"
    assert staff_b.get(f"/api/sessions/{sid}/messages").status_code == 404      # 타 직원 세션 차단
    assert staff_b.get(f"/api/v1/agent/runs/{run['run_id']}").status_code == 404
    from .conftest import client_for

    again = client_for("staff.a@demo.local")                                     # 재로그인 후 복원
    msgs = again.get(f"/api/sessions/{sid}/messages").json()["items"]
    assert [m["role"] for m in msgs][:2] == ["user", "assistant"]


def test_customer_scope_denied(staff_b):
    names = [c["canonical_name"] for c in staff_b.get("/api/customers").json()["items"]]
    assert sorted(names) == ["가람내과의원", "다온의원"]
    _, run = run_chat(staff_b, "라온검진센터 장비 오류 이력 알려줘")
    msg = run["assistant_message"]
    assert msg["content_blocks"].get("retrieval_status") == "DENIED" or "권한" in msg["content"]


def test_duplicate_run_request_idempotent(staff_a):
    sid = staff_a.post("/api/sessions", json={}).json()["session_id"]
    body = {"session_id": sid, "text": "안녕하세요", "request_id": "req-dup-" + uuid.uuid4().hex}
    r1 = staff_a.post("/api/v1/agent/runs", json=body).json()
    r2 = staff_a.post("/api/v1/agent/runs", json=body).json()
    assert r1["run_id"] == r2["run_id"] and r2["created"] is False


# ------------------------------------------------------------------ 자동 조회 · EMPTY/ERROR/AMBIGUOUS
def test_auto_retrieval_and_empty_vs_ambiguous(staff_a):
    _, run = run_chat(staff_a, "A병원 DPH20-1001 QC가 또 이상하대.")
    ev = run["assistant_message"]["content_blocks"]["evidence"]
    assert ev["context"]["customer_name"].startswith("가람내과의원")
    assert ev["service_history"]["status"] in ("OK", "EMPTY")
    assert ev["qc_history"] and ev["qc_history"][0]["status"] in ("OK", "EMPTY")
    for q in ev["qc_history"]:
        for r in q["records"]:   # 표시 수치 = DB 원본
            assert r["value_raw"] is not None
    _, amb = run_chat(staff_a, "나래병원 장비 부팅이 느리대")
    assert amb["status"] == "NEEDS_INPUT" and len(amb["assistant_message"]["content_blocks"]["options"]) == 2


def test_unapproved_not_in_public_search(staff_a):
    # 지역 누락 나래병원 스캔(검수 대기)의 '장비 부팅 지연' 은 승인 정본 검색에 나오면 안 된다
    res = staff_a.get("/api/reports?q=부팅 지연").json()
    assert all("부팅 지연" not in (r["symptom"] or "") or r["customer_region"] for r in res["items"])
    db = _db()
    pending = db.scalars(select(RecordCandidate).where(RecordCandidate.status.in_(["NEEDS_INPUT", "FAILED"]), RecordCandidate.record_type == "SERVICE_REPORT")).all()
    assert pending  # 실패 데이터는 삭제되지 않고 보존
    assert db.scalar(select(ServiceReport).where(ServiceReport.candidate_id.in_([c.candidate_id for c in pending]))) is None


# ------------------------------------------------------------------ 수입·OCR·중복·재개
def test_corrupt_pdf_failed_not_fabricated():
    db = _db()
    d = db.scalar(select(Document).where(Document.filename.like("SR-2026-099%")))
    assert d.status == "FAILED" and "INVALID_FILE" in (d.last_error or "")
    assert db.scalar(select(RecordCandidate).where(RecordCandidate.document_id == d.document_id)) is None


def test_duplicate_upload_blocked(admin):
    f = SCANS / "SR-2026-001_가람_DPH20.png"
    r = admin.post("/api/imports", data={"data_type": "SERVICE_REPORT", "attested": "true"}, files={"files": (f.name, f.read_bytes(), "image/png")}).json()
    assert r["results"][0]["outcome"] == "DUPLICATE" and r["reconciliation"]["reconciled"] is True


def test_upload_requires_attestation(admin):
    f = SCANS / "SR-2026-001_가람_DPH20.png"
    r = admin.post("/api/imports", data={"data_type": "SERVICE_REPORT", "attested": "false"}, files={"files": (f.name, f.read_bytes(), "image/png")})
    assert r.status_code == 422


def test_worker_resume_after_interruption():
    """2쪽 스캔 PDF: 1쪽 처리 후 중단(lease 만료) → 재시작 시 2쪽만 처리.
    백그라운드 worker 와의 경합을 피하려고 처음부터 '처리 중 중단' 상태로 DB 에 직접 만든다."""
    from app.models import ImportBatch

    src = SCANS / "SR-2026-004_수원나래_AFIAS6.pdf"
    data = src.read_bytes() + f"\n%resume-test {uuid.uuid4().hex}\n".encode()
    db = _db()
    admin_u = db.scalar(select(User).where(User.email == "admin@demo.local"))
    sha = storage.sha256_bytes(data)
    key = storage.originals_key(sha, "resume_test.pdf")
    storage.save_original(key, data)
    batch = ImportBatch(org_id=admin_u.org_id, name="QA resume test", created_by=admin_u.user_id)
    db.add(batch)
    db.flush()
    doc = Document(org_id=admin_u.org_id, batch_id=batch.batch_id, filename="resume_test.pdf", storage_key=key, sha256=sha, size_bytes=len(data),
                   mime="application/pdf", data_type="SERVICE_REPORT", status="PROCESSING", attempts=1, checkpoint_page=1, page_count=2,
                   lease_until=datetime.now(timezone.utc) - timedelta(minutes=5), locked_by="crashed-worker")
    db.add(doc)
    db.flush()
    p1 = ocr.process_page(storage.original_path(key), doc.mime, 1, storage.derived_dir(str(doc.document_id)))
    db.add(Page(document_id=doc.document_id, page_no=1, status="DONE", text_source=p1.text_source, ocr_text=p1.text, words=p1.words, width=p1.width, height=p1.height,
                ocr_engine=p1.engine, engine_version=p1.engine_version))  # worker 가 기록하는 출처 필드와 동일하게(중단 전 처리 완료 페이지)
    db.add(Page(document_id=doc.document_id, page_no=2, status="PENDING"))
    db.commit()
    doc_id = doc.document_id
    for _ in range(100):  # lease 만료 문서는 (백그라운드 worker 또는 여기서) 회수되어야 한다
        db.expire_all()
        if db.get(Document, doc_id).status != "PROCESSING" or db.get(Document, doc_id).locked_by != "crashed-worker":
            break
        got = worker.claim(db)
        if got:
            worker.process(got)
    for _ in range(120):
        db.expire_all()
        if db.get(Document, doc_id).status in ("NEEDS_REVIEW", "FAILED"):
            break
        import time

        time.sleep(0.5)
    pages_done = [lg.detail for lg in db.scalars(select(JobLog).where(JobLog.document_id == doc_id, JobLog.event == "PAGE_DONE"))]
    assert pages_done and all(x.startswith("page=2") for x in pages_done), pages_done   # 1쪽은 재처리하지 않음 (체크포인트)
    assert db.get(Document, doc_id).status == "NEEDS_REVIEW"


# ------------------------------------------------------------------ 검증·승인 게이트
def test_numeric_mismatch_blocks_approval(admin):
    db = _db()
    import time
    f = SCANS / "SR-2026-001_가람_DPH20.png"
    # Unique upload with the same image content and a distinct trailing marker.
    data = f.read_bytes() + uuid.uuid4().hex.encode()
    uploaded = admin.post("/api/imports", data={"data_type": "SERVICE_REPORT", "attested": "true"},
                          files={"files": ("qa_numeric_" + uuid.uuid4().hex + ".png", data, "image/png")})
    assert uploaded.status_code == 200, uploaded.text
    doc_id = uuid.UUID(uploaded.json()["results"][0]["document_id"])
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        db.expire_all()
        c = db.scalar(select(RecordCandidate).where(RecordCandidate.document_id == doc_id, RecordCandidate.status != "SUPERSEDED"))
        if c and c.status not in ("VALIDATING", "APPROVED", "REJECTED"):
            break
        time.sleep(.2)
    assert c and c.status not in ("VALIDATING", "APPROVED", "REJECTED")
    det = admin.get(f"/api/candidates/{c.candidate_id}").json()
    row = next(r for r in det["rows"] if r["analyte"] == "CRP")
    new = admin.patch(f"/api/candidates/{c.candidate_id}", json={"rows": [{"row_no": row["row_no"], "value": "15.2"}], "reason": "QA: 잘못된 수치 입력"}).json()
    codes = [i["code"] for i in new["latest_case"]["items"]]
    assert "NUM-01" in codes and new["status"] == "FAILED"
    r = admin.post(f"/api/candidates/{new['candidate_id']}/approve", json={})
    assert r.status_code == 409
    # 관리자 점수로 우회 불가
    admin.post(f"/api/quality/cases/{new['latest_case']['case_id']}/reviews", json={"verdict": "FALSE_POSITIVE", "score": 100, "comment": "우회 시도"})
    assert admin.post(f"/api/candidates/{new['candidate_id']}/approve", json={}).status_code == 409


def test_master_first_unlinked_preserved():
    db = _db()
    c = db.scalars(select(RecordCandidate).where(RecordCandidate.record_type == "QC", RecordCandidate.customer_id.is_(None))).all()
    assert c, "미등록 시리얼 QC 행은 미연결로 보존되어야 함"
    assert all(x.status in ("NEEDS_INPUT", "FAILED") for x in c)


def test_same_name_customer_not_auto_merged():
    db = _db()
    from app import integration as integ

    pend = [c for c in db.scalars(select(RecordCandidate).where(RecordCandidate.record_type == "CUSTOMER", RecordCandidate.status == "NEEDS_INPUT"))
            if integ.norm_values(db, c).get("region") == "서울 서초"]
    assert pend, "가람내과의원(서울 서초)은 DUP-02 로 대기"


# ------------------------------------------------------------------ CBR (A5 QA)
def _staff_ctx(email="staff.a@demo.local"):
    db = _db()
    u = db.scalar(select(User).where(User.email == email))
    return db, u, allowed_customer_ids(db, u)


@pytest.mark.parametrize("text", ["7180 누수", "7180 누액이 계속", "LX-7180 leak 발생", "7180 액체 유출"])
def test_symptom_expansion_variants(text):
    db, u, al = _staff_ctx()
    assert cbr.resolve_equipment_model(db, u.org_id, text)["models"][0]["model"] == "LX-7180"
    assert cbr.classify_symptom(db, u.org_id, text) == ["LEAK"]


def test_cbr_statistics_exact():
    db, u, al = _staff_ctx()
    agg = cbr.aggregate(db, u.org_id, al, "LX-7180", ["LEAK"])
    s = agg["stats"]
    assert (s["customers"], s["devices"], s["unique_cases"], s["visits"]) == (5, 5, 6, 8)           # 반복 방문 병합
    r = s["resolution"]
    assert (r["resolved"], r["partial"], r["unresolved"], r["unknown"], r["confirmed"]) == (4, 1, 0, 1, 5)
    assert r["rate"] == pytest.approx(0.8)                                                        # 결과 확인 사례 기준
    rec = s["recurrence"]
    assert (rec["recurred"], rec["eligible"], rec["insufficient"]) == (1, 3, 1)                     # 관찰 미충족 제외
    assert s["source_coverage"]["rate"] == 1.0
    assert cbr.validate_sources(db, u.org_id, al, agg, "LX-7180", ["LEAK"])["status"] == "PASS"
    # Numerator unchanged, but denominator/rate falsified: independent SQL must reject.
    from copy import deepcopy
    for group, field, value in (("resolution","confirmed",6), ("resolution","rate",0.9),
                                ("recurrence","eligible",4), ("recurrence","recurred",2),
                                ("recurrence","rate",0.9)):
        bad = dict(agg, stats=deepcopy(s))
        bad["stats"][group][field]=value
        validation=cbr.validate_sources(db,u.org_id,al,bad,"LX-7180",["LEAK"])
        assert validation["status"]=="FAIL" and any(f"{group}.{field}" in e for e in validation["failed"])


def test_similar_model_excluded():
    db, u, al = _staff_ctx()
    m = cbr.resolve_equipment_model(db, u.org_id, "7180 누수")
    assert m["excluded_similar"] == ["LX-7810"]
    assert all(c.model == "LX-7180" for c in cbr.aggregate(db, u.org_id, al, "LX-7180", ["LEAK"])["cases"])


def test_combined_action_not_attributed():
    db, u, al = _staff_ctx()
    acts = {a["action_type"]: a for a in cbr.aggregate(db, u.org_id, al, "LX-7180", ["LEAK"])["actions"]}
    assert acts["PUMP_REPLACE"]["isolated_confirmed"] == 0 and acts["PUMP_REPLACE"]["combined_confirmed"] == 1
    assert acts["TUBE_REPLACE"]["isolated_resolved"] == 1 and acts["TUBE_REPLACE"]["isolated_confirmed"] == 2


def test_prohibited_action_blocked_and_old_manual_flagged():
    db, u, al = _staff_ctx()
    agg = cbr.aggregate(db, u.org_id, al, "LX-7180", ["LEAK"])
    g, _, old = cbr.guidelines_for(db, u.org_id, "LX-7180")
    rank = cbr.rank_actions(agg, g, old, agg["params"])
    adhesive = next(r for r in rank if r["action_type"] == "ADHESIVE_SEAL")
    assert adhesive["excluded"] and "rank" not in adhesive
    assert rank[0]["action_type"] == "LINE_INSPECT"                                                # 제조사 필수 선행 우선
    fitting = next(r for r in rank if r["action_type"] == "FITTING_TIGHTEN")
    assert any("구버전" in f for f in fitting["flags"])


def test_missing_outcome_is_unknown_and_no_followup_unknown():
    assert cbr.classify_outcome(None) == "UNKNOWN" and cbr.classify_outcome("원문 확인 필요") == "UNKNOWN"
    assert cbr.classify_outcome("누액 감소, 소량 잔존") == "PARTIAL"
    db = _db()
    c = db.scalar(select(FailureCase).where(FailureCase.serial_no == "LX7180-03"))
    assert c.resolution_status == "PARTIAL" and c.recurrence_status == "UNKNOWN"


def test_rag_topk_vs_sql_total(staff_a):
    _, run = run_chat(staff_a, "7180 장비 누수 문제가 반복되는데 타병원은 보통 어떻게 처리했어?")
    res = run["assistant_message"]["content_blocks"]["evidence"]["cbr"]
    assert res["status"] == "COMPLETED" and res["scope"]["sql_total_cases"] == 6
    assert res["stats"]["unique_cases"] == 6 and res["validation"]["status"] == "PASS"
    # 표시 수치 = SQL 원본 (응답 문장 수치 검증)
    assert run["verification"]["status"] == "PASS"
    assert "DEMO" in run["assistant_message"]["content"]


def test_cbr_no_evidence_questions(staff_a):
    _, r1 = run_chat(staff_a, "7180 장비 화면이 깨지는데 타병원은 어떻게 처리했어?")
    assert r1["assistant_message"]["content_blocks"]["evidence"]["cbr"]["status"] == "INSUFFICIENT"
    _, r2 = run_chat(staff_a, "9999 장비 누수 타병원은 어떻게 처리했어?")
    assert "cbr" not in r2["assistant_message"]["content_blocks"]["evidence"]


def test_cbr_scope_respects_permissions():
    db, u, al = _staff_ctx("staff.b@demo.local")
    s = cbr.aggregate(db, u.org_id, al, "LX-7180", ["LEAK"])["stats"]
    assert s["customers"] <= 2 and s["unique_cases"] == 3                                            # 가람 2 + 다온 1 만


def test_orchestrator_failure_recorded_and_retry(staff_a, monkeypatch):
    db, u, al = _staff_ctx()
    sid = staff_a.post("/api/sessions", json={}).json()["session_id"]
    req = orchestrator.request_analysis(db, user=u, session_id=uuid.UUID(sid), run_id=None, text="7180 누수 타병원은 어떻게 처리했어")
    db.commit()
    real = cbr.aggregate
    monkeypatch.setattr(cbr, "aggregate", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("simulated DB timeout")))
    res = orchestrator.execute(db, req)
    db.commit()
    assert res["status"] == "FAILED" and db.get(OrchestratorRequest, req.request_id).error
    monkeypatch.setattr(cbr, "aggregate", real)
    out = staff_a.post(f"/api/cbr/requests/{req.request_id}/retry").json()
    assert out["status"] == "COMPLETED" and out["attempts"] == 2


def test_case_revision_preserves_original(admin):
    db = _db()
    c = db.scalar(select(FailureCase).where(FailureCase.serial_no == "LX7180-05"))
    r = admin.patch(f"/api/cbr/cases/{c.failure_case_id}", json={"field": "resolution_status", "value": "RESOLVED", "reason": "QA: 후속 통화로 해결 확인(합성)"})
    assert r.status_code == 200
    db2 = _db()
    c2 = db2.scalar(select(FailureCase).where(FailureCase.serial_no == "LX7180-05"))
    assert c2.resolution_status == "RESOLVED"
    rep = db2.scalar(select(ServiceReport).join(Document, Document.document_id == ServiceReport.source_document_id).where(ServiceReport.outcome == "원문 확인 필요"))
    assert rep is not None  # 원본 리포트 값은 변경되지 않음
    admin.patch(f"/api/cbr/cases/{c2.failure_case_id}", json={"field": "resolution_status", "value": "UNKNOWN", "reason": "QA: 원상 복구"})


# ------------------------------------------------------------------ 웹 검색 통제 (A3)
def test_web_query_sanitized_and_injection_blocked(staff_a):
    _, run = run_chat(staff_a, "가람내과의원 DPH20-1001 QC 12.5 나왔는데 제조사 매뉴얼 권고 확인해줘")
    web = run["assistant_message"]["content_blocks"]["evidence"]["web"]
    assert web["is_mock"] is True
    q = web["query"] or ""
    assert "가람" not in q and "1001" not in q and "12.5" not in q
    db = _db()
    req = db.scalar(select(WebSearchRequest).where(WebSearchRequest.run_id == uuid.UUID(run["run_id"])))
    srcs = db.scalars(select(WebSource).where(WebSource.search_id == req.search_id)).all()
    assert any(s.verification_status == "BLOCKED" for s in srcs)                                    # 블로그 인젝션 차단
    assert srcs[0].tier == "MANUFACTURER"                                                            # 공식 출처 우선


def test_internal_only_setting_skips_web(staff_a):
    sid = staff_a.post("/api/sessions", json={}).json()["session_id"]
    staff_a.patch(f"/api/sessions/{sid}", json={"search_mode": "INTERNAL_ONLY"})
    _, run = run_chat(staff_a, "DPH20 매뉴얼 권고 알려줘", session_id=sid)
    assert run["assistant_message"]["content_blocks"]["evidence"]["web"]["status"] == "SKIPPED_BY_SETTING"


# ------------------------------------------------------------------ Staging → 승인 → 통합 메모리 전달 (A4)
def test_work_record_staging_to_memory_delivery(staff_a, staff_b, admin):
    sid_a, _ = run_chat(staff_a, "A병원 DPH20-1002 카트리지 인식 오류가 다시 났어. 리더부 청소했고 정상이라고 연락 받았어.")
    rec = staff_a.get(f"/api/sessions/{sid_a}/work-record").json()["record"]
    assert rec["data"]["confirmed_cause"]["status"] == "UNCONFIRMED"
    assert rec["data"]["outcome_verification"] == "STAFF_REPORTED"
    assert rec["data"]["occurred_at"]["status"] == "UNCONFIRMED"                                    # 날짜 미언급 → 임의 생성 안 함
    pre = staff_a.post(f"/api/sessions/{sid_a}/work-record/submit").json()
    assert pre["candidate_status"] == "NEEDS_INPUT" and any(i["code"] == "EXT-01" for i in pre["items"])   # 필수 누락 → 차단
    import random

    used = {d for d in _db().scalars(select(ServiceReport.occurred_at))}                             # 반복 실행 누적 시 날짜 충돌(DUP-01) 방지:
    days = [(datetime(2020, 1, 1) + timedelta(days=k)).date() for k in range(2400)]                   # 아직 쓰이지 않은 날짜 중에서 선택
    day = random.choice([d for d in days if d not in used]).isoformat()
    staff_a.patch(f"/api/sessions/{sid_a}/work-record", json={"edits": {"occurred_at": day}})       # 직원 확인·수정
    sub = staff_a.post(f"/api/sessions/{sid_a}/work-record/submit").json()
    assert sub["candidate_status"] == "VERIFIED", sub["items"]
    cid = sub["candidate_id"]
    assert _db().scalar(select(ServiceReport).where(ServiceReport.candidate_id == uuid.UUID(cid))) is None   # 승인 전 정본·공용 노출 0
    sid_b, _ = run_chat(staff_b, "A병원 DPH20 장비 상태 어때?")                                     # B 세션 맥락 = 가람(권한 있음)
    r = admin.post(f"/api/candidates/{cid}/approve", json={})
    assert r.status_code == 200, r.text
    db = _db()
    inbox = db.scalars(select(SessionInbox).where(SessionInbox.session_id == uuid.UUID(sid_b))).all()
    assert inbox, "승인 지식이 권한 있는 관련 세션에 전달되어야 함"


def test_regression_registration(admin):
    cases = admin.get("/api/quality/cases?outcome=FAIL&page_size=1").json()["items"]
    cid = cases[0]["case_id"]
    r = admin.post(f"/api/quality/cases/{cid}/reviews", json={"verdict": "AGREE", "comment": "QA: 올바른 결과 = 승인 차단 유지", "register_regression": True})
    assert r.status_code == 200
    assert _db().scalar(select(RegressionCase).where(RegressionCase.case_id == uuid.UUID(cid))) is not None


def test_dictionary_versioning(admin):
    v0 = admin.get("/api/cbr/symptoms").json()["version"]
    word = f"물샘{uuid.uuid4().hex[:4]}"
    r = admin.post("/api/cbr/symptoms/LEAK/synonyms", json={"synonym": word, "reason": "QA: 직원 표현 추가"})
    assert r.status_code == 200 and r.json()["version"] == v0 + 1
    db, u, _ = _staff_ctx()
    assert cbr.classify_symptom(db, u.org_id, f"7180 {word}") == ["LEAK"]
    assert admin.post("/api/cbr/symptoms/QC_OUT/synonyms", json={"synonym": word, "reason": "충돌"}).status_code == 409


def test_login_lockout_and_public_config():
    """임시 공개 검수 대비: 반복 실패 제한(이메일·접속지 기준)과 로그인 화면 설정 API."""
    from fastapi.testclient import TestClient
    from app.api import auth
    from app.main import app

    c = TestClient(app)
    assert c.get("/api/auth/config").json() == {"show_demo_accounts": True}  # 기본(로컬) 모드
    hdr = {"X-Forwarded-For": "203.0.113.7"}
    try:
        for _ in range(5):
            assert c.post("/api/auth/login", json={"email": "nobody@demo.local", "password": "x"}, headers=hdr).status_code == 401
        r = c.post("/api/auth/login", json={"email": "nobody@demo.local", "password": "x"}, headers=hdr)
        assert r.status_code == 429
        # 같은 접속지에서는 올바른 계정이라도 제한 시간 동안 차단
        assert c.post("/api/auth/login", json={"email": "staff.a@demo.local", "password": "Demo!2026"}, headers=hdr).status_code == 429
        # 다른 접속지의 정상 로그인은 영향 없음
        assert c.post("/api/auth/login", json={"email": "staff.a@demo.local", "password": "Demo!2026"},
                      headers={"X-Forwarded-For": "198.51.100.9"}).status_code == 200
    finally:
        auth._fails.clear()
