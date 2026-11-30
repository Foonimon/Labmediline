"""T01 provider-native tool calling, synthetic DB and Mock HTTP only."""
import asyncio
import hashlib
import json
import time
import uuid
from copy import deepcopy
from datetime import datetime, timezone, timedelta

import httpx
import pytest
from sqlalchemy import select, update
from app import jobs
from app.config import get_settings
from app.db import SessionLocal
from app.models import AgentRun, ToolCall, WorkJob, User, UserCustomerScope, TeamEvent
from app.harness import llm_planner, tools
from app.providers import gemini_plan, gemini_native as native, gateway
from tests.test_h01_s014 import scenario, block
from tests.test_gemini_plan import req, model_spec, result, invoke, setup_mock, api_send, MODEL

def content(*calls):
    parts=[]
    for i,(name,args,ident) in enumerate(calls):
        f={"name":name,"args":args}
        if ident is not None:f["id"]=ident
        p={"functionCall":f}
        if i==0:p["thoughtSignature"]="c3ludGhldGljLXNpZ25hdHVyZQ=="
        parts.append(p)
    return {"role":"model","parts":parts}

def native_result(c):
    return {"candidates":[{"finishReason":"STOP","content":c}],
            "responseId":"synthetic-response","modelVersion":"synthetic-version",
            "usageMetadata":{"promptTokenCount":1200,"candidatesTokenCount":100,"thoughtsTokenCount":100,"totalTokenCount":1400}}

def completion(refs):
    return {"role":"model","parts":[{"text":json.dumps({"action":"DONE","intent":"READ","objective":"synthetic",
                "answer_refs":refs,"result_ref":refs[-1]})}]}

def mock_response(q,received,decide):
    received.append((q.url.path,q.content))
    assert q.url.host=="generativelanguage.googleapis.com" and not q.url.query
    assert q.headers["x-goog-api-key"]=="synthetic-key"
    if q.method=="GET":return httpx.Response(200,json=model_spec())
    if q.url.path.endswith(":countTokens"):return httpx.Response(200,json={"totalTokens":1200})
    return httpx.Response(200,json=native_result(decide(json.loads(q.content))))

def native_req():
    r=req();r.plan_protocol=native.NATIVE_PROTOCOL;r.tools=tools.tool_schemas()
    return r

def enable(monkeypatch,d,handler):
    setup_mock(monkeypatch,d,handler)
    monkeypatch.setattr(get_settings(),"llm_planner_native_enabled",True)

def outcome(r):return block(r)["evidence"]["llm_plan"]

def read_logs(r):
    with SessionLocal() as db:
        rid=uuid.UUID(r["run_id"])
        j=db.scalar(select(WorkJob).where(WorkJob.ref_id==rid))
        p=deepcopy(j.checkpoint["planner_external_progress"])
        log=[(x.tool,x.status,x.call_id) for x in db.scalars(select(ToolCall).where(ToolCall.run_id==rid).order_by(ToolCall.call_id))]
        assert j.checkpoint["planner_external_progress_sha256"]==llm_planner.context.digest(p)
        return p,log

def test_t01_01_declarations_and_function_call():
    r=native_req();received=[]
    model=content(("list_devices",{"customer_id":"synthetic"},"fc-1"))
    o=invoke(r,lambda q:mock_response(q,received,lambda _:model))
    assert o.status=="COMPLETED" and o.is_demo and o.usage["transport"]=="MOCK_HTTP",o
    assert o.native_content==model and o.native_calls==[{"name":"list_devices","args":{"customer_id":"synthetic"},"provider_id":"fc-1","part_index":0}]
    assert o.usage["native_response"]["response_id"]=="synthetic-response"
    body=json.loads(received[2][1])
    assert body["tools"]==[{"functionDeclarations":native.declarations(tools.tool_schemas())}]
    assert len(body["tools"][0]["functionDeclarations"])==len(tools.REGISTRY)==len(native.ALLOWED)==22  # A33 업무 초안 2종 + C03/C04 CBR 읽기 2종 + C16 방문 준비 1종
    assert body["toolConfig"]=={"functionCallingConfig":{"mode":"AUTO"}} and body["store"] is False
    assert "responseMimeType" not in body["generationConfig"]
    assert o.usage["native_response"]["content_sha256"]==hashlib.sha256(gemini_plan.encode(model)).hexdigest()

