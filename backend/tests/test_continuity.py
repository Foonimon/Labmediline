"""A9 PHASE 7 — 업무 연속성·맥락 관리·장애 복구 테스트 (모의 모델 기준: 토큰은 MOCK 추정치).
서버 강제 종료는 jobs.SimulatedCrash(BaseException)로 모의한다: 업무가 RUNNING·lease 보유 상태로 남는 것이 실제 프로세스 사망과 같다."""
import threading
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text, update

from app import jobs
from app.config import get_settings
from app.db import SessionLocal
from app.models import (AgentRun, ChatSession, ContextCheckpoint, ContextHandoff, ContextUsage, Message, OrchestratorRequest,
                        ValidationCase, WorkJob)
from tests.conftest import run_chat


def _db():
    return SessionLocal()


def _job(db, run_id):
    return db.scalar(select(WorkJob).where(WorkJob.idempotency_key == f"run:{run_id}"))


def _expire(job_id):
    db = _db()
    db.execute(update(WorkJob).where(WorkJob.job_id == job_id).values(lease_until=datetime.now(timezone.utc) - timedelta(seconds=1)))
    db.commit()
    db.close()


def _wait_terminal(run_id, timeout=20.0):
    import time as _t
    end = _t.time() + timeout
    while _t.time() < end:
        db = _db()
        st = db.get(AgentRun, run_id).status
        db.close()
        if st in ("COMPLETED", "FAILED", "CANCELLED", "NEEDS_INPUT"):
            return st
        _t.sleep(0.3)
    return st


def _assistant_count(db, run_id):
    return db.scalar(select(Message).where(Message.run_id == run_id, Message.role == "assistant").with_only_columns(text("count(*)")))


# ------------------------------------------------------------------ 7.1 맥락
LONG = "참고로 지난번 점검 기록을 길게 정리하면, " + "배관 연결부와 시약 라인을 순서대로 확인했고 특이 소견은 기록지에 남겼습니다. " * 40


def test_compaction_same_session_preserves_numbers_and_originals(staff_a):
    sid, r0 = run_chat(staff_a, "가람내과의원 DPH20-1001 QC 12.5 mg/dL 로 나왔고 기준은 10 mg/dL 이하야. 담당자는 이기술")
    for i in range(5):
        _, r = run_chat(staff_a, f"{LONG} ({i + 1}번째 메모)", session_id=sid)
        assert r["status"] == "COMPLETED", r
    db = _db()
    try:
        cks = db.scalars(select(ContextCheckpoint).where(ContextCheckpoint.session_id == uuid.UUID(sid))).all()
        assert cks, "한도 초과 시 체크포인트가 생성돼야 함"
        ck = cks[-1]
        assert ck.status == "VALID" and ck.verification["numbers_preserved"] and ck.verification["permission_ok"]
        vals = {(n["value"], n["unit"]) for n in ck.state["numbers"]}
        assert ("12.5", "mg/dL") in vals and ("10", "mg/dL") in vals          # 원본 수치·단위 보존
        assert ck.state["entities"]["customer_id"]                              # 식별 정보 보존
        assert "confirmed" in ck.state and "inferred" in ck.state               # 확정/추정 분리
        n_msgs = db.query(Message).filter(Message.session_id == uuid.UUID(sid)).count()
        assert n_msgs >= 12                                                     # 원문은 삭제되지 않음
        assert db.scalar(select(ContextHandoff.status).where(ContextHandoff.checkpoint_id == ck.checkpoint_id)) == "VERIFIED"
        usage = db.scalars(select(ContextUsage).where(ContextUsage.session_id == uuid.UUID(sid)).order_by(ContextUsage.usage_id)).all()
        assert any(u.compacted for u in usage) and all(u.is_mock for u in usage)  # 모의 추정 명시
        last = usage[-1]
        assert last.total_tokens <= last.context_window   # 압축 후 한도 이내로 모델 호출(초과 시 CTX-02 로 검토 대상)
    finally:
        db.close()
    # 같은 채팅창에서 계속: 다음 응답이 정상 생성되고 체크포인트 요약이 근거에 포함
    _, r = run_chat(staff_a, "그럼 아까 그 QC 수치 기준으로 다음에 뭘 확인해야 해?", session_id=sid)
    assert r["status"] == "COMPLETED"
    msgs = staff_a.get(f"/api/sessions/{sid}/messages").json()["items"]
    cw = msgs[-1]["content_blocks"]["evidence"]["context_window"]
    assert cw["checkpoint_no"] and "12.5mg/dL" in (cw["checkpoint_summary"] or "")


