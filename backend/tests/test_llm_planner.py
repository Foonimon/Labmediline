import json,uuid,pytest
from sqlalchemy import select
from app.config import get_settings
from app.db import SessionLocal
from app.models import ToolCall,SessionWorkRecord
from app.harness import runtime, llm_planner
from app.providers.base import ModelResponse
from tests.test_h01_s014 import scenario,send,block

def install(monkeypatch,script):
    monkeypatch.setattr(get_settings(),"llm_planner_demo_enabled",True)
    orig=runtime.gateway.generate
    observed=[]
    def fake(provider,req):
        if req.purpose!="PLAN":
            return orig(provider,req)
        assert provider=="fixture"
        c=req.evidence["planner_contract"]
        observed.append(c)
        payload=script(c,len(observed))
        return ModelResponse(status="COMPLETED",text=json.dumps(payload,ensure_ascii=False),
                             provider="fixture",model_id="fixture-demo",is_demo=True)
    monkeypatch.setattr(runtime.gateway,"generate",fake)
    return observed

def call(name,args):
    return dict(action="CALL",intent="READ",objective="synthetic lookup",calls=[dict(tool=name,args=args)])
def done(c):
    refs=[r["ref"] for r in c["results"]]
    return dict(action="DONE",intent="READ",objective="synthetic lookup",answer_refs=refs,result_ref=refs[-1])
def run(staff,text="합성 자료를 조회해줘"):
    sid=staff.post("/api/sessions",json={}).json()["session_id"]
    return sid,send(staff,sid,text)
def outcome(r):
    return block(r)["evidence"]["llm_plan"]

def test_multi_tool_partial_and_actual_rows(scenario,monkeypatch):
    d,staff,_=scenario
    def script(c,n):
        if n==1:return call("list_devices",{"customer_id":d["ref"]})
        if n==2:
            row=next(x for x in c["results"][-1]["result"]["records"] if x["model"]=="3100")
            return call("search_devices_org",{"models":[row["model"]],"exclude_customer_id":d["ref"],"limit":3})
        return done(c)
    observed=install(monkeypatch,script)
    sid,r=run(staff,"비교 거래처 3곳을 조회해줘")
    assert r["status"]=="COMPLETED",r
    out=outcome(r)
    assert out["status"]=="PARTIAL" and out["returned_count"]==2 and len(observed)==3,out
    rows=out["results"][-1]["result"]["records"]
    assert {x["customer_id"] for x in rows}=={d["other"],d["older"]}
    assert all(x["customer"] in r["assistant_message"]["content"] for x in rows)
    with SessionLocal() as db:
        logs=list(db.scalars(select(ToolCall).where(ToolCall.run_id==uuid.UUID(r["run_id"])).order_by(ToolCall.call_id)))
        assert [x.tool for x in logs]==["list_devices","search_devices_org"]
        assert db.scalar(select(SessionWorkRecord).where(SessionWorkRecord.session_id==uuid.UUID(sid))) is None

@pytest.mark.parametrize("kind,reason",[("fake","UNEXECUTED_OR_MISSING_REQUIRED_RESULT"),("unknown","UNKNOWN_TOOL"),("denied","CUSTOMER_SCOPE_DENIED"),("extra","UNKNOWN_ARGUMENT"),("malformed","INVALID_PLAN")])
def test_reject_invalid_decision(scenario,monkeypatch,kind,reason):
    d,staff,_=scenario
    def script(c,n):
        if kind=="fake":return dict(action="DONE",intent="READ",objective="lookup",answer_refs=["call:999"],result_ref="call:999")
        if kind=="unknown":return call("execute_sql",{"sql":"SELECT 1"})
        if kind=="denied":return call("list_devices",{"customer_id":d["forbidden"]})
        if kind=="extra":return call("list_devices",{"customer_id":d["ref"],"org_id":d["ref"]})
        return ["invalid"]
    install(monkeypatch,script)
    _,r=run(staff)
    assert r["status"]=="FAILED",r
    out=outcome(r)
    assert out["reason"]==reason and out["calls_executed"]==0,out
    assert r["verification"]["status"]!="PASS"

def test_duplicate_call(scenario,monkeypatch):
    d,staff,_=scenario
    install(monkeypatch,lambda c,n:call("list_devices",{"customer_id":d["ref"]}))
    _,r=run(staff)
    assert r["status"]=="FAILED",r
    assert outcome(r)["reason"]=="DUPLICATE_CALL" and outcome(r)["calls_executed"]==1

def test_empty_result(scenario,monkeypatch):
    d,staff,_=scenario
    install(monkeypatch,lambda c,n:call("get_qc_history",{"device_id":d["old"]}) if n==1 else done(c))
    _,r=run(staff)
    assert r["status"]=="COMPLETED",r
    assert outcome(r)["status"]=="NO_RESULTS" and outcome(r)["returned_count"]==0

def test_scope_changed_after_model(scenario,monkeypatch):
    d,staff,_=scenario
    orig=llm_planner.current_scope
    checked=[]
    def scope(*a):
        checked.append(1)
        return orig(*a) and len(checked)<2
    monkeypatch.setattr(llm_planner,"current_scope",scope)
    install(monkeypatch,lambda c,n:call("list_devices",{"customer_id":d["ref"]}))
    _,r=run(staff)
    assert r["status"]=="FAILED",r
    assert outcome(r)["reason"]=="SCOPE_CHANGED" and outcome(r)["calls_executed"]==0
