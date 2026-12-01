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

import random as _r
from datetime import date as _d, timedelta as _td
_DAYS = {}


def _day(k):
    """시험 실행마다 겹치지 않는 과거 날짜(이전 실행 기록과 중복 판정되지 않게)."""
    return _DAYS.setdefault(k, (_d(2020, 1, 1) + _td(days=_r.randrange(0, 1800))).isoformat())


ACT = lambda cid, d: {"activity_type": "CALL", "occurred_on": _day(d), "customer_id": cid, "detail": "RV01 합성 통화"}  # noqa: E731


def _daon():
    with SessionLocal() as db:
        return str(db.scalar(select(Customer.customer_id).where(Customer.canonical_name == "다온의원")))


def _count(detail_day):
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(WorkActivity).where(WorkActivity.occurred_on == _d.fromisoformat(_day(detail_day)),
                                                                           WorkActivity.detail == "RV01 합성 통화"))


def test_record_activity_identical_retry_in_same_run_is_deduplicated(staff_a, monkeypatch):
    args = ACT(_daon(), "1")
    before = _count("1")
    install(monkeypatch, "staff.a@demo.local", lambda n, last: call("record_activity", args) if n <= 2 else text("기록했습니다."))
    run(staff_a, "통화 기록해줘")
    assert _count("1") - before == 1


def test_resent_same_report_does_not_duplicate_activity(staff_a, monkeypatch):
    args = ACT(_daon(), "2")
    before = _count("2")
    for _ in range(2):
        install(monkeypatch, "staff.a@demo.local", lambda n, last: call("record_activity", args) if n == 1 else text("기록했습니다."))
        run(staff_a, "오늘 다온의원 통화했어 기록해줘")
    assert _count("2") - before == 1


def test_concurrent_runs_do_not_corrupt_or_collide(staff_a, monkeypatch):
    """서로 다른 세션 2개 동시 실행: 고유키 충돌·예외 없이 처리, 같은 활동은 1건만(FX-01 직렬화)."""
    args = ACT(_daon(), "3")
    before = _count("3")
    install(monkeypatch, "staff.a@demo.local", lambda n, last: call("record_activity", args) if last is None else text("기록했습니다."))
    out = []
    ts = [threading.Thread(target=lambda: out.append(run(staff_a, "통화 기록")[1]["status"])) for _ in range(2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert out == ["COMPLETED", "COMPLETED"] and _count("3") - before == 1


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


def test_user_confirmed_separate_activity_is_saved(staff_a, monkeypatch):
    """FX-01: 사용자가 별개 활동이라고 확인하면(allow_duplicate) 같은 조건이라도 저장된다."""
    args = ACT(_daon(), "6")
    before = _count("6")
    install(monkeypatch, "staff.a@demo.local", lambda n, last: call("record_activity", args) if n == 1 else text("기록했습니다."))
    run(staff_a, "통화 기록해줘")
    install(monkeypatch, "staff.a@demo.local", lambda n, last: call("record_activity", args | {"allow_duplicate": True}) if n == 1 else text("기록했습니다."))
    run(staff_a, "다른 통화였어, 별도로 기록해줘")
    assert _count("6") - before == 2
