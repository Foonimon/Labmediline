"""Owner 2026-12-14: 아침 브리핑 자동(모든 직원·평일) + 에이전트 탭 빨간 점(질문·읽지 않은 브리핑·미처리 업무). 합성."""
from datetime import datetime, timezone

from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.harness import personal, practical
from app.models import Agent, PersonalAgentSetting, User, WorkJob
from tests.conftest import client_for


def test_badges_count_questions_and_tasks():
    a, b = client_for("staff.a@demo.local"), client_for("staff.b@demo.local")
    before = a.get("/api/me/badges").json()
    with SessionLocal() as db:
        name = db.scalar(select(User.name).where(User.email == "staff.a@demo.local"))
    r = b.post("/api/questions", json={"to": name, "question": "합성 빨간점 시험 질문"})
    assert r.status_code == 200, r.text
    after = a.get("/api/me/badges").json()
    assert after["questions"] == before["questions"] + 1 and after["total"] == before["total"] + 1
    assert {"questions", "briefings_unread", "tasks_open", "total"} <= set(after)
    a.post(f"/api/questions/{r.json()['task_id']}/answer", json={"answer": "합성 답"})
    assert a.get("/api/me/badges").json()["questions"] == before["questions"]


def test_briefing_policy_all_staff_weekdays(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "personal_agent_scheduler_enabled", True)
    monkeypatch.setattr(s, "personal_briefing_all_staff", True)
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.b@demo.local"))
        ag = db.scalar(select(Agent).where(Agent.user_id == u.user_id))
        st = personal.ensure_setting(db, ag.agent_id); st.briefing_enabled = False; db.commit()   # 개인 설정 꺼짐이어도 회사 정책으로 보냄
        sat = datetime(2030, 1, 5, 9, 0, tzinfo=practical.KST)            # 토요일
        assert personal.enqueue_due(db, sat.astimezone(timezone.utc)) == 0
        mon = datetime(2030, 1, 7, 9, 0, tzinfo=practical.KST)            # 월요일 09:00(08:00 이후)
        personal.enqueue_due(db, mon.astimezone(timezone.utc))
        key = f"personal-briefing:{ag.agent_id}:2030-01-07"
        assert db.scalar(select(WorkJob).where(WorkJob.idempotency_key == key)) is not None
        for j in db.scalars(select(WorkJob).where(WorkJob.idempotency_key.like("personal-briefing:%:2030-01-07"))):
            db.delete(j)
        db.commit()
        monkeypatch.setattr(s, "personal_briefing_all_staff", False)      # 정책 끄면 개인 설정을 따름
        personal.enqueue_due(db, mon.astimezone(timezone.utc))
        assert db.scalar(select(WorkJob).where(WorkJob.idempotency_key == key)) is None
        for j in db.scalars(select(WorkJob).where(WorkJob.idempotency_key.like("personal-briefing:%:2030-01-07"))):
            db.delete(j)
        db.commit()
