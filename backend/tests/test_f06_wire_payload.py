"""F06 wire-boundary regression. All HTTP goes to an in-process MockTransport."""
import json
from types import SimpleNamespace
import httpx
import pytest
from app.providers import test_ai
from app.providers.base import ModelRequest, SYSTEM_POLICY
from app.providers.anthropic import AnthropicProvider

def request():
    ev={"context":{"customer_id":"customer-A","device_id":"device-A"},
        "work_context":{"pending":{"task":{"task_id":"task-A","status":"PENDING"},
          "master_changes":[{"request_id":"change-A","status":"PROPOSED"}]}},
        "qc_history":[{"status":"OK","scope":{"approved_only":True},"records":[
          {"qc_id":"qc-A","value":"12.5","unit":"mg/dL","source_document_id":"doc-A",
           "approval_status":"APPROVED","comment":"합성"*6500}],"source_ids":["doc-A"]}],
        "cal_history":[{"status":"EMPTY","records":[],"scope":{"device_id":"device-A"}}],
        "tail":{"tool_result":"끝까지 보존","source_ids":["last-source"],"next_cursor":0}}
    req=ModelRequest(SYSTEM_POLICY,[{"role":"user","content":"이전 업무"},{"role":"assistant","content":"확인"},
      {"role":"user","content":"계속 조회"}],ev,["개인 합성 메모"*250],[],"synthetic-trace","test")
    req.payload_budgets={m:{"window":131072,"output":4000,"status":"PROPOSED"} for m in
      ["gemini-3.8-flash","gemini-3.6-flash","gemini-3.5-flash-lite","gemini-flash-lite-latest","claude-opus-5-5"]}
    return req

@pytest.fixture
def receiver(monkeypatch):
    from app.config import get_settings
    s=get_settings()
    monkeypatch.setattr(s,"test_ai_enabled",True)
    monkeypatch.setattr(s,"test_ai_gemini_api_key","synthetic-key")
    monkeypatch.setattr(test_ai,"_count",{"day":None})
    received=[]
    def handler(r):
        body=json.loads(r.content)
        received.append(body)
        return httpx.Response(200,content=b'data: {"choices":[{"delta":{"content":"OK"}}]}\n\ndata: [DONE]\n\n',
                              headers={"content-type":"text/event-stream"})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        monkeypatch.setattr(test_ai.httpx,"stream",client.stream)
        monkeypatch.setattr(test_ai.httpx,"post",client.post)
        yield received

def test_gemini_actual_http_body_preserves_full_evidence(receiver):
    req=request()
    res=test_ai.TestAIProvider("test_gemini").generate(req)
    assert res.status=="COMPLETED"
    assert len(receiver)==1
    msgs=receiver[0]["messages"]
    raw=msgs[-1]["content"].split("\n",1)[1].rsplit("\n\n질문:\n",1)[0]
    assert json.loads(raw)==req.evidence
    assert msgs[-1]["content"].endswith("\n\n질문:\n계속 조회")
    assert req.memories[0] in msgs[1]["content"]

def test_anthropic_contract_preserves_full_evidence():
    req=request()
    body=AnthropicProvider().build_payload(req)
    raw=body["messages"][-1]["content"][0]["text"].split("\n",1)[1]
    assert json.loads(raw)==req.evidence
    assert req.memories[0] in str(body["system"])


def test_payload_tamper_rebuild_then_exact_wire(receiver,monkeypatch):
    from app.providers import payload
    req=request()
    original=payload.gemini_messages
    calls=[]
    def corrupt_once(r,system):
        calls.append(1)
        if len(calls)==1:
            r.evidence["tail"].pop("source_ids")
        return original(r,system)
    monkeypatch.setattr(payload,"gemini_messages",corrupt_once)
    res=test_ai.TestAIProvider("test_gemini").generate(req)
    assert res.status=="COMPLETED" and len(receiver)==1 and len(calls)==2
    assert res.usage["payload_receipts"][0]["rebuild_attempts"]==1
    assert req.evidence["tail"]["source_ids"]==["last-source"]

@pytest.mark.parametrize("bad",["integrity","budget","unknown"])
def test_wire_guard_prevents_all_http(receiver,monkeypatch,bad):
    from app.providers import payload
    req=request()
    if bad=="integrity":
        orig=payload.gemini_messages
        def corrupt(r,system):
            r.evidence.pop("work_context")
            return orig(r,system)
        monkeypatch.setattr(payload,"gemini_messages",corrupt)
    elif bad=="budget":
        req.payload_budgets["gemini-3.8-flash"]["window"]=5000
    else:
        req.payload_budgets={}
    res=test_ai.TestAIProvider("test_gemini").generate(req)
    assert res.status=="ERROR" and res.error_code.startswith("CTX-PAYLOAD-")
    assert receiver==[] and res.usage["payload_receipts"]==[]

