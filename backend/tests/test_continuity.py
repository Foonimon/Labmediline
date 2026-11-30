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


# ------------------------------------------------------------------ 7.3 장애 복구
def _ai(monkeypatch):
    from tests.direct_mock import install, text
    install(monkeypatch, "staff.a@demo.local", lambda n, last: text("확인했습니다."))


def test_crash_before_final_commit_recovers_without_duplicates(staff_a, monkeypatch):
    _ai(monkeypatch)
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


def test_crash_after_final_commit_not_reexecuted(staff_a, monkeypatch):
    _ai(monkeypatch)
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

    _ai(monkeypatch)
    monkeypatch.setattr(runtime, "_direct_agent", boom)  # 하네스(모델 밖) 장애 → 작업 재시도 후 관리자 격리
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
# ------------------------------------------------------------------ 7.4 하네스 변경·회귀·롤백