"""Native Gemini PLAN contract tests. NO external traffic; all HTTP is MockTransport."""
import asyncio
import hashlib
import json
import time
import uuid
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import select
from app.config import get_settings
from app.db import SessionLocal
from app.models import AgentRun, ToolCall, WorkJob
from app.providers import gateway, gemini_plan
from app.providers.base import ModelRequest
from tests.test_h01_s014 import scenario, block

MODEL="gemini-3.6-flash"

def req():
    return ModelRequest(system="synthetic system",messages=[{"role":"user","content":"합성 조회"}],
        evidence={"planner_contract":{"task":{"task_id":"synthetic-task","status":"PENDING"},
          "current_state":{"entities":{"customer_id":"syn-c","device_id":"syn-d"},
          "pending":{"master_changes":[{"status":"PROPOSED","request_id":"syn-m"}]}},
          "results":[{"ref":"call:1","result":{"records":[{"value":"12.5","unit":"mg/dL",
          "source_id":"syn-doc","approval_status":"APPROVED","note":"가"*13000}]},"tail":"보존"}]}},
        memories=["synthetic memory"],tools=[],trace_id="trace",policy_version="test",
        purpose="PLAN",planner_run_id="synthetic-run",deadline_monotonic=time.monotonic()+5,before_http=lambda:True)

def model_spec():
    return {"name":"models/"+MODEL,"version":"synthetic-1","inputTokenLimit":1048576,
            "outputTokenLimit":65536,"supportedGenerationMethods":["generateContent","countTokens"]}

def result(decision,finish="STOP"):
    return {"candidates":[{"finishReason":finish,"content":{"parts":[{"text":json.dumps(decision,ensure_ascii=False)}]}}],
            "usageMetadata":{"promptTokenCount":1234,"candidatesTokenCount":100,"thoughtsTokenCount":200,"totalTokenCount":1534}}

def respond(r,received,*,count=1234,decision=None):
    received.append((r.url.path,r.content))
    assert r.url.host=="generativelanguage.googleapis.com"
    assert r.headers["x-goog-api-key"]=="synthetic-key"
    assert not r.url.query
    if r.method=="GET":return httpx.Response(200,json=model_spec())
    if r.url.path.endswith(":countTokens"):return httpx.Response(200,json={"totalTokens":count})
    return httpx.Response(200,json=result(decision or {"action":"DONE","intent":"GENERAL","objective":"demo","answer":"합성"}))

def invoke(r,handler,authorize=lambda r:True):
    token=gemini_plan.trial_context.set(gemini_plan.Trial(r.planner_run_id,MODEL,"MOCK_HTTP","synthetic-key",authorize,httpx.MockTransport(handler)))
    try:return gateway.generate("test_gemini",r)
    finally:gemini_plan.trial_context.reset(token)

def test_exact_counted_and_generated_bytes():
    r=req();received=[]
    out=invoke(r,lambda q:respond(q,received))
    assert out.status=="COMPLETED" and out.is_demo and out.usage["transport"]=="MOCK_HTTP"
    assert len(received)==3
    counted=json.loads(received[1][1])["generateContentRequest"]
    assert counted.pop("model")=="models/"+MODEL
    assert gemini_plan.encode(counted)==received[2][1]
    body=json.loads(received[2][1])
    parts=body["contents"][-1]["parts"]
    assert json.loads(parts[1]["text"])==r.evidence and json.loads(parts[2]["text"])==r.memories
    assert parts[0]["text"]==r.messages[-1]["content"]
    assert out.usage["token_budget"]["counted_generation_sha256"]==hashlib.sha256(received[2][1]).hexdigest()
    assert "tools" not in body and "cachedContent" not in body

@pytest.mark.parametrize("kind,code,n",[
 ("no_permit","PLAN_TRIAL_NOT_AUTHORIZED",0),("unauthorized","PLAN_DATA_OR_FREE_TIER_UNVERIFIED",0),
 ("budget","PLAN_TOKEN_BUDGET",2),("metadata","PLAN_MODEL_SPEC_UNVERIFIED",1),
 ("token_missing","PLAN_TOKEN_COUNT_INVALID",2),("truncated","PLAN_GENERATION_INCOMPLETE",3),
 ("revoked","PLAN_EXECUTION_REVOKED",1),("mutated","PLAN_PAYLOAD_INTEGRITY",2)])
