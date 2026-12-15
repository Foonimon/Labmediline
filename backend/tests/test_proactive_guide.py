"""v2.4 C23 (Owner 2026-12-15): 선제 안내 — 묻기 전에 에이전트 탭에 오늘 먼저 챙길 일. Gemini 작성(Mock), 불가 시 규칙 정리. 읽기 전용. 합성."""
import json
import uuid

import httpx
from sqlalchemy import func, select

from app import staff_questions as sq
from app.config import get_settings
from app.db import SessionLocal
from app.harness import proactive
from app.models import AuditLog, PracticalTask, User
from tests.conftest import client_for


def test_guide_rule_then_gemini_and_read_only(monkeypatch):
    with SessionLocal() as db:
        a = db.scalar(select(User).where(User.email == "admin@demo.local"))
        b = db.scalar(select(User).where(User.email == "staff.b@demo.local"))
        t = sq.ask(db, a, b, f"합성 선제안내 질문 {uuid.uuid4().hex[:4]}", "합성", None)
        db.commit()
        tid = t.task_id
    proactive._CACHE.clear()
    monkeypatch.setattr(get_settings(), "test_ai_enabled", False)
    staff = client_for("staff.b@demo.local")
    try:
        with SessionLocal() as db:
            n_tasks, n_audit = db.scalar(select(func.count()).select_from(PracticalTask)), db.scalar(select(func.count()).select_from(AuditLog))
        g = staff.get("/api/personal-agent/guide").json()
        assert g["mode"] == "RULE" and g["text"] is None and any("답해야 할 질문" in x for x in g["items"]) and g["counts"]["questions_to_answer"] >= 1
        with SessionLocal() as db:                                                       # 안내만 — 기록 변화 없음
            assert db.scalar(select(func.count()).select_from(PracticalTask)) == n_tasks
            assert db.scalar(select(func.count()).select_from(AuditLog)) == n_audit
        s = get_settings()
        for k, v in {"test_ai_enabled": True, "test_ai_gemini_api_key": "synthetic-key", "gemini_daily_budget_usd": 0}.items():
            monkeypatch.setattr(s, k, v)
        seen = []

        def handler(req):
            body = json.loads(req.content)
            seen.append(body)
            return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "- 먼저 질문 1건에 답해 주세요"}}]})
        monkeypatch.setattr(proactive, "TRANSPORT", httpx.MockTransport(handler))
        assert staff.get("/api/personal-agent/guide").json()["mode"] == "RULE"          # 사실이 같으면 캐시(다시 쓰지 않음)
        proactive._CACHE.clear()
        g2 = staff.get("/api/personal-agent/guide").json()
        assert g2["mode"] == "GEMINI" and "질문 1건" in g2["text"] and len(seen) == 1
        facts = json.loads(seen[0]["messages"][1]["content"].split("\n", 1)[1])
        assert any("합성 선제안내 질문" in q for q in facts["questions_to_answer"])        # 사실만 보냄
        assert "사실에 없는 내용" in seen[0]["messages"][0]["content"]
    finally:
        with SessionLocal() as db:
            db.get(PracticalTask, tid).status = "CANCELLED"; db.commit()
        proactive._CACHE.clear()


def test_morning_briefing_includes_guide_items():
    """Owner 2026-12-15: 선제 안내를 아침 브리핑에도 포함(서버 사실 정리, 모델 호출 없음)."""
    from app.harness import personal, practical
    with SessionLocal() as db:
        a = db.scalar(select(User).where(User.email == "admin@demo.local"))
        b = db.scalar(select(User).where(User.email == "staff.b@demo.local"))
        t = sq.ask(db, a, b, f"합성 브리핑 질문 {uuid.uuid4().hex[:4]}", "합성", None)
        db.flush()
        s = personal.ensure_setting(db, db.scalar(select(__import__("app.models", fromlist=["Agent"]).Agent.agent_id).where(
            __import__("app.models", fromlist=["Agent"]).Agent.user_id == b.user_id)))
        payload = personal.build(db, b, practical.today(), s)
        assert any("답해야 할 질문" in x for x in payload["guide_items"])
        db.rollback()


def test_owner_decisions_d9_d14_defaults():
    from app.config import Settings
    d = Settings.model_fields
    assert d["gemini_web_search_daily_limit"].default == 1500 and d["chat_agent_history_max_chars"].default == 800_000
