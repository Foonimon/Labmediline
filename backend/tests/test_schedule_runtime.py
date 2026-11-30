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