def test_fail_closed(kind,code,n):
    r=req();received=[]
    def handler(q):
        if kind=="metadata" and q.method=="GET":
            received.append(q.url.path);return httpx.Response(200,json={})
        if kind=="token_missing" and q.url.path.endswith(":countTokens"):
            received.append(q.url.path);return httpx.Response(200,json={"totalTokens":True})
        if kind=="truncated" and q.url.path.endswith(":generateContent"):
            received.append(q.url.path);return httpx.Response(200,json=result({},finish="MAX_TOKENS"))
        if kind=="mutated" and q.url.path.endswith(":countTokens"):
            r.evidence["changed"]=True
        return respond(q,received,count=999999 if kind=="budget" else 1234)
    if kind=="revoked":r.before_http=lambda:not received
    if kind=="no_permit":out=gateway.generate("test_gemini",r)
    else:out=invoke(r,handler,authorize=lambda r:kind!="unauthorized")
    assert out.status=="ERROR" and out.error_code==code,out
    assert len(received)==n

def test_total_timeout_no_retry():
    r=req();r.deadline_monotonic=time.monotonic()+0.15;received=[]
    async def handler(q):
        received.append(q.url.path)
        await asyncio.sleep(1)
        raise AssertionError("late response should be cancelled locally")
    start=time.monotonic()
    out=invoke(r,handler)
    assert out.error_code=="PLAN_TIMEOUT_REMOTE_UNKNOWN",out
    assert len(received)==1 and time.monotonic()-start<0.8
    assert out.usage["remote_cancel_guaranteed"] is False

def test_wire_tamper_stops_before_http(monkeypatch):
    r=req();orig=gemini_plan._body
    def bad(r,m):
        b=orig(r,m);b["contents"][-1]["parts"].pop();return b
    monkeypatch.setattr(gemini_plan,"_body",bad)
    received=[];out=invoke(r,lambda q:respond(q,received))
    assert out.error_code=="PLAN_PAYLOAD_INTEGRITY" and not received

def setup_mock(monkeypatch,d,handler):
    settings=get_settings()
    monkeypatch.setattr(settings,"llm_planner_gemini_enabled",True)
    monkeypatch.setattr(settings,"test_ai_enabled",True)
    monkeypatch.setattr(settings,"test_ai_gemini_api_key","synthetic-legacy-not-used")
    monkeypatch.setattr(settings,"test_ai_users",f"h01-staff-{d['suffix']}@demo.local")
    trials={}
    def permit(req):
        if req.planner_run_id not in trials:
            trials[req.planner_run_id]=gemini_plan.Trial(req.planner_run_id,MODEL,"MOCK_HTTP","synthetic-key",lambda r:True,httpx.MockTransport(handler))
        return trials[req.planner_run_id]
    monkeypatch.setattr(gemini_plan,"trial_for",permit)

def api_send(staff,text,sid=None):
    sid=sid or staff.post("/api/sessions",json={}).json()["session_id"]
    r=staff.post("/api/v1/agent/runs",json={"session_id":sid,"text":text,"provider":"test_gemini","request_id":uuid.uuid4().hex})
    assert r.status_code==202,r.text
    return staff.get("/api/v1/agent/runs/"+r.json()["run_id"]).json()

def call(tool,args):return {"action":"CALL","intent":"READ","objective":"합성 비교 조회","calls":[{"tool":tool,"args":args}]}

