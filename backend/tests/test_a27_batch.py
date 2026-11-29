"""Atomic batch approval and stale proposal regression, actual isolated PG."""
from datetime import timedelta
import uuid
import pytest
from sqlalchemy import select
from app.db import SessionLocal
from app.models import TeamEvent,AuditLog
from app.harness import practical,schedule_batch
from tests.test_h01_s014 import scenario
from tests.test_practical_personal import create,link
from tests.test_a27_optimize import event,metadata

def fixture(staff):
    day=practical.today()+timedelta(days=1)
    es=[event(staff,day+timedelta(days=i),start_time="14:00") for i in range(2)]
    for e in es:
        t=create(staff,kind="CONTACT",priority="LOW",due_date=(day+timedelta(days=4)).isoformat())
        assert link(staff,t,e["event_id"]).status_code==200
        metadata(staff,e,movable=True,confirmed_appointment=False)
    moves=[{"event_id":e["event_id"],"start_date":es[1-i]["start_date"],"start_time":"14:00"}
           for i,e in enumerate(es)]
    return es,moves

def current(es):
    with SessionLocal() as db:return [(db.get(TeamEvent,uuid.UUID(e["event_id"])).start_date.isoformat(),
                                      db.get(TeamEvent,uuid.UUID(e["event_id"])).start_time) for e in es]
def preview(staff,moves):
    r=staff.post("/api/schedule/batch/preview",json={"moves":moves})
    assert r.status_code==200,r.text;return r.json()
def apply(staff,token,confirm=True):
    return staff.post("/api/schedule/batch/apply",json={"token":token,"confirm":confirm})

def test_batch_preview_confirm_swap_id_and_audit(scenario):
    d,staff,admin=scenario
    es,moves=fixture(staff);before=current(es)
    p=preview(staff,moves);assert current(es)==before and not p["auto_applied"]
    assert apply(staff,p["token"],False).status_code==422
    assert apply(admin,p["token"]).status_code==409
    assert current(es)==before
    r=apply(staff,p["token"]);assert r.status_code==200,r.text
    assert current(es)==[(m["start_date"],m["start_time"]) for m in moves]
    assert apply(staff,p["token"]).status_code==409
    with SessionLocal() as db:
        for e in es:
            rows=list(db.scalars(select(AuditLog).where(AuditLog.target_id==e["event_id"],AuditLog.action=="team_event.batch_update")))
            assert len(rows)==1 and rows[0].detail["proposal_id"]==p["proposal_id"]
            assert rows[0].detail["before"]["event_id"]==rows[0].detail["after"]["event_id"]==e["event_id"]

def test_batch_stale_protection_and_atomic_rollback(scenario,monkeypatch):
    d,staff,_=scenario
    es,moves=fixture(staff);before=current(es)
    p=preview(staff,moves)
    # A new exact overlapping appointment after preview invalidates all moves.
    blocking=event(staff,practical.today()+timedelta(days=1),start_time="14:00")
    assert apply(staff,p["token"]).status_code==409
    assert current(es)==before
    assert staff.delete("/api/team/events/"+blocking["event_id"]).status_code==200
    p=preview(staff,moves)
    orig=schedule_batch.audit;calls=[]
    def fault(*a,**kw):
        calls.append(1)
        if len(calls)==2:raise RuntimeError("synthetic transaction failure")
        orig(*a,**kw)
    monkeypatch.setattr(schedule_batch,"audit",fault)
    with pytest.raises(RuntimeError,match="synthetic transaction failure"):
        apply(staff,p["token"])
    assert len(calls)==2 and current(es)==before
    with SessionLocal() as db:
        assert not list(db.scalars(select(AuditLog).where(AuditLog.target_id.in_([e["event_id"] for e in es]),
                                                      AuditLog.action=="team_event.batch_update")))
    monkeypatch.setattr(schedule_batch,"audit",orig)
    r=apply(staff,p["token"]);assert r.status_code==200,r.text

def test_batch_protected_and_overlapping_intervals(scenario):
    d,staff,_=scenario
    es,moves=fixture(staff);before=current(es)
    moves[0]["start_date"]=moves[1]["start_date"]
    moves[0]["start_time"]="14:30"
    assert staff.post("/api/schedule/batch/preview",json={"moves":moves}).status_code==409
    assert current(es)==before
    metadata(staff,es[0],movable=True,confirmed_appointment=True)
    assert staff.post("/api/schedule/batch/preview",json={"moves":moves}).status_code==409
    assert current(es)==before