def test_t01_02_03_sql_and_sequential(scenario,monkeypatch):
    d,staff,_=scenario;received=[];bodies=[]
    first=content(("list_devices",{"customer_id":d["ref"]},"first"))
    second=None
    def decide(b):
        nonlocal second
        bodies.append(b)
        if len(bodies)==1:return first
        assert b["contents"][:len(bodies[0]["contents"])]==bodies[0]["contents"]
        if len(bodies)==2:
            assert b["contents"][-2]==first
            f=b["contents"][-1]["parts"][0]["functionResponse"]
            assert f["name"]=="list_devices" and f["id"]=="first"
            rows=f["response"]["result"]["records"]
            row=next(x for x in rows if x["model"]=="3100")
            second=content(("search_devices_org",{"models":[row["model"]],"exclude_customer_id":d["ref"],"limit":3},"second"))
            return second
        assert b["contents"][-2]==second
        parts=[x["parts"][0]["functionResponse"] for x in b["contents"] if x["role"]=="user" and "functionResponse" in x["parts"][0]]
        assert [p["id"] for p in parts]==["first","second"]
        assert {x["customer_id"] for x in parts[-1]["response"]["result"]["records"]}=={d["other"],d["older"]}
        return completion([p["response"]["ref"] for p in parts])
    enable(monkeypatch,d,lambda q:mock_response(q,received,decide))
    r=api_send(staff,"합성 비교 거래처 3곳 조회해줘")
    assert r["status"]=="COMPLETED",r
    o=outcome(r);assert o["plan_protocol"]==native.NATIVE_PROTOCOL and o["mode"]=="MOCK_HTTP" and o["status"]=="PARTIAL",o
    assert len(received)==9 and o["calls_executed"]==2
    assert block(r)["planner_protocol"]==native.NATIVE_PROTOCOL
    p,logs=read_logs(r)
    assert [x[0] for x in logs]==["list_devices","search_devices_org"]
    assert p["native_turns"][-2]==second
    assert [x["state"] for a in p["native_call_audit"] for x in a["calls"]]==["EXECUTED","EXECUTED"]
    assert [x["native_call"]["provider_id"] for x in o["results"]]==["first","second"]
    for i in (0,3,6):
        counted=json.loads(received[i+1][1])["generateContentRequest"];assert counted.pop("model")=="models/"+MODEL
        assert gemini_plan.encode(counted)==received[i+2][1]

@pytest.mark.parametrize("ids",[("a","b"),(None,None)])
def test_t01_04_multiple_calls_order_and_ids(scenario,monkeypatch,ids):
    d,staff,_=scenario;received=[];rounds=[]
    first=content(("list_devices",{"customer_id":d["ref"]},ids[0]),("list_devices",{"customer_id":d["other"]},ids[1]))
    def decide(b):
        rounds.append(b)
        if len(rounds)==1:return first
        assert b["contents"][-2]==first
        fs=[x["functionResponse"] for x in b["contents"][-1]["parts"]]
        assert [x.get("id") for x in fs]==list(ids)
        assert [x["name"] for x in fs]==["list_devices","list_devices"]
        assert [x["response"]["result"]["scope"]["customer_id"] for x in fs]==[d["ref"],d["other"]]
        return completion([x["response"]["ref"] for x in fs])
    enable(monkeypatch,d,lambda q:mock_response(q,received,decide))
    r=api_send(staff,"합성 장비를 비교 조회")
    assert r["status"]=="COMPLETED",r
    o=outcome(r);assert o["calls_executed"]==2 and len(received)==6
    assert [x["native_call"]["part_index"] for x in o["results"]]==[0,1]
    p,logs=read_logs(r);assert len(logs)==2 and len(p["native_turns"])==2

@pytest.mark.parametrize("name,args,reason",[
 ("not_registered",{},"UNKNOWN_TOOL"),
 ("list_devices",{"customer_id":"not-a-uuid"},"INVALID_ARGUMENT"),
 ("list_devices",{"customer_id":"forbidden"},"CUSTOMER_SCOPE_DENIED"),
 ("list_devices",{"customer_id":"ref","approval_token":"fake"},"UNKNOWN_ARGUMENT"),
 ("execute_sql",{"sql":"SELECT 1"},"UNKNOWN_TOOL"),
 ("apply_schedule",{"approved":True},"UNKNOWN_TOOL"),
 ("propose_schedule",{"operation":"UPDATE","event_id":"bad","approval_token":"fake"},"UNKNOWN_ARGUMENT"),
])
def test_t01_05_06_07_block_invalid_calls(scenario,monkeypatch,name,args,reason):
    d,staff,_=scenario;received=[]
    a={k:d[v] if v in ("forbidden","ref") else v for k,v in args.items()}
    enable(monkeypatch,d,lambda q:mock_response(q,received,lambda _:content((name,a,"bad"))))
    r=api_send(staff,"합성 업무 실행")
    assert r["status"]=="FAILED",r
    o=outcome(r);assert o["reason"]==reason and o["calls_executed"]==0,o
    assert len(received)==3
    p,logs=read_logs(r);assert not logs and p["model_receipts"]
    if name in native.ALLOWED:assert p["native_call_audit"][0]["calls"][0]["state"]=="REJECTED"

