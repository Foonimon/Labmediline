"""C16 (A33 §6.2): 방문 전 자료 준비 — AI 도구와 08시 브리핑이 같은 서버 함수를 사용."""
import uuid
from datetime import timedelta

from sqlalchemy import select

from app.db import SessionLocal
from app.harness import personal, practical, tools
from app.models import Agent, Customer, TeamEvent, TeamMember, User
from app.security import allowed_customer_ids


def _ctx(db, email):
    u = db.scalar(select(User).where(User.email == email))
    return u, tools.ToolContext(db=db, user=u, allowed=allowed_customer_ids(db, u), trace_id="c16")


def _cid(db, name):
    return db.scalar(select(Customer.customer_id).where(Customer.canonical_name == name))


def test_prepare_visit_tool_reads_real_sections_and_scope():
    with SessionLocal() as db:
        u, ctx = _ctx(db, "staff.a@demo.local")
        r = tools.execute(ctx, "prepare_visit", {"customer_id": str(_cid(db, "다온의원"))})
        assert r["status"] == "OK", r
        p = r["records"][0]
        assert p["customer_name"] == "다온의원" and p["sections"]["devices"] == "OK"
        assert p["similar_cases"] and all(x["customer_name"] != "다온의원" for x in p["similar_cases"])  # 타 거래처 동일 모델
        assert any("이동 시간은 미확인" in c for c in p["checklist"])
        assert all(x["report_id"] for x in p["service_reports"])
        # 본인 방문 일정이 없으면 준비 완료로 표시하지 않음
        empty = tools.execute(ctx, "prepare_visit", {"day": "2031-01-01"})
        assert empty["status"] == "EMPTY" and empty["records"] == []
        _, ctx_b = _ctx(db, "staff.b@demo.local")
        assert tools.execute(ctx_b, "prepare_visit", {"customer_id": str(_cid(db, "미르병원"))})["status"] == "DENIED"
        sim = tools.execute(ctx_b, "prepare_visit", {"customer_id": str(_cid(db, "다온의원"))})["records"][0]["similar_cases"]
        assert {x["customer_name"] for x in sim} <= {"가람내과의원"}  # 권한 범위 안의 타 거래처만


def test_briefing_visit_has_checklist_and_similar_cases():
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        m = TeamMember(org_id=u.org_id, name="C16 합성 " + uuid.uuid4().hex[:4], user_id=u.user_id, sort_order=999)
        db.add(m); db.flush()
        day = practical.today() + timedelta(days=1)
        ev = TeamEvent(org_id=u.org_id, title="C16 방문", kind="VISIT", start_date=day, assignee_ids=[str(m.member_id)],
                       customer_id=_cid(db, "다온의원"), note="c16", created_by=u.user_id)
        db.add(ev); db.flush()
        agent = db.scalar(select(Agent).where(Agent.user_id == u.user_id))
        s = personal.ensure_setting(db, agent.agent_id)
        try:
            payload = personal.build(db, u, day, s)
            v = next(x for x in payload["visits"] if x["event_id"] == str(ev.event_id))
            assert v["checklist"] and v["similar_case_ids"] and v["prep_sections"]["devices"] == "OK"
        finally:
            db.rollback()


from tests.test_h01_s014 import scenario  # noqa: E402,F401
from tests.test_llm_planner import call, install, outcome, run  # noqa: E402


def test_planner_calls_prepare_visit(scenario, monkeypatch):  # noqa: F811
    d, staff, _ = scenario

    def script(c, n):
        if n == 1:
            return call("prepare_visit", {"customer_id": d["ref"]})
        refs = [r["ref"] for r in c["results"]]
        return dict(action="DONE", intent="READ", objective="방문 준비", answer_refs=refs, result_ref=refs[-1])
    install(monkeypatch, script)
    _, r = run(staff, "내일 방문할 예정이니까 관련 자료 준비해줘")
    res = [x for x in outcome(r)["results"] if x["tool"] == "prepare_visit"][0]["result"]
    assert res["status"] == "OK" and res["records"][0]["customer_id"] == d["ref"]
    assert res["records"][0]["sections"]["devices"] == "OK"
