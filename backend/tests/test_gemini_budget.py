"""v2.4 (Owner 2026-12-15): Gemini 조직 하루 10달러 상한 — 호출마다 비용 기록·합산, 상한 후 무료 키(3.5 Flash) 전환, 무료 키 없으면 차단.
Mock 전송만(외부 호출 없음). 합성 조직(scenario)이라 다른 시험의 하루 합계에 영향 없음."""
import json
from decimal import Decimal

import httpx
from sqlalchemy import select

from app import gemini_budget as gb
from app.config import get_settings
from app.db import SessionLocal
from app.harness import direct_agent
from app.models import ContextUsage, User
from tests import direct_mock as dm
from tests.test_h01_s014 import scenario  # noqa: F401


def test_price_lookup_and_cost():
    """공식 요금표(2026-12-15 원문 확인) Standard 유료 등급 단가."""
    from datetime import date
    assert gb.price("gemini-3.5-flash-lite") == (0.30, 2.50)                               # 직원 채팅 모델
    assert gb.price("gemini-2.5-flash-lite") == (0.10, 0.40)                               # 웹 검색 모델
    assert gb.price("gemini-flash-lite-latest") == (0.30, 2.50)                            # 요금표에 없는 별칭 → 덜 세지 않게
    assert gb.price("gemini-3.8-flash", date(2026, 12, 31)) == (0.75, 3.75)
    assert gb.price("gemini-3.8-flash", date(2027, 1, 1)) == (1.50, 7.50)                  # 2027-01-01 부터 2배
    assert gb.price("gemini-embedding-001") == (0.15, 0.0)
    assert gb.price("unknown-model", date(2026, 12, 15)) == gb.DEFAULT_PRICES["flash"]
    s = get_settings()
    assert gb.cost("gemini-3.5-flash-lite", 1_000_000, 1_000_000) == Decimal("2.8")
    assert gb.cost("x-flash-lite", 0, 0, web_queries=2) == Decimal(str(round(2 * s.gemini_web_search_cost_usd, 6)))


def test_daily_cap_switches_to_free_key_or_blocks(scenario, monkeypatch):
    d, staff, admin = scenario
    s = get_settings()
    with SessionLocal() as db:
        email = db.scalar(select(User.email).where(User.org_id == db.get(User, db.scalar(select(User.user_id).where(User.role == "STAFF", User.email.like("h01-staff-%")).order_by(User.created_at.desc()).limit(1))).org_id, User.role == "STAFF"))
    dm.install(monkeypatch, "*", lambda n, last: dm.text("합성 답"))
    monkeypatch.setattr(s, "test_ai_users", "*")
    monkeypatch.setattr(s, "gemini_daily_budget_usd", 0.05)   # 예약 = 보수적 최대(출력 8,192 토큰 ≈ 0.02달러) — 한 번은 예약되고 실제 사용량(≈0.085)이 상한을 넘김
    monkeypatch.setattr(s, "gemini_free_api_key", "")
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append((req.headers.get("authorization"), body["model"]))
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "합성 답"}}],
                                         "usage": {"prompt_tokens": 200_000, "completion_tokens": 10_000}})   # 1회 ≈ 0.05달러(flash-lite)
    monkeypatch.setattr(direct_agent, "GEMINI_TRANSPORT", httpx.MockTransport(handler))
    _sid, run1, b1 = dm.run(staff, "첫 질문")
    assert run1["status"] == "COMPLETED" and seen[-1][0] == "Bearer synthetic-key"            # 상한 전: 유료 키
    with SessionLocal() as db:
        org = db.scalar(select(User.org_id).where(User.email == email))
        assert gb.spent_today(db, org) > Decimal("0.05")                                       # 실제 사용량으로 정산·합산
        rows = list(db.scalars(select(ContextUsage).where(ContextUsage.org_id == org, ContextUsage.breakdown["kind"].astext == gb.KIND)))
        assert rows and rows[-1].breakdown["mode"] == "PAID" and rows[-1].is_mock is False
    n = len(seen)
    _sid, run2, b2 = dm.run(staff, "두 번째")                                                 # 상한 도달 + 무료 키 없음 → 유료 호출 안 함
    assert len(seen) == n and run2["status"] == "FAILED"
    msgs = staff.get(f"/api/sessions/{_sid}/messages").json()["items"]
    assert "상한" in msgs[-1]["content"]
    monkeypatch.setattr(s, "gemini_free_api_key", "synthetic-free-key")
    _sid, run3, b3 = dm.run(staff, "세 번째")                                                 # 무료 키 → 3.5 Flash-Lite(무료 등급)로 계속
    assert run3["status"] == "COMPLETED" and seen[-1] == ("Bearer synthetic-free-key", "gemini-3.5-flash-lite")
    with SessionLocal() as db:
        st = gb.status(db, org)
        assert st["mode"] == "FREE" and st["calls_by_mode"].get("FREE", 0) >= 1 and st["free_key_configured"]
        before = gb.spent_today(db, org)
    assert before == gb.spent_today(SessionLocal(), org)                                        # 무료 호출은 0달러
