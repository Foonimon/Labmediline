"""2026-12 점검 3·4번(Hermes 지시 lease·멱등, 채팅 전용 실행기, MCP 이벤트 루프) 수정 시험. 외부 AI 는 모의."""
import asyncio
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, text, update

from app import hermes_bridge as hb
from app import hermes_owner_actions as oa
from app import job_executor, jobs
from app.config import get_settings
from app.db import SessionLocal
from app.models import Org, User, WorkJob


def _org_admin():
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "admin@demo.local"))
        return u.org_id, u.user_id


def _new_job(kind="HERMES_INSTRUCT", **kw):
    org, uid = _org_admin()
    with SessionLocal() as db:
        j = jobs.enqueue(db, org_id=org, kind=kind, ref_id=uuid.uuid4(), key=f"hardening:{uuid.uuid4().hex}", user_id=uid, **kw)
        db.commit()
        return j.job_id


def _drop(*ids):
    with SessionLocal() as db:
        db.execute(text("delete from work_jobs where job_id = any(:i)"), {"i": list(ids)}); db.commit()


def _claim(jid):
    with SessionLocal() as db:
        return jobs.claim(db, jid, receipt=True)


# ---------------------------------------------------------------- 3. lease 갱신
def test_heartbeat_keeps_a_long_blocking_call_from_being_reclaimed(monkeypatch):
    monkeypatch.setattr(get_settings(), "job_lease_seconds", 1)
    jid = _new_job()
    try:
        claimed = _claim(jid)
        assert claimed and claimed[1] == 1
        t1, t2 = jobs.current_job.set(jid), jobs.current_attempt.set(claimed[1])
        stolen = []
        with jobs.heartbeat(interval=0.3):
            end = time.time() + 2.6                     # lease(1초)의 2배 이상 블로킹 호출 모의
            while time.time() < end:
                with SessionLocal() as db:
                    got = jobs.claim(db, jid, receipt=True, only_kind="HERMES_INSTRUCT")
                if got:
                    stolen.append(got)
                time.sleep(0.2)
        assert stolen == []                                 # 다른 점유자가 가져가지 못함
        with SessionLocal() as db:
            j = db.get(WorkJob, jid)
            assert j.status == "RUNNING" and j.attempts == 1
        jobs.current_job.reset(t1); jobs.current_attempt.reset(t2)
    finally:
        _drop(jid)


def test_without_heartbeat_the_same_call_would_be_reclaimed_control(monkeypatch):
    """대조군: 갱신이 없으면 lease 만료 뒤 다른 시도가 같은 업무를 가져간다(점검 보고 3번 결함 재현)."""
    monkeypatch.setattr(get_settings(), "job_lease_seconds", 1)
    jid = _new_job()
    try:
        assert _claim(jid)[1] == 1
        time.sleep(1.3)
        second = _claim(jid)
        assert second and second[1] == 2
    finally:
        _drop(jid)


def test_heartbeat_reports_lease_lost_when_another_attempt_took_over(monkeypatch):
    monkeypatch.setattr(get_settings(), "job_lease_seconds", 30)
    jid = _new_job()
    try:
        claimed = _claim(jid)
        t1, t2 = jobs.current_job.set(jid), jobs.current_attempt.set(claimed[1])
        with jobs.heartbeat(interval=0.2) as lost:
            with SessionLocal() as db:                    # 다른 시도가 가져간 상황
                db.execute(update(WorkJob).where(WorkJob.job_id == jid).values(attempts=2)); db.commit()
            assert lost.wait(2.0)
        jobs.current_job.reset(t1); jobs.current_attempt.reset(t2)
        with SessionLocal() as db:
            assert db.get(WorkJob, jid).attempts == 2     # 잃은 쪽은 남의 lease 를 건드리지 않는다
    finally:
        _drop(jid)


def test_heartbeat_is_a_noop_outside_a_job():
    with jobs.heartbeat() as lost:
        assert not lost.is_set()