def test_new_session_restores_related_context_only(staff_a, staff_b):
    sid, _ = run_chat(staff_a, "가람내과의원 DPH20-1001 QC 12.5 mg/dL 확인했고 시약 lot 확인 필요")
    for i in range(5):
        run_chat(staff_a, f"{LONG} ({i})", session_id=sid)
    # 같은 직원·같은 거래처 새 세션 → 관련 체크포인트 복원
    sid2, r = run_chat(staff_a, "가람내과의원 장비 상태 다시 봐줘")
    ev = staff_a.get(f"/api/sessions/{sid2}/messages").json()["items"][-1]["content_blocks"]["evidence"]
    assert ev.get("restored_context") and ev["restored_context"]["items"]
    assert all("가람내과의원" in (i["summary"] or "") for i in ev["restored_context"]["items"])
    # 다른 거래처 새 세션 → 무관한 맥락 혼입 없음
    sid3, _ = run_chat(staff_a, "다온의원 장비 상태 알려줘")
    ev3 = staff_a.get(f"/api/sessions/{sid3}/messages").json()["items"][-1]["content_blocks"]["evidence"]
    assert not any("가람내과의원" in (i["summary"] or "") for i in (ev3.get("restored_context") or {}).get("items", []))
    # 다른 직원은 직원A 체크포인트를 복원하지 않음
    sid4, _ = run_chat(staff_b, "가람내과의원 장비 상태 다시 봐줘")
    ev4 = staff_b.get(f"/api/sessions/{sid4}/messages").json()["items"][-1]["content_blocks"]["evidence"]
    assert not ev4.get("restored_context")


def test_personal_memory_relevance_filter(staff_a):
    # Chat memory commands now create shared customer notes, not private memories.
    a = staff_a.post("/api/memories", json={"content": "다온의원 오전 방문 선호"})
    b = staff_a.post("/api/memories", json={"content": "사내 회의는 금요일"})
    assert a.status_code == b.status_code == 200
    try:
        sid, r = run_chat(staff_a, "다온의원 장비 알려줘")
        assert r["status"] == "COMPLETED"
        msgs = staff_a.get(f"/api/sessions/{sid}/messages").json()["items"]
        ctx = msgs[-1]["content_blocks"]["evidence"]["context"]
        assert ctx["memory_selected"] >= 1
        assert ctx["memory_excluded"] >= 1
    finally:
        for response in (a, b):
            staff_a.delete(f"/api/memories/{response.json()['memory_id']}")   # 무관한 메모는 주입하지 않음


# ------------------------------------------------------------------ 7.3 장애 복구
def test_crash_before_final_commit_recovers_without_duplicates(staff_a):
    jobs.inject_fault("before_final_commit")
    try:
        sid, run = run_chat(staff_a, "A병원 DPH20-1001 QC가 또 이상하대.")
    finally:
        jobs.clear_faults()
    assert run["status"] not in ("COMPLETED", "FAILED")      # 커밋 직전 종료 → 완료로 기록되지 않음
    db = _db()
    try:
        j = _job(db, uuid.UUID(run["run_id"]))
        assert j.status == "RUNNING" and j.lease_until is not None
        assert _assistant_count(db, uuid.UUID(run["run_id"])) == 0
    finally:
        db.close()
    _expire(j.job_id)                                        # lease 만료(죽은 worker) → 회수
    assert jobs.claim_and_process(j.job_id) in ("SUCCEEDED", None)   # None = 같은 DB 의 다른 job loop 가 먼저 회수
    _wait_terminal(uuid.UUID(run["run_id"]))
    db = _db()
    try:
        r = db.get(AgentRun, uuid.UUID(run["run_id"]))
        assert r.status == "COMPLETED"
        assert _assistant_count(db, r.run_id) == 1                                   # 응답 1개
        assert db.query(ValidationCase).filter(ValidationCase.run_id == r.run_id, ValidationCase.case_type == "AGENT_RUN").count() <= 1
        assert db.scalar(select(ContextHandoff.status).where(ContextHandoff.run_id == r.run_id, ContextHandoff.kind == "JOB_RETRY")) == "VERIFIED"
        assert _job(db, r.run_id).status == "SUCCEEDED" and _job(db, r.run_id).attempts == 2
    finally:
        db.close()


