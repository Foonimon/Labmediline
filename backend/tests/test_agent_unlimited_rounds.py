"""Owner 2026-12-08: 채팅 도구 왕복·응답 시간 제한 없음(AGENT_MAX_ROUNDS 실패 제거). Gemini 모의, 외부 호출 없음.
안전장치: 같은 도구·같은 인수는 다시 실행하지 않고 이전 결과 + 안내, 반복만 2번 연속이면 도구 없이 답변을 받는다."""
import uuid

from sqlalchemy import func, select

from app.config import get_settings
from app.db import SessionLocal
from app.harness import direct_agent
from app.models import Customer, ToolCall, User
from tests import direct_mock as dm
from tests.conftest import client_for


def _cids(n):
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "admin@demo.local"))
        return [str(x) for x in db.scalars(select(Customer.customer_id).where(Customer.org_id == u.org_id).limit(n))]


def test_more_than_old_cap_of_distinct_rounds_completes(monkeypatch):
    assert get_settings().chat_agent_max_rounds == 0 and get_settings().chat_agent_deadline_seconds == 0
    cids = _cids(8)
    seen = dm.install(monkeypatch, "admin@demo.local",
                      lambda n, last: dm.call("list_devices", {"customer_id": cids[n - 1]}) if n <= len(cids) else dm.text("8곳 장비 정리 완료"))
    _, run, b = dm.run(client_for("admin@demo.local"), "8개 거래처 장비 다 정리해줘")
    assert run["status"] == "COMPLETED", run
    assert len(dm.tool_status(b, "list_devices")) == len(cids) and len(seen) == len(cids) + 1          # 예전 상한 6을 넘는 9번 호출


def test_identical_repeats_not_reexecuted_and_answer_forced(monkeypatch):
    cid = _cids(1)[0]
    choices = []

    def step(n, last):
        choices.append(seen[-1].get("tool_choice"))
        if seen[-1].get("tool_choice") == "none":
            return dm.text("조회 결과로 정리한 답변입니다.")
        return dm.call("list_devices", {"customer_id": cid})                                         # 같은 조회를 끝없이 반복하는 모델
    seen = dm.install(monkeypatch, "admin@demo.local", step)
    sid, run, b = dm.run(client_for("admin@demo.local"), "장비 알려줘")
    assert run["status"] == "COMPLETED", run
    assert choices[:3] == ["auto", "auto", "auto"] and choices[-1] == "none"                          # 반복 2회 → 도구 없이 답변
    assert len(dm.tool_status(b, "list_devices")) == 1                                                # 실제 실행은 1번
    msgs = [m for m in seen[-1]["messages"] if m["role"] == "tool"]
    assert "같은 조회를 이미 실행했습니다" in msgs[-1]["content"]
    assert "지금까지 실행한 조회 결과만으로" in seen[-1]["messages"][-1]["content"]


def test_configured_cap_ends_with_answer_not_failure(monkeypatch):
    monkeypatch.setattr(get_settings(), "chat_agent_max_rounds", 2)
    cids = _cids(5)
    dm.install(monkeypatch, "admin@demo.local", lambda n, last: dm.text("상한 도달 — 확인한 범위로 답합니다")
               if n > 2 else dm.call("list_devices", {"customer_id": cids[n - 1]}))
    _, run, b = dm.run(client_for("admin@demo.local"), "다 정리해줘")
    assert run["status"] == "COMPLETED" and "AGENT_MAX_ROUNDS" not in str(b)


def test_budget_zero_is_unlimited():
    class C:  # noqa: D401
        pass
    b = direct_agent.Budget(C(), 0)
    assert b.remaining() == float("inf")
