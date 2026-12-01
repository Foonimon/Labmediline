"""RV-01 통합 감사(2026-12-01): 재시도·중복·동시 실행, 저장 후 AI 실패 복구. 합성 데이터·격리 PG·Mock Gemini.

결함은 고치지 않고 재현만 한다(xfail strict = 현재 결함이 재현됨을 증명. 고쳐지면 XPASS→실패로 알려 준다).
"""
import threading
import uuid

import httpx
import pytest
from sqlalchemy import func, select

from app.db import SessionLocal
from app.harness import direct_agent
from app.models import Customer, WorkActivity
from tests.direct_mock import call, install, run, text

ACT = lambda cid, d: {"activity_type": "CALL", "occurred_on": "2026-04-0" + d, "customer_id": cid, "detail": "RV01 합성 통화"}  # noqa: E731


def _daon():
    with SessionLocal() as db:
        return str(db.scalar(select(Customer.customer_id).where(Customer.canonical_name == "다온의원")))


def _count(detail_day):
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(WorkActivity).where(WorkActivity.occurred_on == __import__("datetime").date(2026, 4, int(detail_day)),
                                                                           WorkActivity.detail == "RV01 합성 통화"))


@pytest.mark.xfail(strict=True, reason="RV01-D1: 같은 실행에서 같은 record_activity 를 다시 호출하면(모델 재시도) 활동이 2건 생성 — 내용 기반 중복 방지 없음")
def test_record_activity_identical_retry_in_same_run_is_deduplicated(staff_a, monkeypatch):
    args = ACT(_daon(), "1")
    before = _count("1")
    install(monkeypatch, "staff.a@demo.local", lambda n, last: call("record_activity", args) if n <= 2 else text("기록했습니다."))
    run(staff_a, "통화 기록해줘")
    assert _count("1") - before == 1


@pytest.mark.xfail(strict=True, reason="RV01-D2: 사용자가 같은 보고를 다시 보내면(새 실행) 같은 활동이 다시 생성 — 실행 간 중복 방지 없음")
def test_resent_same_report_does_not_duplicate_activity(staff_a, monkeypatch):
    args = ACT(_daon(), "2")
    before = _count("2")
    for _ in range(2):
        install(monkeypatch, "staff.a@demo.local", lambda n, last: call("record_activity", args) if n == 1 else text("기록했습니다."))
        run(staff_a, "오늘 다온의원 통화했어 기록해줘")
    assert _count("2") - before == 1


def test_concurrent_runs_do_not_corrupt_or_collide(staff_a, monkeypatch):
    """서로 다른 세션 2개 동시 실행: 고유키 충돌·예외 없이 각각 저장(중복 방지는 D2 참고)."""
    args = ACT(_daon(), "3")
    before = _count("3")
    install(monkeypatch, "staff.a@demo.local", lambda n, last: call("record_activity", args) if last is None else text("기록했습니다."))
    out = []
    ts = [threading.Thread(target=lambda: out.append(run(staff_a, "통화 기록")[1]["status"])) for _ in range(2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert out == ["COMPLETED", "COMPLETED"] and _count("3") - before == 2


def test_saved_write_is_reported_when_model_fails_afterwards(staff_a, monkeypatch):
    args = ACT(_daon(), "4")
    before = _count("4")
    install(monkeypatch, "staff.a@demo.local", lambda n, last: call("record_activity", args))
    real = direct_agent.GEMINI_TRANSPORT
    n = {"i": 0}

    def handler(req):
        n["i"] += 1
        return real.handle_request(req) if n["i"] == 1 else httpx.Response(503, json={})
    monkeypatch.setattr(direct_agent, "GEMINI_TRANSPORT", httpx.MockTransport(handler))
    _, r, b = run(staff_a, "통화 기록해줘")
    saved = _count("4") - before
    assert saved == 1, "저장 자체는 커밋됨(재현 전제)"
    assert r["status"] == "FAILED"
    assert b.get("activity_ids"), "실패 응답에도 실제 저장된 활동(확인 카드)이 보여야 함"  # FX-02 로 수정
    assert b["execution_route"] == "DIRECT_AGENT_FAILED" and "업무 활동 초안 1건" in " ".join(b["saved_before_failure"])


def test_rolled_back_write_is_not_reported_as_saved(staff_a, monkeypatch):
    """FX-02: 저장이 롤백된(커밋 전 실패) 쓰기는 '저장됨'으로 보여 주지 않는다."""
    from app.harness import runtime
    args = ACT(_daon(), "5")
    before = _count("5")
    install(monkeypatch, "staff.a@demo.local", lambda n, last: call("record_activity", args))
    real = direct_agent.Budget.before_http
    n = {"i": 0}

    def boom(self):
        n["i"] += 1
        if n["i"] == 2:  # 도구 실행 직후, 커밋(before_http) 전에 실패
            raise direct_agent.AgentError("AGENT_TIMEOUT")
        return real(self)
    monkeypatch.setattr(direct_agent.Budget, "before_http", boom)
    _, r, b = run(staff_a, "통화 기록해줘")
    assert r["status"] == "FAILED" and _count("5") == before and not b.get("activity_ids") and "saved_before_failure" not in b
