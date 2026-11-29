"""A29: existing calendar / own event planning integration (synthetic PG)."""
from datetime import timedelta
import uuid
from sqlalchemy import select
from app.db import SessionLocal
from app.models import TeamEvent, EventPlanning
from app.harness import practical
from tests.test_h01_s014 import scenario
from tests.test_practical_personal import create,link,users

def path(e):return "/api/schedule/events/"+e["event_id"]+"/planning"

def test_create_planning_atomic_and_read_linked_task(scenario):
    d,staff,admin=scenario
    day=practical.today()+timedelta(days=1)
    b={"customer_id":d["ref"],"kind":"CONTACT","start_date":day.isoformat(),"start_time":"14:00",
       "planning":{"duration_minutes":45,"movable":True,"confirmed_appointment":False}}
    r=staff.post("/api/team/events",json=b)
    assert r.status_code==200,r.text
    e=r.json()
    v=staff.get(path(e));assert v.status_code==200,v.text
    assert v.json()["planning"]["duration_minutes"]==45
    assert v.json()["task"] is None and v.json()["device_model"] is None
    assert admin.get(path(e)).status_code==404
    assert admin.put(path(e),json={"duration_minutes":20}).status_code==404
    t=create(staff,customer_id=d["ref"],device_id=d["old"],priority="LOW",due_date=day.isoformat())
    assert link(staff,t,e["event_id"]).status_code==200
    result=staff.get(path(e)).json()
    assert result["task"]["task_id"]==t["task_id"]
    assert result["task"]["priority"]=="LOW" and result["task"]["due_date"]==day.isoformat()
    assert result["task"]["device_id"]==d["old"] and result["device_model"]
    assert staff.get(path(e)).json()["kind"]=="CONTACT"
    bad=staff.post("/api/team/events",json={**b,"planning":{"duration_minutes":0}})
    assert bad.status_code==422
    uid,_,oid=users(d)
    with SessionLocal() as db:
        assert len(list(db.scalars(select(TeamEvent).where(TeamEvent.org_id==oid))))==1
        assert db.get(EventPlanning,uuid.UUID(e["event_id"])).duration_minutes==45

def test_unknown_legacy_and_stale_editor(scenario):
    d,staff,_=scenario
    e=staff.post("/api/team/events",json={"title":"합성 연락","kind":"CONTACT","start_time":"09:00"}).json()
    assert staff.get(path(e)).json()["planning"] is None
    body={"duration_minutes":30,"confirmed_appointment":True,"movable":False,"expected_updated_at":None}
    r=staff.put(path(e),json=body);assert r.status_code==200,r.text
    ts=r.json()["updated_at"]
    assert staff.put(path(e),json=body).status_code==409
    r=staff.put(path(e),json={**body,"duration_minutes":60,"expected_updated_at":ts})
    assert r.status_code==200,r.text
    assert staff.put(path(e),json={**body,"expected_updated_at":ts}).status_code==409
    assert staff.get(path(e)).json()["planning"]["duration_minutes"]==60
    assert staff.patch("/api/team/events/"+e["event_id"],json={"planning":body}).status_code==400

def test_create_other_assignee_planning_is_rolled_back(scenario):
    d,staff,admin=scenario
    uid,_,oid=users(d)
    from app.models import TeamMember,User
    with SessionLocal() as db:
        admin_user=db.scalar(select(User).where(User.org_id==oid,User.role=="ADMIN"))
        assert admin_user and admin_user.user_id!=uid
        other=TeamMember(org_id=oid,user_id=admin_user.user_id,name="합성 타 담당자")
        db.add(other);db.flush();mid=str(other.member_id);db.commit()
    r=staff.post("/api/team/events",json={"title":"합성 타인 업무","kind":"CONTACT","assignee_ids":[mid],
        "planning":{"duration_minutes":20,"movable":True,"confirmed_appointment":False}})
    assert r.status_code==404,r.text
    with SessionLocal() as db:
        assert not list(db.scalars(select(TeamEvent).where(TeamEvent.org_id==oid)))