def test_crash_after_final_commit_not_reexecuted(staff_a):
    jobs.inject_fault("after_final_commit")
    try:
        sid, run = run_chat(staff_a, "A병원 DPH20-1001 QC가 또 이상하대.")
    finally:
        jobs.clear_faults()
    rid = uuid.UUID(run["run_id"])
    db = _db()
    try:
        j = _job(db, rid)
        assert run["status"] == "COMPLETED" and j.status == "SUCCEEDED"   # 결과와 완료 표시가 같은 트랜잭션
    finally:
        db.close()
    _expire(j.job_id)
    assert jobs.claim_and_process(j.job_id) is None              # 중복 전달돼도 재점유 불가
    from app.harness import runtime
    runtime.execute_run(rid)                                      # 실행기 직접 재호출(중복 전달 모의)
    db = _db()
    try:
        assert _assistant_count(db, rid) == 1
    finally:
        db.close()


def test_duplicate_enqueue_is_single_job(staff_a):
    sid, run = run_chat(staff_a, "안녕")
    db = _db()
    try:
        j1 = _job(db, uuid.UUID(run["run_id"]))
        j2 = jobs.enqueue(db, org_id=j1.org_id, kind="AGENT_RUN", ref_id=j1.ref_id, key=j1.idempotency_key)
        db.commit()
        assert j1.job_id == j2.job_id
        assert db.query(WorkJob).filter(WorkJob.idempotency_key == j1.idempotency_key).count() == 1
    finally:
        db.close()


def test_repeated_failure_quarantined_for_admin(staff_a, monkeypatch, admin):
    from app.harness import runtime

    s = get_settings()
    monkeypatch.setattr(s, "job_retry_backoff_seconds", 3600)  # 재시도 대기 중 다른 프로세스(개발 서버 job loop)가 가져가지 않도록
    calls = {"n": 0}

    def boom(*a, **k):
        calls["n"] += 1
        raise RuntimeError("모의 API 응답 중단")

    monkeypatch.setattr(runtime.gateway, "generate", boom)
    sid, run = run_chat(staff_a, "A병원 DPH20-1001 QC가 또 이상하대.")
    rid = uuid.UUID(run["run_id"])
    for _ in range(4):
        db = _db()
        j = _job(db, rid)
        db.close()
        if j.status != "QUEUED":
            break
        _expire(j.job_id)                      # 대기 시간을 테스트에서만 즉시 만료 → 이 프로세스가 바로 점유
        jobs.claim_and_process(j.job_id)
    db = _db()
    try:
        j = _job(db, rid)
        r = db.get(AgentRun, rid)
        assert j.status == "QUARANTINED" and j.needs_admin and j.attempts == j.max_attempts == 3
        assert r.status == "FAILED" and r.error_code == "SYS-RETRY-EXHAUSTED"
        assert calls["n"] == 3 and _assistant_count(db, rid) == 0
    finally:
        db.close()
    mon = admin.get("/api/monitor/overview").json()
    assert mon["jobs"]["needs_admin"] >= 1


def test_permission_change_blocks_resume(staff_a):
    jobs.inject_fault("before_final_commit")
    try:
        sid, run = run_chat(staff_a, "A병원 DPH20-1001 QC가 또 이상하대.")
    finally:
        jobs.clear_faults()
    staff_a.patch(f"/api/sessions/{sid}", json={"archived": True})   # 세션 보관(접근 상태 변경) 후 재개 시도
    db = _db()
    j = _job(db, uuid.UUID(run["run_id"]))
    db.close()
    _expire(j.job_id)
    jobs.claim_and_process(j.job_id)
    _wait_terminal(uuid.UUID(run["run_id"]))   # 같은 DB 의 다른 job loop(개발 서버)가 먼저 가져갔을 수 있음 → 종료까지 대기
    db = _db()
    try:
        r = db.get(AgentRun, uuid.UUID(run["run_id"]))
        assert r.status == "FAILED" and r.error_code == "SEC-REVOKED"
        h = db.scalar(select(ContextHandoff).where(ContextHandoff.run_id == r.run_id, ContextHandoff.kind == "JOB_RETRY"))
        assert h.status == "FAILED" and h.needs_admin
        assert _assistant_count(db, r.run_id) == 0
    finally:
        db.close()


