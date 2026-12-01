"""C16 에이전트(내부 업무 채팅) 화면 — 캘린더·팀장 지시사항·TO DO 패널과 일일·주간 보고 근거 도구.

합성 데이터·fixture 모델만(외부 호출 없음). migration 없음.
"""
import uuid
from datetime import timedelta

from sqlalchemy import select

from app.db import SessionLocal
from app.harness import direct_agent, practical, tools
from app.models import ChatSession, PracticalTask, TeamEvent, TeamMember, User, WorkActivity
from app.security import allowed_customer_ids
from tests.test_h01_s014 import scenario  # noqa: F401


def _ids(d):
    with SessionLocal() as db:
        staff = db.scalar(select(User).where(User.email == f"h01-staff-{d['suffix']}@demo.local"))
        admin = db.scalar(select(User).where(User.email == f"h01-admin-{d['suffix']}@demo.local"))
        return staff.user_id, admin.user_id, staff.org_id


def _seed(d):
    """관리자가 직원에게 배정한 업무·일정(지시), 직원 본인 업무, 직원 활동(확정·초안), 다른 직원 활동."""
    staff, admin, org = _ids(d)
    day = practical.today()
    with SessionLocal() as db:
        m = TeamMember(org_id=org, name="합성 직원", user_id=staff)
        db.add(m); db.flush()
        mine = PracticalTask(org_id=org, created_by=staff, assignee_id=staff, title="합성 본인 업무", kind="OTHER",
                             status="OPEN", priority="NORMAL", due_date=day - timedelta(days=2), request_key=uuid.uuid4().hex)
        lead = PracticalTask(org_id=org, created_by=admin, assignee_id=staff, title="합성 지시 업무", kind="FOLLOW_UP",
                             status="OPEN", priority="HIGH", due_date=day + timedelta(days=3), request_key=uuid.uuid4().hex)
        done = PracticalTask(org_id=org, created_by=admin, assignee_id=staff, title="합성 완료 업무", kind="OTHER",
                             status="COMPLETED", priority="NORMAL", request_key=uuid.uuid4().hex)
        db.add_all([mine, lead, done])
        ev_lead = TeamEvent(org_id=org, title="합성 지시 방문", kind="VISIT", start_date=day + timedelta(days=1),
                            assignee_ids=[str(m.member_id)], customer_id=uuid.UUID(d["ref"]), created_by=admin, status="TODO")
        ev_own = TeamEvent(org_id=org, title="합성 본인 일정", kind="TASK", start_date=day, assignee_ids=[], created_by=staff, status="TODO")
        ev_far = TeamEvent(org_id=org, title="합성 먼 일정", kind="TASK", start_date=day + timedelta(days=30), assignee_ids=[],
                           created_by=staff, status="TODO")
        db.add_all([ev_lead, ev_own, ev_far])
        for who, status, cid in ((staff, "CONFIRMED", d["ref"]), (staff, "DRAFT", None), (staff, "CANCELLED", None),
                                 (staff, "CONFIRMED", d["forbidden"]), (admin, "CONFIRMED", None)):
            db.add(WorkActivity(org_id=org, request_key=uuid.uuid4().hex, performer_user_id=who, occurred_on=day,
                                activity_type="VISIT", customer_id=uuid.UUID(cid) if cid else None, purpose="합성 활동",
                                confirmation_status=status))
        db.commit()


def test_workspace_calendar_directives_todo(scenario):  # noqa: F811
    d, staff, admin = scenario
    _seed(d)
    w = staff.get("/api/personal-agent").json()["workspace"]
    assert w["read_only"] and w["directive_basis"] == "CREATED_BY_OTHER"
    # 캘린더: 오늘~7일만(30일 뒤 일정 제외), 지시 일정은 작성자 표시
    titles = [e["title"] for e in w["calendar"]]
    assert "합성 본인 일정" in titles and "합성 지시 방문" in titles and "합성 먼 일정" not in titles
    visit = next(e for e in w["calendar"] if e["title"] == "합성 지시 방문")
    assert visit["from"]["role"] == "ADMIN" and visit["customer"]
    assert next(e for e in w["calendar"] if e["title"] == "합성 본인 일정")["today"] is True
    # TO DO: 미완료만, 기한 지남 먼저
    todo = [t["title"] for t in w["todo"]]
    assert todo == ["합성 본인 업무", "합성 지시 업무"] and w["todo"][0]["overdue"] is True
    # 지시사항: 작성자 ≠ 본인 업무·일정만(완료 업무 제외)
    dirs = {(x["source"], x["title"]) for x in w["directives"]}
    assert dirs == {("TASK", "합성 지시 업무"), ("EVENT", "합성 지시 방문")}
    assert all(x["from"]["role"] == "ADMIN" for x in w["directives"])
    # 관리자 화면에는 직원 업무가 보이지 않는다(본인 범위만)
    aw = admin.get("/api/personal-agent").json()["workspace"]
    assert aw["todo"] == [] and aw["directives"] == []