@pytest.mark.parametrize("same_id",[True,False])
def test_t01_08_duplicate_call_or_provider_id(scenario,monkeypatch,same_id):
    d,staff,_=scenario;received=[];rounds=[]
    def decide(b):
        rounds.append(b)
        return content(("list_devices",{"customer_id":d["ref"]},"repeat" if same_id or len(rounds)==1 else "new"))
    enable(monkeypatch,d,lambda q:mock_response(q,received,decide))
    r=api_send(staff,"합성 조회")
    o=outcome(r);assert r["status"]=="FAILED" and o["reason"]==("NATIVE_DUPLICATE_ID" if same_id else "DUPLICATE_CALL"),o
    assert len(read_logs(r)[1])==1 and len(received)==6

def test_t01_08_recovery_never_replays(scenario,monkeypatch):
    d,staff,_=scenario;received=[]
    def decide(b):
        if "functionResponse" not in b["contents"][-1]["parts"][0]:
            return content(("list_devices",{"customer_id":d["ref"]},"once"))
        return completion([b["contents"][-1]["parts"][0]["functionResponse"]["response"]["ref"]])
    enable(monkeypatch,d,lambda q:mock_response(q,received,decide))
    jobs.inject_fault("before_final_commit")
    try:r=api_send(staff,"합성 조회")
    finally:jobs.clear_faults()
    assert r["status"] not in ("COMPLETED","FAILED") and len(received)==6,r
    rid=uuid.UUID(r["run_id"])
    with SessionLocal() as db:
        j=db.scalar(select(WorkJob).where(WorkJob.ref_id==rid));jid=j.job_id
        assert j.checkpoint["planner_external_progress"]["native_turns"]
        db.execute(update(WorkJob).where(WorkJob.job_id==jid).values(lease_until=datetime.now(timezone.utc)-timedelta(seconds=1)));db.commit()
    assert jobs.claim_and_process(jid)=="QUARANTINED"
    assert len(received)==6
    with SessionLocal() as db:
        assert db.get(AgentRun,rid).error_code=="PLAN_REPLAY_BLOCKED"
        assert len(list(db.scalars(select(ToolCall).where(ToolCall.run_id==rid))))==1

def test_t01_09_native_timeout(scenario,monkeypatch):
    d,staff,_=scenario;received=[]
    monkeypatch.setattr(llm_planner,"TRIAL_SECONDS",0.9)
    async def handler(q):
        if q.url.path.endswith(":generateContent"):
            received.append((q.url.path,q.content));await asyncio.sleep(2)
            return httpx.Response(200,json=native_result(content(("list_devices",{"customer_id":d["ref"]},"late"))))
        return mock_response(q,received,lambda _:None)
    enable(monkeypatch,d,handler)
    r=api_send(staff,"합성 조회")
    o=outcome(r);assert r["status"]=="FAILED" and o["reason"] in ("TIME_BUDGET","PLAN_TIMEOUT_REMOTE_UNKNOWN") and o["calls_executed"]==0,o
    assert len(received)==3 and not read_logs(r)[1]

def test_t01_09_scope_revoked_after_model(scenario,monkeypatch):
    d,staff,_=scenario;received=[]
    def decide(b):
        with SessionLocal() as db:
            user=db.scalar(select(User).where(User.email==f"h01-staff-{d['suffix']}@demo.local"))
            user.active=False;db.commit()
        return content(("list_devices",{"customer_id":d["ref"]},"revoked"))
    enable(monkeypatch,d,lambda q:mock_response(q,received,decide))
    # User's GET after revocation is correctly denied, so check persisted job directly.
    sid=staff.post("/api/sessions",json={}).json()["session_id"]
    r=staff.post("/api/v1/agent/runs",json={"session_id":sid,"text":"합성 조회","provider":"test_gemini","request_id":uuid.uuid4().hex})
    assert r.status_code==202,r.text
    rid=uuid.UUID(r.json()["run_id"])
    with SessionLocal() as db:
        run=db.get(AgentRun,rid);j=db.scalar(select(WorkJob).where(WorkJob.ref_id==rid))
        assert run.status=="FAILED" and j.status=="QUARANTINED"
        assert not list(db.scalars(select(ToolCall).where(ToolCall.run_id==rid)))
    assert len(received)==3

