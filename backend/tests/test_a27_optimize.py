"""A27 synthetic source-bound visit constraints, candidate recommendations, no real maps."""
from datetime import date,timedelta
import uuid
from types import SimpleNamespace
from sqlalchemy import select
from app.db import SessionLocal
from app.models import Customer,CustomerAlias,CustomerNote,UserCustomerScope,TeamEvent,MemoryVersion
from app.ingest.extract import norm_key
from app.harness import practical,personal
from app import schedule_chat
from tests.test_h01_s014 import scenario,send,block
from tests.test_practical_personal import users,create,link

DAY=date(2026,11,30)
def site(d):
    uid,aid,oid=users(d)
    with SessionLocal() as db:
        c=Customer(org_id=oid,canonical_name="합성 노송병원",region="합성지역")
        db.add(c);db.flush()
        db.add(CustomerAlias(org_id=oid,customer_id=c.customer_id,alias="노송병원",normalized=norm_key("노송병원")))
        db.add(UserCustomerScope(user_id=uid,customer_id=c.customer_id))
        n=CustomerNote(org_id=oid,customer_id=c.customer_id,content="노송병원은 오전에 방문하지 말 것.",created_by=uid)
        db.add(n);db.flush();out=(str(c.customer_id),str(n.note_id));db.commit();return out

def draft(staff,nid,**kw):
    r=staff.post("/api/schedule/visit-rules",json={"source_note_id":nid,"kind":"FORBID","daypart":"MORNING",**kw})
    assert r.status_code==200,r.text
    return r.json()

def approve(admin,rule):
    r=admin.post("/api/schedule/visit-rules/"+rule["rule_id"]+"/approve")
    assert r.status_code==200,r.text
    return r.json()

def event(staff,day,**kw):
    r=staff.post("/api/team/events",json={"title":"합성 연락", "kind":"CONTACT","start_date":day.isoformat(),"start_time":"14:00",**kw})
    assert r.status_code==200,r.text
    return r.json()

def rec(staff,cid,urgent=False):
    r=staff.get(f"/api/schedule/recommend/{cid}?start={DAY}&urgent={str(urgent).lower()}")
    assert r.status_code==200,r.text;return r.json()

def metadata(staff,e,**kw):
    r=staff.put("/api/schedule/events/"+e["event_id"]+"/planning",json={"duration_minutes":60,**kw})
    assert r.status_code==200,r.text

def test_nosong_a_b_and_chat_no_mutation(scenario,monkeypatch):
    d,staff,admin=scenario;cid,nid=site(d)
    monkeypatch.setattr(practical,"today",lambda:DAY)
    monkeypatch.setattr(schedule_chat,"_today",lambda:DAY)
    r=draft(staff,nid)
    assert r["status"]=="DRAFT" and r["approved_by"] is None
    assert staff.post("/api/schedule/visit-rules/"+r["rule_id"]+"/approve").status_code==403
    assert rec(staff,cid)["plan_a"] is None
    a=approve(admin,r)
    assert a["status"]=="APPROVED" and a["memory_version_id"]
    with SessionLocal() as db:
        m=db.get(MemoryVersion,uuid.UUID(a["memory_version_id"]))
        assert m.summary=="노송병원은 오전에 방문하지 말 것."
    evs=[event(staff,DAY+timedelta(days=i)) for i in range(3)]
    result=rec(staff,cid)
    assert result["plan_a"]["date"]=="2026-12-03" and result["plan_a"]["daypart"]=="AFTERNOON"
    assert result["plan_a"]["travel_status"]=="UNAVAILABLE" and result["plan_b"] is None
    assert result["plan_a"]["constraint_refs"][0]["memory_version_id"]==a["memory_version_id"]
    task=create(staff,kind="CONTACT",priority="LOW",due_date="2026-12-01")
    linked=link(staff,task,evs[0]["event_id"]);assert linked.status_code==200,linked.text
    metadata(staff,evs[0],movable=True,confirmed_appointment=False)
    result=rec(staff,cid,urgent=True)
    assert result["preferred"]=="B" and result["plan_b"]["date"]=="2026-11-30"
    assert result["plan_b"]["swap"]["replacement_date"]=="2026-12-01"
    assert result["plan_b"]["swap"]["replacement_daypart"]=="MORNING"
    assert result["plan_b"]["swap"]["task_id"]==task["task_id"] and result["auto_applied"] is False
    sid=staff.post("/api/sessions",json={}).json()["session_id"]
    r=send(staff,sid,"노송병원 방문 일정 잡아줘.")
    assert r["status"]=="NEEDS_INPUT",r
    assert block(r)["recommendation"]["plan_a"]["date"]=="2026-12-03"
    with SessionLocal() as db:
        uid,aid,oid=users(d)
        rows=list(db.scalars(select(TeamEvent).where(TeamEvent.org_id==oid)))
        assert len(rows)==3 and db.get(TeamEvent,uuid.UUID(evs[0]["event_id"])).start_date==DAY
    metadata(staff,evs[0],movable=True,confirmed_appointment=True)
    assert rec(staff,cid)["plan_b"] is None

def test_rule_change_issues_and_briefing(scenario,monkeypatch):
    d,staff,admin=scenario;cid,nid=site(d)
    monkeypatch.setattr(practical,"today",lambda:DAY)
    e=event(staff,DAY,customer_id=cid,kind="VISIT",start_time="09:00")
    a=approve(admin,draft(staff,nid))
    # Existing event now conflicts; not automatically changed.
    issues=staff.get("/api/schedule/issues").json()["items"]
    assert len(issues)==1 and issues[0]["event_id"]==e["event_id"] and issues[0]["reason"]=="VISIT_RULE_CONFLICT"
    assert issues[0]["issue_id"]==staff.get("/api/schedule/issues").json()["items"][0]["issue_id"]
    uid,_,_=users(d)
    from app.models import User
    with SessionLocal() as db:
        payload=personal.build(db,db.get(User,uid),DAY,SimpleNamespace(reminder_enabled=True,suggestion_enabled=True))
        assert payload["schedule_issues"][0]["issue_id"]==issues[0]["issue_id"]
        assert db.get(TeamEvent,uuid.UUID(e["event_id"])).start_time=="09:00"
    forbidden=staff.post("/api/team/events",json={"title":"불가","customer_id":cid,"kind":"VISIT","start_date":DAY.isoformat(),"start_time":"10:00"})
    assert forbidden.status_code==409
    assert staff.patch("/api/team/events/"+e["event_id"],json={"start_time":"13:00"}).status_code==200
    assert staff.get("/api/schedule/issues").json()["items"]==[]
    # Stale source must not be treated as approved or ignored.
    with SessionLocal() as db:
        db.get(CustomerNote,uuid.UUID(nid)).active=False;db.commit()
    result=rec(staff,cid)
    assert result["plan_a"] is None and result["uncertain_rule_ids"]==[a["rule_id"]]
    assert staff.get("/api/schedule/visit-rules/"+cid).json()["approved"]==[]

def test_deadline_prevents_swap_and_forbidden_scope(scenario):
    d,staff,admin=scenario;cid,nid=site(d)
    approve(admin,draft(staff,nid))
    e=event(staff,DAY)
    task=create(staff,kind="CONTACT",priority="LOW",due_date=DAY.isoformat())
    assert link(staff,task,e["event_id"]).status_code==200
    metadata(staff,e,movable=True,confirmed_appointment=False)
    assert rec(staff,cid)["plan_b"] is None
    assert staff.get(f"/api/schedule/recommend/{d['forbidden']}?start={DAY}").status_code==403