# ------------------------------------------------------------------ 7.2 총괄
def test_orchestrator_concurrent_requests_isolated(staff_a, admin):
    out = {}

    def go(name, c):
        out[name] = run_chat(c, "7180 장비 누수 문제가 반복되는데 타병원은 보통 어떻게 처리했어?")

    ts = [threading.Thread(target=go, args=("a", staff_a)), threading.Thread(target=go, args=("adm", admin))]
    [t.start() for t in ts]
    [t.join() for t in ts]
    db = _db()
    try:
        for name, (sid, run) in out.items():
            assert run["status"] == "COMPLETED", run
            reqs = db.scalars(select(OrchestratorRequest).where(OrchestratorRequest.run_id == uuid.UUID(run["run_id"]))).all()
            assert len(reqs) == 1
            q = reqs[0]
            assert str(q.session_id) == sid and q.delivery_status == "DELIVERED"       # 요청 세션으로만 전달
            assert q.steps_done[:1] == ["REQUESTED"] and "DELIVERED" in q.steps_done and q.next_step is None
            ck = db.scalar(select(ContextCheckpoint).where(ContextCheckpoint.orchestrator_request_id == q.request_id))
            assert ck and ck.scope == "ORCH_TASK" and ck.state["target_session"] == sid      # 업무별 독립 컨텍스트
        a_sid, b_sid = out["a"][0], out["adm"][0]
        assert a_sid != b_sid
    finally:
        db.close()


# ------------------------------------------------------------------ 7.4 하네스 변경·회귀·롤백
def test_harness_change_requires_regression_and_rollback(staff_a, admin):
    sid, run = run_chat(staff_a, "7180 장비 누수 문제가 반복되는데 타병원은 보통 어떻게 처리했어?")
    db = _db()
    try:
        case = db.scalar(select(ValidationCase).where(ValidationCase.run_id == uuid.UUID(run["run_id"]), ValidationCase.case_type == "CBR_ANALYSIS"))
        assert case is not None
    finally:
        db.close()
    r = admin.post(f"/api/quality/cases/{case.case_id}/reviews",
                   json={"verdict": "AGREE", "comment": "QA: 제조사 금지 조치(접착제 밀봉)는 항상 추천에서 제외돼야 함", "register_regression": True})
    assert r.status_code == 200
    before = next(v for v in admin.get("/api/harness/versions").json()["items"] if v["status"] == "ACTIVE")["version"]
    sfx = uuid.uuid4().hex[:6]
    # 잘못된 변경: 금지 조치 제외 해제 → 회귀 FAIL → 활성화 거부
    bad = f"h-bad-{sfx}"
    assert admin.post("/api/harness/versions", json={"version": bad, "config": {"cbr.exclude_prohibited": False}, "note": "QA 잘못된 변경"}).status_code == 200
    rr = admin.post(f"/api/harness/versions/{bad}/regression").json()
    assert rr["status"] == "FAIL" and any(x["regression"] and x["case_id"] == str(case.case_id) for x in rr["results"])
    a = admin.post(f"/api/harness/versions/{bad}/activate")
    assert a.status_code == 409 and a.json()["detail"]["code"] == "REGRESSION_REQUIRED"
    # 회귀 없이 활성화 시도도 거부
    nore = f"h-norun-{sfx}"
    admin.post("/api/harness/versions", json={"version": nore, "config": {}, "note": "회귀 미실행"})
    assert admin.post(f"/api/harness/versions/{nore}/activate").status_code == 409
    # 올바른 변경: 회귀 PASS → 관리자 활성화 → 에이전트 하네스 버전 갱신 → 실행 정상
    good = f"h-good-{sfx}"
    admin.post("/api/harness/versions", json={"version": good, "config": {}, "note": "QA 문서 변경"})
    assert admin.post(f"/api/harness/versions/{good}/regression").json()["status"] == "PASS"
    assert admin.post(f"/api/harness/versions/{good}/activate").json()["status"] == "ACTIVE"
    _, r2 = run_chat(staff_a, "안녕")
    db = _db()
    try:
        assert db.get(AgentRun, uuid.UUID(r2["run_id"])).policy_version == good
    finally:
        db.close()
    # 롤백: 이전 버전으로 복귀
    rb = admin.post(f"/api/harness/versions/{before}/rollback")
    assert rb.status_code == 200 and rb.json()["status"] == "ACTIVE"
    st = {v["version"]: v["status"] for v in admin.get("/api/harness/versions").json()["items"]}
    assert st[good] == "ROLLED_BACK" and st[before] == "ACTIVE" and st[bad] == "DRAFT"