# ---------------------------------------------------------------- 3. owner_action 멱등
@pytest.fixture
def owner_env(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "hermes_owner_email", "admin@demo.local")
    monkeypatch.setattr(s, "hermes_owner_actions_enabled", True)
    calls = []
    monkeypatch.setitem(oa.ACTIONS, "hardening_probe", (lambda db, owner, a: (calls.append(dict(a)) or {"n": len(calls), "echo": a.get("x")}), "시험"))
    jid = _new_job(max_attempts=2, timeout_seconds=900)
    claimed = _claim(jid)
    yield jid, claimed, calls
    _drop(jid)


def _call(args):
    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.email == "admin@demo.local"))
        return oa.call(db, owner, "hardening_probe", args)


def test_owner_action_is_not_rerun_by_a_later_attempt_of_the_same_instruction(owner_env):
    jid, _, calls = owner_env
    r1 = _call({"x": 1})
    assert r1["n"] == 1 and "replayed" not in r1 and len(calls) == 1
    assert _call({"x": 1})["n"] == 2 and len(calls) == 2         # 같은 시도 안의 반복 호출은 정상 실행
    with SessionLocal() as db:                                       # 재시도·중복 점유: 시도 번호 2
        db.execute(update(WorkJob).where(WorkJob.job_id == jid).values(attempts=2)); db.commit()
    r2 = _call({"x": 1})
    assert r2["replayed"] is True and r2["n"] == 2 and len(calls) == 2   # 다시 실행하지 않고 이전 결과 반환
    assert _call({"x": 2})["echo"] == 2 and len(calls) == 3         # 다른 인자는 실행
    with SessionLocal() as db:
        n = db.scalar(text("select count(*) from audit_logs where action='hermes.owner_action' and status='REPLAYED' and detail->>'instruct_job' = :j"),
                      {"j": str(db.get(WorkJob, jid).job_no)})
        assert n == 1                                                # 재생도 감사에 남는다


def test_owner_action_key_is_stable_and_argument_sensitive():
    assert oa.action_key("a", {"x": 1, "y": 2}) == oa.action_key("a", {"y": 2, "x": 1})
    assert oa.action_key("a", {"x": 1}) != oa.action_key("a", {"x": 2}) != oa.action_key("b", {"x": 2})


def test_instruct_completion_merges_owner_action_records_instead_of_overwriting(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "hermes_owner_email", "admin@demo.local")
    jid = _new_job(max_attempts=2, timeout_seconds=900)
    with SessionLocal() as db:
        j = db.get(WorkJob, jid); j.checkpoint = {"question": "q", "history": [], "masked": 0}; db.commit()

    def fake_instruct(db, user, text_, history, images=None):             # 지시 처리 중 MCP 스레드가 owner_action 결과를 기록한 상황
        with SessionLocal() as other:
            oa._record(other, other.get(WorkJob, jid), "k1", "hardening_probe", {"n": 1}); other.commit()
        return {"answer": "완료", "usage": {}, "masked": 0}

    monkeypatch.setattr(hb, "instruct", fake_instruct)
    try:
        assert jobs.claim_and_process(jid) == "SUCCEEDED"
        with SessionLocal() as db:
            ck = db.get(WorkJob, jid).checkpoint
            assert ck["answer"] == "완료" and ck["owner_actions"]["k1"]["result"] == {"n": 1}   # 둘 다 보존
    finally:
        _drop(jid)


# ---------------------------------------------------------------- 4. 채팅 전용 실행기
@pytest.fixture
def small_executor(monkeypatch):
    monkeypatch.setattr(get_settings(), "chat_executor_workers", 2)
    job_executor.shutdown()
    yield
    job_executor.shutdown()


def test_executor_bounds_concurrency_and_leaves_overflow_queued(small_executor, monkeypatch):
    gate, running, peak, seen = threading.Event(), [0], [0], []
    lock = threading.Lock()

    def fake(job_id=None, **kw):
        with lock:
            running[0] += 1; peak[0] = max(peak[0], running[0]); seen.append(job_id)
        gate.wait(5)
        with lock:
            running[0] -= 1
        return "SUCCEEDED"

    monkeypatch.setattr(jobs, "claim_and_process", fake)
    assert all(job_executor.submit_chat(f"j{i}") is True for i in range(5))
    time.sleep(0.4)
    assert running[0] == 2 and len(seen) == 2 and job_executor.active() == 2   # 3건은 DB 큐에 남음(스레드·연결 미점유)
    gate.set(); time.sleep(0.4)
    assert job_executor.active() == 0 and peak[0] == 2