def test_api_native_model_decisions_drive_real_sql(scenario,monkeypatch):
    d,staff,_=scenario;received=[];rounds=[]
    def handler(q):
        decision=None
        if q.url.path.endswith(":generateContent"):
            body=json.loads(q.content)
            pc=json.loads(body["contents"][-1]["parts"][1]["text"])["planner_contract"]
            rounds.append(pc)
            if len(rounds)==1:
                assert pc["results"]==[]
                decision=call("list_devices",{"customer_id":d["ref"]})
            elif len(rounds)==2:
                row=next(r for r in pc["results"][-1]["result"]["records"] if r["model"]=="3100")
                decision=call("search_devices_org",{"models":[row["model"]],"exclude_customer_id":d["ref"],"limit":3})
            else:
                refs=[x["ref"] for x in pc["results"]]
                decision={"action":"DONE","intent":"READ","objective":"합성 비교 조회","answer_refs":refs,"result_ref":refs[-1]}
        return respond(q,received,decision=decision)
    setup_mock(monkeypatch,d,handler)
    r=api_send(staff,"비교 거래처 3곳을 조회해줘")
    assert r["status"]=="COMPLETED",r
    b=block(r);out=b["evidence"]["llm_plan"]
    assert out["mode"]=="MOCK_HTTP" and out["status"]=="PARTIAL" and out["returned_count"]==2
    assert len(received)==9 and len(rounds)==3 and out["calls_executed"]==2
    assert b["planner_transport"]=="MOCK_HTTP" and b["is_demo"]
    assert {x["customer_id"] for x in out["results"][-1]["result"]["records"]}=={d["other"],d["older"]}
    with SessionLocal() as db:
        rid=uuid.UUID(r["run_id"])
        logs=list(db.scalars(select(ToolCall).where(ToolCall.run_id==rid).order_by(ToolCall.call_id)))
        assert [x.tool for x in logs]==["list_devices","search_devices_org"]
        j=db.scalar(select(WorkJob).where(WorkJob.ref_id==rid))
        assert j.checkpoint["planner_external_started"]["run_id"]==str(rid)

def test_api_no_permit_never_falls_back(scenario,monkeypatch):
    d,staff,_=scenario
    settings=get_settings()
    monkeypatch.setattr(settings,"llm_planner_gemini_enabled",True)
    monkeypatch.setattr(settings,"test_ai_enabled",True)
    monkeypatch.setattr(settings,"test_ai_gemini_api_key","synthetic-no-external")
    monkeypatch.setattr(settings,"test_ai_users",f"h01-staff-{d['suffix']}@demo.local")
    def no(*a,**k):raise AssertionError("HTTP forbidden")
    monkeypatch.setattr(httpx,"AsyncClient",no)
    # TestClient uses synchronous httpx.Client, not AsyncClient.
    r=api_send(staff,"합성 자료를 조회해줘")
    assert r["status"]=="FAILED",r
    assert block(r)["evidence"]["llm_plan"]["reason"]=="PLAN_TRIAL_NOT_AUTHORIZED"
    with SessionLocal() as db:
        j=db.scalar(select(WorkJob).where(WorkJob.ref_id==uuid.UUID(r["run_id"])))
        assert j.status=="QUARANTINED"


def test_live_gate_requires_fresh_key_bound_free_proof(monkeypatch):
    from datetime import datetime,timezone,timedelta
    r=req();key="synthetic-never-send"
    digest=hashlib.sha256(key.encode()).hexdigest()
    base=dict(model=MODEL,key_sha256=digest,project_number="12345",tier="FREE",billing_enabled=False,
              verified_at=datetime.now(timezone.utc).isoformat(),evidence_source="AI_STUDIO_AND_CLOUD_BILLING_MANUAL_REVIEW",
              evidence_ref="synthetic-review")
    assert gemini_plan.FreeTierProof(**base).valid(key,MODEL)
    for updates in ({"billing_enabled":True},{"tier":"PAID"},{"key_sha256":"wrong"},
                    {"verified_at":(datetime.now(timezone.utc)-timedelta(hours=1)).isoformat()},
                    {"model":"gemini-flash-lite-latest"},{"evidence_ref":""}):
        assert not gemini_plan.FreeTierProof(**(base|updates)).valid(key,MODEL)
    def no(*a,**k):raise AssertionError("network not allowed")
    monkeypatch.setattr(httpx,"AsyncClient",no)
    for proof in (None,gemini_plan.FreeTierProof(**(base|{"billing_enabled":True}))):
        token=gemini_plan.trial_context.set(gemini_plan.Trial(r.planner_run_id,MODEL,"LIVE_FREE_TRIAL",key,lambda r:True,free_proof=proof))
        try:out=gateway.generate("test_gemini",r)
        finally:gemini_plan.trial_context.reset(token)
        assert out.error_code=="PLAN_FREE_TIER_PROOF_REQUIRED"