def test_anthropic_mock_receiver_exact_wire_and_budget():
    req=request()
    req.tools=[{"name":"get_qc_history","input_schema":{"type":"object"}}]
    wire,receipt=AnthropicProvider().build_wire(req)
    import hashlib
    received=[]
    def handler(r):
        received.append(r.content)
        return httpx.Response(200,json={"status":"synthetic"})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        client.post("https://mock.invalid/messages",content=wire)
    assert received==[wire] and receipt["sha256"]==hashlib.sha256(received[0]).hexdigest()
    assert json.loads(received[0])["tools"]==req.tools
    req.payload_budgets["claude-opus-5-5"]["window"]=1000
    from app.providers.payload import PayloadError
    with pytest.raises(PayloadError,match="CTX-PAYLOAD-BUDGET"):
        AnthropicProvider().build_wire(req)

def test_fallback_has_own_budget_and_no_unvalidated_send(receiver,monkeypatch):
    req=request()
    # Primary fails; fallback has smaller budget; no second HTTP call.
    calls=[]
    def handler(r):
        calls.append(json.loads(r.content))
        return httpx.Response(503,content=b"synthetic busy")
    clock=[0.0]
    monkeypatch.setattr(test_ai,"time",SimpleNamespace(monotonic=lambda:clock[0],sleep=lambda n:clock.__setitem__(0,clock[0]+n)))
    req.payload_budgets["gemini-3.6-flash"]["window"]=5000
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        monkeypatch.setattr(test_ai.httpx,"stream",client.stream)
        monkeypatch.setattr(test_ai.httpx,"post",client.post)
        res=test_ai.TestAIProvider("test_gemini").generate(req)
    assert res.error_code=="CTX-PAYLOAD-BUDGET"
    assert len(calls)==6 and all(b["model"]=="gemini-3.8-flash" for b in calls)
    assert len(res.usage["payload_receipts"])==len(calls)

from tests.test_h01_s014 import scenario

def test_real_api_wire_recovery_requeries_and_preserves_task(scenario,receiver,monkeypatch):
    import uuid
    from app.config import get_settings
    from app.harness import runtime,tools
    from app.providers.payload import PayloadError
    from app.db import SessionLocal
    from app.models import AgentRun
    d,staff,_=scenario
    monkeypatch.setattr(get_settings(),"test_ai_users",f"h01-staff-{d['suffix']}@demo.local")
    sid=staff.post("/api/sessions",json={}).json()["session_id"]
    actual=runtime.gateway.preflight
    calls=[]
    def first_failure(provider,req):
        calls.append(req)
        if len(calls)==1:
            raise PayloadError("CTX-PAYLOAD-INTEGRITY")
        return actual(provider,req)
    monkeypatch.setattr(runtime.gateway,"preflight",first_failure)
    old=tools.execute
    read=[]
    def track(ctx,name,args):
        read.append(name)
        return old(ctx,name,args)
    monkeypatch.setattr(tools,"execute",track)
    body={"session_id":sid,"text":d["common"]+" 장비 알려줘","provider":"test_gemini",
          "choice":{"customer_id":d["ref"]},"request_id":uuid.uuid4().hex}
    up=staff.post("/api/v1/agent/runs",json=body)
    assert up.status_code==202,up.text
    result=staff.get("/api/v1/agent/runs/"+up.json()["run_id"]).json()
    assert result["status"]=="COMPLETED",result
    assert len(calls)==2 and len(receiver)==1
    assert read.count("get_customer_profile")==2,read
    ev=json.loads(receiver[0]["messages"][-1]["content"].split("\n",1)[1].rsplit("\n\n질문:\n",1)[0])
    assert ev["context"]["customer_id"]==d["ref"]
    assert ev["work_context"]["pending"]["task"]["task_id"]
    assert ev["profile"]["records"] and ev["tool_result_refs"]
    with SessionLocal() as db:
        run=db.get(AgentRun,uuid.UUID(result["run_id"]))
        assert run.retrieval["context_window"]["wire_recovery_attempted"]
        assert len(run.retrieval["context_window"]["wire_attempts"])==1
