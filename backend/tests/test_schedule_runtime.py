"""A25 calendar integration: actual API and isolated PostgreSQL, no external model."""
import uuid
from datetime import timedelta,date,datetime,timezone
from sqlalchemy import select
from app.db import SessionLocal
from app.models import TeamEvent,TeamMember,User,WorkJob,Message
from app.harness import practical,schedule_runtime
from app import schedule_chat,jobs
from tests.test_h01_s014 import scenario,send,block
from tests.test_practical_personal import users,event

def sid(staff):return staff.post("/api/sessions",json={}).json()["session_id"]
def lookup(staff,s):return send(staff,s,"오늘 오후 일정 알려줘")
def get(eid):
    with SessionLocal() as db:
        e=db.get(TeamEvent,uuid.UUID(eid))
        return (e.active,e.start_date,e.start_time,e.status)

def test_calendar_read_then_confirm_move_and_cancel(scenario):
    d,staff,admin=scenario
    day=practical.today()
    morning=event(staff,d["ref"],start_time="09:00")
    first=event(staff,d["ref"],start_time="13:00")
    second=event(staff,d["other"],start_time="15:00")
    event(admin,d["forbidden"],start_time="14:00")
    s=sid(staff);q=lookup(staff,s)
    assert q["status"]=="COMPLETED",q
    assert [x["event_id"] for x in block(q)["schedule_rows"]]==[first["event_id"],second["event_id"]]
    p=send(staff,s,"그중 첫 번째 병원 방문을 내일로 옮겨줘")
    assert p["status"]=="NEEDS_INPUT",p
    assert block(p)["schedule_proposal"]["event_id"]==first["event_id"]
    assert get(first["event_id"])==(True,day,"13:00","TODO")
    r=send(staff,s,"일정 변경 확정")
    assert r["status"]=="COMPLETED" and get(first["event_id"])[1]==day+timedelta(days=1),r
    assert get(second["event_id"])[1]==day
    p=send(staff,s,"아까 변경한 일정 취소해줘")
    assert p["status"]=="NEEDS_INPUT" and get(first["event_id"])[0]
    r=send(staff,s,"일정 취소 확정")
    assert r["status"]=="COMPLETED" and not get(first["event_id"])[0]
    assert get(second["event_id"])[0]
    assert staff.get("/api/practical/tasks").json()["summary"]["total"]==0

def test_stale_and_revoked_schedule_selection(scenario):
    d,staff,_=scenario
    e=event(staff,d["ref"],start_time="13:00")
    s=sid(staff)
    lookup(staff,s)
    p=send(staff,s,"첫 번째 일정을 내일로 옮겨줘")
    assert p["status"]=="NEEDS_INPUT" and block(p)["schedule_proposal"]
    assert staff.patch("/api/team/events/"+e["event_id"],json={"start_time":"16:00"}).status_code==200
    r=send(staff,s,"일정 변경 확정")
    assert r["status"]=="NEEDS_INPUT" and get(e["event_id"])[1]==practical.today()
    s=sid(staff);lookup(staff,s)
    p=send(staff,s,"첫 번째 일정 취소해줘")
    assert block(p)["schedule_proposal"]
    uid,_,_=users(d)
    from app.models import UserCustomerScope
    with SessionLocal() as db:
        db.delete(db.get(UserCustomerScope,(uid,uuid.UUID(d["ref"]))));db.commit()
    r=send(staff,s,"일정 취소 확정")
    assert r["status"]=="NEEDS_INPUT" and get(e["event_id"])[0]

def test_calendar_no_negated_or_invalid_or_denied_creation(scenario):
    d,staff,_=scenario
    with SessionLocal() as db:forbidden=db.get(__import__("app.models",fromlist=["Customer"]).Customer,uuid.UUID(d["forbidden"])).canonical_name
    s=sid(staff)
    for text in ["오늘 일정 잡아줘 하지 마","오늘 오후 25:99 일정 등록해줘",forbidden+" 내일 일정 잡아줘"]:
        r=send(staff,s,text)
        assert block(r).get("kind")=="schedule_action",r
    uid,_,oid=users(d)
    with SessionLocal() as db:
        assert not list(db.scalars(select(TeamEvent).where(TeamEvent.org_id==oid)))
    assert staff.post("/api/team/events",json={"title":"invalid","start_time":"25:99"}).status_code==400
    assert schedule_chat.parse_time("오전 12시")=="00:00"
    assert schedule_chat.parse_time("오후 12시")=="12:00"
    assert schedule_chat.parse_time("오후 3:30")=="15:30"
    assert schedule_chat.parse_date("담주 월요일",date(2026,11,29))==date(2026,11,30)

