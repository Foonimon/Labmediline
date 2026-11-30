"""F06 fail-closed context checks in the real isolated API/PG environment."""
import uuid
from types import SimpleNamespace
from sqlalchemy import select
from app.db import SessionLocal
from app.harness import context, runtime
from app.models import ChatSession, ContextCheckpoint, ContextHandoff, WorkJob
from tests.test_h01_s014 import scenario, send, block


def force_compact(sid):
    with SessionLocal() as db:
        s=db.get(ChatSession,uuid.UUID(sid))
        s.settings={**(s.settings or {}),"force_compact":True}
        db.commit()


def mock_spec(window):
    return SimpleNamespace(model_key="fixture-demo",context_window=window,max_output_tokens=100,
                           compaction_ratio=0.75,is_mock=True)


def assert_quarantined(r):
    with SessionLocal() as db:
        j=db.scalar(select(WorkJob).where(WorkJob.ref_id==uuid.UUID(r["run_id"])))
        assert j.status=="QUARANTINED" and j.needs_admin


def test_f06_orchestrator_delivery_validates_persisted_state(scenario):
    from app.harness import orchestrator
    from app.models import AgentRun, User, SymptomCode
    _,staff,_=scenario
    sid=staff.post("/api/sessions",json={}).json()["session_id"]
    r=send(staff,sid,"일반 기술 설명")
    with SessionLocal() as db:
        run=db.get(AgentRun,uuid.UUID(r["run_id"]))
        user=db.get(User,run.user_id)
        db.add(SymptomCode(code="QA-"+uuid.uuid4().hex[:16], org_id=run.org_id, label="Synthetic only", synonyms=["not-present-in-input"]))
        db.flush()
        req=orchestrator.request_analysis(db,user=user,session_id=run.session_id,run_id=run.run_id,text="3100 합성 미등록 증상")
        res=orchestrator.execute(db,req)
        assert res["status"]=="INSUFFICIENT",res
        db.flush()
        assert orchestrator.publish_session_context(db,req)
        db.flush()
        assert req.delivery_status=="DELIVERED"
        assert orchestrator.verify_delivery(db,req)
        db.flush()
        req.result={**req.result,"unverified_data":"synthetic mutation"}
        db.flush()
        assert not orchestrator.verify_delivery(db,req)
        db.flush()
        ck=db.scalar(select(ContextCheckpoint).where(ContextCheckpoint.orchestrator_request_id==req.request_id))
        assert ck.status=="INVALID" and not ck.verification["state_preserved"]
