"""A27 regression: direct date-qualified calendar mutation, synthetic data only."""
from datetime import date
import uuid
from sqlalchemy import select
from app.db import SessionLocal
from app.models import TeamEvent,AuditLog,TeamMember
from app import schedule_chat
from tests.test_h01_s014 import scenario,send,block
from tests.test_practical_personal import users

def setup(staff,**kw):
    r=staff.post("/api/team/events",json={"title":"합성김대리 연락일정","note":"합성 업무","kind":"CONTACT",
                    "start_date":"2026-11-30","start_time":"15:30",**kw})
    assert r.status_code==200,r.text
    return r.json()

def session(staff):return staff.post("/api/sessions",json={}).json()["session_id"]

def test_direct_date_move_preserves_same_event(scenario,monkeypatch):
    d,staff,_=scenario
    monkeypatch.setattr(schedule_chat,"_today",lambda:date(2026,11,29))
    e=setup(staff)
    r=send(staff,session(staff),"지금 11/30일 일정에 합성김대리 연락일정 있는데 그거 12월 2일로 변경해줘.")
    assert r["status"]=="COMPLETED",r
    assert block(r)["event_id"]==e["event_id"]
    with SessionLocal() as db:
        row=db.get(TeamEvent,uuid.UUID(e["event_id"]))
        assert row.start_date==date(2026,12,2) and row.start_time=="15:30"
        assert row.note=="합성 업무" and row.title==e["title"] and row.kind=="CONTACT"
        assert row.assignee_ids==e["assignee_ids"] and row.created_by==uuid.UUID(e["created_by"])
        assert len(list(db.scalars(select(TeamEvent).where(TeamEvent.org_id==row.org_id))))==1
        log=db.scalar(select(AuditLog).where(AuditLog.target_id==e["event_id"],AuditLog.action=="team_event.chat_update"))
        assert log.detail["before"]["start_date"]=="2026-11-30" and log.detail["after"]["start_date"]=="2026-12-02"

def test_direct_ambiguity_and_conflict_no_change(scenario,monkeypatch):
    d,staff,_=scenario
    monkeypatch.setattr(schedule_chat,"_today",lambda:date(2026,11,29))
    e=setup(staff);e2=setup(staff)
    s=session(staff)
    q="11/30일 일정에 합성김대리 연락일정 있는데 그거 12월 2일로 변경해줘"
    r=send(staff,s,q);assert r["status"]=="NEEDS_INPUT",r
    assert staff.delete("/api/team/events/"+e2["event_id"]).status_code==200
    setup(staff,title="다른 확정 연락",start_date="2026-12-02")
    r=send(staff,s,q);assert r["status"]=="NEEDS_INPUT",r
    assert block(r).get("reason")=="DESTINATION_CONFLICT"
    with SessionLocal() as db:assert db.get(TeamEvent,uuid.UUID(e["event_id"])).start_date==date(2026,11,30)

def test_direct_other_owner_denied(scenario,monkeypatch):
    d,staff,admin=scenario
    monkeypatch.setattr(schedule_chat,"_today",lambda:date(2026,11,29))
    e=setup(admin)
    r=send(staff,session(staff),"11/30일 일정에 합성김대리 연락일정 있는데 그거 12월 2일로 변경해줘")
    assert r["status"]=="NEEDS_INPUT"
    with SessionLocal() as db:assert db.get(TeamEvent,uuid.UUID(e["event_id"])).start_date==date(2026,11,30)