@pytest.mark.parametrize("what",["schema","signature","response","base"])
def test_t01_10_wire_integrity(what,monkeypatch):
    r=native_req();received=[]
    c=content(("list_devices",{"customer_id":"synthetic"},"id"))
    row={"ref":"call:1","result":{"status":"OK","records":[],"total_count":0}}
    r.native_turns=[c,{"role":"user","parts":[native.response_part(native.calls(c)[0],row)]}]
    orig=gemini_plan._body
    def bad(req,m):
        b=orig(req,m)
        if what=="schema":b["tools"][0]["functionDeclarations"][0]["description"]="tampered"
        elif what=="signature":b["contents"][-2]["parts"][0]["thoughtSignature"]="tampered"
        elif what=="response":b["contents"][-1]["parts"][0]["functionResponse"]["response"]["result"]["total_count"]=1
        else:b["contents"][0]["parts"][0]["text"]="tampered"
        return b
    monkeypatch.setattr(gemini_plan,"_body",bad)
    o=invoke(r,lambda q:mock_response(q,received,lambda _:completion(["call:1"])))
    assert o.error_code=="PLAN_PAYLOAD_INTEGRITY" and not received,o

def test_t01_10_mutation_after_count_blocks_generation():
    r=native_req();received=[]
    def handler(q):
        response=mock_response(q,received,lambda _:content(("list_devices",{},"x")))
        if q.url.path.endswith(":countTokens"):r.evidence["tampered"]=True
        return response
    o=invoke(r,handler)
    assert o.error_code=="PLAN_PAYLOAD_INTEGRITY" and len(received)==2

def test_t01_11_native_rejects_json_call(scenario,monkeypatch):
    d,staff,_=scenario;received=[]
    c={"role":"model","parts":[{"text":json.dumps({"action":"CALL","intent":"READ","objective":"synthetic","calls":[{"tool":"list_devices","args":{"customer_id":d["ref"]}}]})}]}
    enable(monkeypatch,d,lambda q:mock_response(q,received,lambda _:c))
    r=api_send(staff,"합성 조회")
    assert r["status"]=="FAILED" and outcome(r)["reason"]=="NATIVE_JSON_CALL_DENIED"
    assert not read_logs(r)[1]

def test_t01_11_legacy_json_still_separate():
    r=req();received=[]
    def handler(q):
        received.append(q.url.path)
        if q.method=="GET":return httpx.Response(200,json=model_spec())
        if q.url.path.endswith(":countTokens"):return httpx.Response(200,json={"totalTokens":1200})
        b=json.loads(q.content);assert "tools" not in b and "toolConfig" not in b
        return httpx.Response(200,json=result({"action":"DONE","intent":"GENERAL","objective":"synthetic","answer":"합성"}))
    o=invoke(r,handler)
    assert o.status=="COMPLETED" and o.usage["plan_protocol"]==native.JSON_PROTOCOL and not o.native_calls and o.native_content is None

def test_native_live_is_explicitly_blocked(monkeypatch):
    r=native_req()
    def no(*a,**k):raise AssertionError("network forbidden")
    monkeypatch.setattr(httpx,"AsyncClient",no)
    t=gemini_plan.Trial(r.planner_run_id,MODEL,"LIVE_FREE_TRIAL","synthetic",lambda _:True)
    monkeypatch.setattr(gemini_plan,"trial_for",lambda _:t)
    o=gateway.generate("test_gemini",r)
    assert o.error_code=="NATIVE_LIVE_BLOCKED" and not o.usage["http_receipts"]


@pytest.mark.parametrize("variant,reason",[
 ("missing_signature","NATIVE_SIGNATURE_MISSING"),
 ("duplicate_id","NATIVE_DUPLICATE_ID"),
 ("too_many","NATIVE_CALL_BUDGET"),
 ("invalid_args","NATIVE_CALL_INVALID"),
])
def test_native_invalid_envelopes_fail_closed(variant,reason):
    r=native_req();received=[]
    c=content(("list_devices",{},"id"),("get_org_summary",{},"other"))
    if variant=="missing_signature":c["parts"][0].pop("thoughtSignature")
    if variant=="duplicate_id":c["parts"][1]["functionCall"]["id"]="id"
    if variant=="too_many":c["parts"].append({"functionCall":{"name":"get_schedule","args":{},"id":"third"}})
    if variant=="invalid_args":c["parts"][0]["functionCall"]["args"]=[]
    o=invoke(r,lambda q:mock_response(q,received,lambda _:c))
    assert o.error_code==reason and not o.native_calls and len(received)==3