def test_team_read_scope_and_member(scenario):
    d,staff,admin=scenario
    uid,aid,oid=users(d)
    with SessionLocal() as db:
        m=TeamMember(org_id=oid,name="합성팀원",user_id=uid)
        db.add(m);db.flush();mid=str(m.member_id);db.commit()
    allowed=event(admin,d["ref"],assignee_ids=[mid],start_time="13:00")
    hidden=event(admin,d["forbidden"],assignee_ids=[mid],start_time="13:00")
    s=sid(staff)
    r=send(staff,s,"오늘 합성팀원 일정 알려줘")
    assert [x["event_id"] for x in block(r)["schedule_rows"]]==[allowed["event_id"]],r

def test_same_attempt_fence_and_stale_failure(scenario):
    d,staff,_=scenario
    uid,aid,oid=users(d)
    with SessionLocal() as db:
        j=jobs.enqueue(db,org_id=oid,kind="OUTBOX_SWEEP",ref_id=None,key="qa-fence:"+uuid.uuid4().hex)
        jid=j.job_id;db.commit()
        first=jobs.claim(db,jid,receipt=True)
        j=db.get(WorkJob,jid,populate_existing=True);j.lease_until=datetime.now(timezone.utc)-timedelta(seconds=1);db.commit()
        second=jobs.claim(db,jid,receipt=True)
    assert first[1]+1==second[1]
    token=jobs.current_job.set(jid);attempt=jobs.current_attempt.set(first[1])
    try:
        import pytest
        with SessionLocal() as db:
            with pytest.raises(jobs.PlannerLeaseLost):jobs.complete_in_tx(db)
            db.rollback()
            with pytest.raises(jobs.PlannerLeaseLost):jobs.checkpoint(db,"stale",{"bad":True})
            db.rollback()
        assert jobs._fail(jid,"stale",True)=="CRASHED"
    finally:
        jobs.current_attempt.reset(attempt);jobs.current_job.reset(token)
    with SessionLocal() as db:
        j=db.get(WorkJob,jid)
        assert j.status=="RUNNING" and j.attempts==second[1] and not j.last_error and "stale" not in j.checkpoint
    assert jobs.process(*second)=="SUCCEEDED"
    assert jobs.process(*first)=="CRASHED"

def test_calendar_dashboard_scope_and_historical_read(scenario):
    d,staff,admin=scenario
    day=practical.today().isoformat()
    hidden=event(admin,d["forbidden"])
    own=event(staff,d["ref"],start_time="13:00")
    r=staff.get(f"/api/team/events?start={day}&end={day}").json()
    assert hidden["event_id"] not in {e["event_id"] for e in r["items"]}
    assert staff.patch("/api/team/events/"+hidden["event_id"],json={"start_time":"09:00"}).status_code==404
    assert staff.delete("/api/team/events/"+hidden["event_id"]).status_code==404
    s=sid(staff);run=lookup(staff,s)
    assert own["event_id"] in {e["event_id"] for e in block(run)["schedule_rows"]}
    from app.models import UserCustomerScope
    uid,_,_=users(d)
    with SessionLocal() as db:
        db.delete(db.get(UserCustomerScope,(uid,uuid.UUID(d["ref"]))));db.commit()
    current=staff.get("/api/v1/agent/runs/"+run["run_id"]).json()
    assert block(current)["kind"]=="scope_revoked"
    msgs=staff.get("/api/sessions/"+s+"/messages").json()["items"]
    assert msgs[-1]["content_blocks"]["kind"]=="scope_revoked"
    with SessionLocal() as db:
        m=db.get(Message,uuid.UUID(run["assistant_message"]["message_id"]))
        assert m.content_blocks["kind"]=="schedule_list"  # original preserved
