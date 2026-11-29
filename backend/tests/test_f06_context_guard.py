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


def test_f06_over_limit_never_calls_model(scenario,monkeypatch):
    _,staff,_=scenario
    sid=staff.post("/api/sessions",json={}).json()["session_id"]
    monkeypatch.setattr(context,"spec_for",lambda *a:mock_spec(1))
    calls=[]
    original=runtime.gateway.generate
    def track(*a,**k):
        calls.append(True)
        return original(*a,**k)
    monkeypatch.setattr(runtime.gateway,"generate",track)
    r=send(staff,sid,"일반 기술 설명을 알려줘")
    assert not calls,"over-limit context reached the model"
    assert r["status"]=="FAILED" and r["error_code"]=="CTX-02"
    assert_quarantined(r)


def test_f06_corrupt_pending_handoff_never_calls_model(scenario,monkeypatch):
    _,staff,_=scenario
    sid=staff.post("/api/sessions",json={}).json()["session_id"]
    monkeypatch.setattr(context,"spec_for",lambda *a:mock_spec(50000))
    for i in range(4):
        assert send(staff,sid,f"일반 기술 설명 {i} 알려줘")["status"]=="COMPLETED"
    force_compact(sid)
    original=context.build_state
    def corrupt(*args,**kwargs):
        state=original(*args,**kwargs)
        state["pending"]={"tampered":True}
        return state
    monkeypatch.setattr(context,"build_state",corrupt)
    calls=[]
    generate=runtime.gateway.generate
    def track(*a,**k):
        calls.append(True)
        return generate(*a,**k)
    monkeypatch.setattr(runtime.gateway,"generate",track)
    r=send(staff,sid,"앞의 설명을 이어서 알려줘")
    assert not calls,"invalid handoff reached the model"
    assert r["status"]=="FAILED" and r["error_code"]=="CTX-01"
    assert_quarantined(r)
    with SessionLocal() as db:
        ck=db.scalar(select(ContextCheckpoint).where(ContextCheckpoint.run_id==uuid.UUID(r["run_id"])).order_by(ContextCheckpoint.checkpoint_no.desc()))
        assert ck.status=="INVALID"
        assert ck.verification["pending_preserved"] is False
        hf=db.scalar(select(ContextHandoff).where(ContextHandoff.checkpoint_id==ck.checkpoint_id))
        assert hf.status=="FAILED" and hf.needs_admin

def test_f06_positive_repeated_compaction_preserves_model_payload(scenario, monkeypatch):
    import json
    from app.models import Message
    _,staff,_=scenario
    sid=staff.post("/api/sessions",json={}).json()["session_id"]
    monkeypatch.setattr(context,"spec_for",lambda *a:mock_spec(50000))
    raw_number="12.5 mg/dL"
    for text in [f"기술 설명에서 {raw_number} 기준을 설명해줘","일반 기술 설명 A","일반 기술 설명 B","일반 기술 설명 C"]:
        assert send(staff,sid,text)["status"]=="COMPLETED"
    force_compact(sid)
    calls=[]
    generate=runtime.gateway.generate
    def track(provider,req):
        calls.append(req)
        return generate(provider,req)
    monkeypatch.setattr(runtime.gateway,"generate",track)
    for i in range(2):
        r=send(staff,sid,f"앞의 기술 설명을 이어서 해줘 {i}")
        assert r["status"]=="COMPLETED",r
        req=calls[-1]
        payload=json.loads(req.messages[0]["content"].split("\n",1)[1])
        assert any(str(n["value"])=="12.5" and n["unit"]=="mg/dL" for n in payload["numbers"]),payload
        assert any(j["ref_id"]==r["run_id"] for j in req.evidence["work_context"]["pending"]["jobs"])
        with SessionLocal() as db:
            ck=db.scalar(select(ContextCheckpoint).where(ContextCheckpoint.run_id==uuid.UUID(r["run_id"])).order_by(ContextCheckpoint.checkpoint_no.desc()))
            assert ck.status=="VALID" and ck.verification["ok"]
            assert ck.state["model_context"]==payload
            original=list(db.scalars(select(Message).where(Message.session_id==uuid.UUID(sid),Message.seq<=ck.to_seq,Message.role.in_(("user","assistant"))).order_by(Message.seq)))
            assert ck.state["message_refs"]==context.message_refs(original)
            assert ck.state["message_refs"][0]["seq"]==1
    with SessionLocal() as db:
        first=db.scalar(select(Message).where(Message.session_id==uuid.UUID(sid),Message.seq==1))
        first.content="synthetic tampering"
        db.commit()
    n=len(calls)
    r=send(staff,sid,"앞의 설명 계속")
    assert r["status"]=="FAILED" and r["error_code"]=="CTX-01"
    assert len(calls)==n
    assert_quarantined(r)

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

def test_f06_transient_handoff_recovers_same_run(scenario,monkeypatch):
    from app.models import AgentRun, Message
    _,staff,_=scenario
    sid=staff.post("/api/sessions",json={}).json()["session_id"]
    monkeypatch.setattr(context,"spec_for",lambda *a:mock_spec(50000))
    for text in ("일반 기술 설명 A 12.5 mg/dL","일반 기술 설명 B","일반 기술 설명 C","일반 기술 설명 D"):
        assert send(staff,sid,text)["status"]=="COMPLETED"
    force_compact(sid)
    original=context.build_state
    calls=[]
    def transient(*a,**k):
        state=original(*a,**k)
        if not calls:
            state["pending"]={"tampered":True}
        calls.append(True)
        return state
    monkeypatch.setattr(context,"build_state",transient)
    generated=[]
    gen=runtime.gateway.generate
    def track(provider,req):
        generated.append(req)
        return gen(provider,req)
    monkeypatch.setattr(runtime.gateway,"generate",track)
    question="원래 기술 설명을 계속해줘"
    res=send(staff,sid,question)
    assert res["status"]=="COMPLETED",res
    assert len(generated)==1 and len(calls)>=2
    assert question==generated[0].messages[-1]["content"]
    rid=uuid.UUID(res["run_id"])
    with SessionLocal() as db:
        r=db.get(AgentRun,rid)
        assert str(r.session_id)==sid
        assert r.plan["task"]["original_request"]==question
        cps=list(db.scalars(select(ContextCheckpoint).where(ContextCheckpoint.run_id==rid).order_by(ContextCheckpoint.checkpoint_no)))
        assert len(cps)>=2 and cps[0].status=="INVALID" and cps[-1].status=="VALID"
        assert cps[-1].reason=="RECOVERY"
        assert cps[-1].verification["ok"] and cps[-1].verification["pending_preserved"]
        assert len(list(db.scalars(select(Message).where(Message.run_id==rid,Message.role=="assistant"))))==1
        j=db.scalar(select(WorkJob).where(WorkJob.ref_id==rid))
        assert j.status=="SUCCEEDED"
    nxt=send(staff,sid,"이어서 설명해줘")
    assert nxt["status"]=="COMPLETED"