def test_pump_hands_waiting_jobs_to_free_slots_only(small_executor, monkeypatch):
    gate, running, peak = threading.Event(), [0], [0]
    lock = threading.Lock()
    queue = [(f"q{i}", 1) for i in range(5)]
    done = []

    def fake_process(job_id, attempt):
        with lock:
            running[0] += 1; peak[0] = max(peak[0], running[0])
        gate.wait(5)
        with lock:
            running[0] -= 1; done.append(job_id)

    monkeypatch.setattr(jobs, "claim_kind", lambda kind: queue.pop(0) if queue else None)
    monkeypatch.setattr(jobs, "process", fake_process)
    assert job_executor.pump() == 2 and len(queue) == 3             # 빈 자리(2)만큼만 점유
    assert job_executor.pump() == 0 and len(queue) == 3             # 자리가 없으면 점유하지 않음(대기 중 lease 소진 방지)
    gate.set(); time.sleep(0.4)
    while queue:
        job_executor.pump(); time.sleep(0.2)
    time.sleep(0.4)
    assert sorted(done) == [f"q{i}" for i in range(5)] and peak[0] <= 2


def test_executor_disabled_falls_back_to_request_background(monkeypatch):
    monkeypatch.setattr(get_settings(), "chat_executor_workers", 0)
    assert job_executor.submit_chat("x") is False and job_executor.pump() == 0


def test_loop_claim_can_exclude_or_select_chat_jobs():
    jid = _new_job(kind="AGENT_RUN")
    try:
        with SessionLocal() as db:
            assert jobs.claim(db, jid, receipt=True, exclude_kind="AGENT_RUN") is None
        with SessionLocal() as db:
            got = jobs.claim(db, jid, receipt=True, only_kind="AGENT_RUN")
        assert got and got[0] == jid
    finally:
        _drop(jid)


def test_create_run_hands_the_job_to_the_executor_when_enabled(staff_a, monkeypatch):
    sent = []
    monkeypatch.setattr(job_executor, "submit_chat", lambda jid: sent.append(jid) or True)
    sid = staff_a.post("/api/sessions", json={}).json()["session_id"]
    r = staff_a.post("/api/v1/agent/runs", json={"session_id": sid, "text": "실행기 전달 시험", "request_id": "req-" + uuid.uuid4().hex})
    assert r.status_code == 202 and len(sent) == 1                  # 요청 후처리(BackgroundTasks)로 실행하지 않음
    monkeypatch.undo()
    assert jobs.claim_and_process(sent[0]) is not None             # 큐에 남은 업무는 정상 처리 가능


# ---------------------------------------------------------------- 4. MCP 이벤트 루프
def test_mcp_tool_call_runs_off_the_event_loop(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    s = get_settings()
    token = "t" * 40
    monkeypatch.setattr(s, "hermes_mcp_token", token)
    monkeypatch.setattr(s, "hermes_agent_email", "staff.b@demo.local")
    seen = {}

    def fake_mcp_call(db, agent, name, args):
        try:
            asyncio.get_running_loop(); seen["on_loop"] = True
        except RuntimeError:
            seen["on_loop"] = False
        seen["thread"] = threading.current_thread().name
        return {"ok": name}

    monkeypatch.setattr(hb, "mcp_call", fake_mcp_call)
    r = TestClient(app).post("/api/hermes/mcp", headers={"Authorization": f"Bearer {token}"},
                             json={"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "probe", "arguments": {}}})
    assert r.status_code == 200 and r.json()["result"]["isError"] is False and "probe" in r.json()["result"]["content"][0]["text"]
    assert seen["on_loop"] is False          # 동기 도구가 이벤트 루프를 막지 않는다(스레드풀 실행)