def test_runtime_timeout_stops_tools_and_later_requests(scenario,monkeypatch):
    from app.harness import llm_planner
    d,staff,_=scenario;received=[]
    monkeypatch.setattr(llm_planner,"TRIAL_SECONDS",0.9)
    async def handler(q):
        if q.url.path.endswith(":generateContent"):
            received.append((q.url.path,q.content))
            await asyncio.sleep(2)
            return httpx.Response(200,json=result(call("list_devices",{"customer_id":d["ref"]})))
        return respond(q,received)
    setup_mock(monkeypatch,d,handler)
    r=api_send(staff,"합성 자료를 조회해줘")
    assert r["status"]=="FAILED",r
    out=block(r)["evidence"]["llm_plan"]
    assert out["reason"] in ("TIME_BUDGET","PLAN_TIMEOUT_REMOTE_UNKNOWN") and out["calls_executed"]==0,out
    assert len(received)==3 and len(out["model_receipts"])==1
    with SessionLocal() as db:
        rid=uuid.UUID(r["run_id"])
        assert not list(db.scalars(select(ToolCall).where(ToolCall.run_id==rid)))
        j=db.scalar(select(WorkJob).where(WorkJob.ref_id==rid))
        assert j.status=="QUARANTINED" and j.checkpoint["planner_external_progress"]["model_receipts"]

def test_crash_after_http_before_final_commit_never_replays(scenario,monkeypatch):
    from app import jobs
    from app.models import Message
    from datetime import datetime,timezone,timedelta
    from sqlalchemy import update
    d,staff,_=scenario;received=[]
    def handler(q):
        decision=None
        if q.url.path.endswith(":generateContent"):
            pc=json.loads(json.loads(q.content)["contents"][-1]["parts"][1]["text"])["planner_contract"]
            if not pc["results"]:decision=call("list_devices",{"customer_id":d["ref"]})
            else:
                ref=pc["results"][-1]["ref"]
                decision={"action":"DONE","intent":"READ","objective":"조회","answer_refs":[ref],"result_ref":ref}
        return respond(q,received,decision=decision)
    setup_mock(monkeypatch,d,handler)
    jobs.inject_fault("before_final_commit")
    try:r=api_send(staff,"합성 자료를 조회해줘")
    finally:jobs.clear_faults()
    rid=uuid.UUID(r["run_id"])
    assert r["status"] not in ("COMPLETED","FAILED") and len(received)==6,r
    with SessionLocal() as db:
        j=db.scalar(select(WorkJob).where(WorkJob.ref_id==rid))
        assert j.status=="RUNNING" and j.checkpoint["planner_external_started"]
        assert len(j.checkpoint["planner_external_progress"]["results"])==1
        jid=j.job_id
        db.execute(update(WorkJob).where(WorkJob.job_id==jid).values(lease_until=datetime.now(timezone.utc)-timedelta(seconds=1)))
        db.commit()
    assert jobs.claim_and_process(jid)=="QUARANTINED"
    assert len(received)==6
    with SessionLocal() as db:
        run=db.get(AgentRun,rid);j=db.get(WorkJob,jid)
        assert run.status=="FAILED" and run.error_code=="PLAN_REPLAY_BLOCKED"
        assert run.retrieval["planner_recovery"]["progress_sha256"]==j.checkpoint["planner_external_progress_sha256"]
        assert j.attempts==2
        assert len(list(db.scalars(select(Message).where(Message.run_id==rid,Message.role=="assistant"))))==1
        assert len(list(db.scalars(select(ToolCall).where(ToolCall.run_id==rid))))==1

def test_legacy_answer_blocked_while_planner_trial_enabled(monkeypatch):
    settings=get_settings();monkeypatch.setattr(settings,"llm_planner_gemini_enabled",True)
    r=req();r.purpose="ANSWER"
    out=gateway.generate("test_gemini",r)
    assert out.error_code=="PLAN_TRIAL_ANSWER_DISABLED"