def test_my_activities_tool_self_only(scenario):  # noqa: F811
    d, staff, _ = scenario
    _seed(d)
    day = practical.today().isoformat()
    sid, _, _ = _ids(d)
    with SessionLocal() as db:
        u = db.get(User, sid)
        ctx = tools.ToolContext(db=db, user=u, allowed=allowed_customer_ids(db, u), trace_id="c16")
        r = tools.execute(ctx, "get_my_activities", {"start": day, "end": day})
        assert r["status"] == "OK" and r["total_count"] == 3  # 취소·타인 활동 제외
        assert {x["confirmation_status"] for x in r["records"]} == {"CONFIRMED", "DRAFT"}
        assert "(권한 밖 거래처)" in [x["customer"] for x in r["records"]]
        assert tools.execute(ctx, "get_my_activities", {"start": day, "end": "2000-01-01"})["status"] == "ERROR"
        empty = tools.execute(ctx, "get_my_activities", {"start": "2001-01-01", "end": "2001-01-02"})
        assert empty["status"] == "EMPTY" and empty["records"] == []
    assert "get_my_activities" in direct_agent.READ_TOOLS


def test_personal_chat_marked_internal(scenario):  # noqa: F811
    _, staff, _ = scenario
    sid = staff.post("/api/personal-agent/chat").json()["session_id"]
    with SessionLocal() as db:
        s = db.get(ChatSession, uuid.UUID(sid))
        assert s.settings["purpose"] == direct_agent.INTERNAL_PURPOSE and s.settings["web_enabled"] is False
        s.settings = {"search_mode": "INTERNAL_ONLY", "web_enabled": False}  # 기존(표시 없는) 세션
        db.commit()
    assert staff.post("/api/personal-agent/chat").json()["session_id"] == sid
    with SessionLocal() as db:
        assert db.get(ChatSession, uuid.UUID(sid)).settings["purpose"] == direct_agent.INTERNAL_PURPOSE
    assert "get_my_activities" in direct_agent.INTERNAL_GUIDE and "지어내지" in direct_agent.INTERNAL_GUIDE


def test_daily_report_uses_own_data_in_internal_session(scenario, monkeypatch):  # noqa: F811
    """일일보고 요청: 내부 대화 세션이면 시스템 지침이 붙고, 모델은 본인 활동 도구 결과만 근거로 쓴다(Mock Gemini)."""
    from app.config import get_settings
    from tests import direct_mock
    d, staff, _ = scenario
    _seed(d)
    monkeypatch.setattr(get_settings(), "chat_agent_mode", "direct")
    day = practical.today().isoformat()
    email = f"h01-staff-{d['suffix']}@demo.local"
    seen = direct_mock.install(monkeypatch, email, lambda n, last:
                               direct_mock.call("get_my_activities", {"start": day, "end": day}) if n == 1 else
                               direct_mock.text(f"오늘 한 일: 활동 {last['total_count']}건(기록 기준)"))
    try:
        sid = staff.post("/api/personal-agent/chat").json()["session_id"]
        r = staff.post("/api/v1/agent/runs", json={"session_id": sid, "text": "일일보고 작성해줘", "request_id": uuid.uuid4().hex})
        assert r.status_code == 202, r.text
        run_ = staff.get(f"/api/v1/agent/runs/{r.json()['run_id']}").json()
        assert run_["status"] == "COMPLETED", run_
        system = seen[0]["messages"][0]["content"]
        assert "[에이전트 · 내부 업무 대화]" in system
        assert any(t["function"]["name"] == "get_my_activities" for t in seen[0].get("tools", []))
        msgs = staff.get(f"/api/sessions/{sid}/messages").json()["items"]
        assert msgs[-1]["content"] == "오늘 한 일: 활동 3건(기록 기준)"
    finally:
        direct_agent.GEMINI_TRANSPORT = None
    # 일반 업무 채팅 세션에는 내부 지침이 붙지 않는다
    seen2 = direct_mock.install(monkeypatch, email, lambda n, last: direct_mock.text("안녕하세요"))
    try:
        direct_mock.run(staff, "안녕")
        assert "[에이전트 · 내부 업무 대화]" not in seen2[0]["messages"][0]["content"]
    finally:
        direct_agent.GEMINI_TRANSPORT = None