def test_t01_07_native_proposal_does_not_write(scenario,monkeypatch):
    from app.harness.practical import today
    d,staff,_=scenario;received=[]
    def decide(b):
        if "functionResponse" not in b["contents"][-1]["parts"][0]:
            return content(("propose_schedule",{"operation":"CREATE","title":"합성 연락","kind":"CONTACT",
                        "start_date":(today()+timedelta(days=3)).isoformat(),"start_time":"12:00"},"proposal"))
        f=b["contents"][-1]["parts"][0]["functionResponse"]
        assert f["response"]["result"]["records"][0]["approval_status"]=="PENDING_USER"
        assert not f["response"]["result"]["records"][0]["auto_applied"]
        return completion([f["response"]["ref"]])
    enable(monkeypatch,d,lambda q:mock_response(q,received,decide))
    r=api_send(staff,"합성 연락 일정 등록 제안")
    assert r["status"]=="NEEDS_INPUT" and outcome(r)["reason"]=="AWAITING_USER_APPROVAL",r
    with SessionLocal() as db:
        run=db.get(AgentRun,uuid.UUID(r["run_id"]))
        assert not list(db.scalars(select(TeamEvent).where(TeamEvent.org_id==run.org_id)))
    assert len(received)==6

def test_t01_09_scope_revoke_between_parallel_tools(scenario,monkeypatch):
    from sqlalchemy import delete
    d,staff,_=scenario;received=[]
    original=tools.execute
    def revoke_after_first(ctx,name,args):
        out=original(ctx,name,args)
        with SessionLocal() as db:
            db.execute(delete(UserCustomerScope).where(UserCustomerScope.user_id==ctx.user.user_id,
                       UserCustomerScope.customer_id==uuid.UUID(d["other"])))
            db.commit()
        return out
    monkeypatch.setattr(tools,"execute",revoke_after_first)
    enable(monkeypatch,d,lambda q:mock_response(q,received,lambda _:content(
        ("list_devices",{"customer_id":d["ref"]},"a"),("list_devices",{"customer_id":d["other"]},"b"))))
    r=api_send(staff,"합성 장비 비교")
    o=outcome(r);assert r["status"]=="FAILED" and o["reason"]=="SCOPE_CHANGED",o
    assert o["results"]==[] and o["native_call_audit"]==[] and len(received)==3
    p,logs=read_logs(r)
    assert not logs
    assert [c["state"] for c in p["native_call_audit"][0]["calls"]]==["EXECUTION_DISCARDED","NOT_EXECUTED"]

def test_t01_09_failed_tool_persisted_no_followup(scenario,monkeypatch):
    d,staff,_=scenario;received=[]
    def failed(ctx,name,args):
        return {"status":"ERROR","error":"synthetic_failure","records":[],"total_count":0}
    monkeypatch.setattr(tools,"execute",failed)
    enable(monkeypatch,d,lambda q:mock_response(q,received,lambda _:content(
        ("list_devices",{"customer_id":d["ref"]},"a"),("list_devices",{"customer_id":d["other"]},"b"))))
    r=api_send(staff,"합성 비교")
    o=outcome(r);assert r["status"]=="FAILED" and o["reason"]=="TOOL_EXECUTION_FAILED",o
    p,logs=read_logs(r)
    assert len(logs)==1 and logs[0][1]=="ERROR" and len(received)==3
    states=p["native_call_audit"][0]["calls"]
    assert states[0]["state"]=="EXECUTED" and states[0]["error"]=="synthetic_failure"
    assert states[1]["state"]=="NOT_EXECUTED"

def test_t01_10_token_budget_includes_native_transcript():
    r=native_req();received=[]
    def handler(q):
        received.append(q.url.path)
        if q.method=="GET":return httpx.Response(200,json=model_spec())
        assert q.url.path.endswith(":countTokens")
        body=json.loads(q.content)["generateContentRequest"]
        assert body["tools"] and body["contents"][-1]["parts"][0]["functionResponse"]["response"]["ref"]=="call:1"
        return httpx.Response(200,json={"totalTokens":999999})
    c=content(("get_org_summary",{},"id"))
    r.native_turns=[c,{"role":"user","parts":[native.response_part(native.calls(c)[0],{"ref":"call:1","result":{"status":"OK","records":[],"total_count":0}})]}]
    o=invoke(r,handler)
    assert o.error_code=="PLAN_TOKEN_BUDGET" and len(received)==2
