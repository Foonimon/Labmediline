"""S-014 regression: real API, PostgreSQL, fixture provider, invented customers.
Run only via the isolated QA runner (no production data or external calls).
"""
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.config import get_settings
from app.db import SessionLocal
from app.main import app
from app.models import Agent, Customer, CustomerAlias, Device, EquipmentModel, HarnessVersion, Org, User, UserCustomerScope, SessionWorkRecord
from app.harness import versions
from app.ingest.extract import norm_key
from app.security import hash_password

PW = "H01-synthetic-only!"

@pytest.fixture
def scenario():
    settings = get_settings()
    assert settings.model_provider == "fixture" and not settings.test_ai_enabled and not settings.allow_paid_api
    assert settings.db_url().endswith(("@127.0.0.1:55439/labmediline_qa_f09", "@127.0.0.1:55439/labmediline_qa_full", "@127.0.0.1:55439/labmediline_qa_full2", "@127.0.0.1:55439/labmediline_qa_full3", "@127.0.0.1:55439/labmediline_qa_full4", "@127.0.0.1:55439/labmediline_qa_full5", "@127.0.0.1:55439/labmediline_qa_full6", "@127.0.0.1:55439/labmediline_qa_full7", "@127.0.0.1:55439/labmediline_qa_full8", "@127.0.0.1:55439/labmediline_qa_full9", "@127.0.0.1:55439/labmediline_qa_full10", "@127.0.0.1:55439/labmediline_qa_full11", "@127.0.0.1:55439/labmediline_qa_full12"))
    suffix = uuid.uuid4().hex[:8]
    with SessionLocal() as db:
        org = Org(name="S-014 synthetic " + suffix)
        db.add(org); db.flush()
        v = "h01-" + suffix
        db.add(HarnessVersion(org_id=org.org_id, version=v, config=dict(versions.DEFAULT_CONFIG), status="ACTIVE"))
        users = {}
        for role in ("ADMIN", "STAFF"):
            u=User(org_id=org.org_id, email=f"h01-{role.lower()}-{suffix}@demo.local", name="Synthetic " + role, role=role,password_hash=hash_password(PW))
            db.add(u); db.flush()
            db.add(Agent(org_id=org.org_id,user_id=u.user_id,policy_version=v))
            users[role]=u.email
        models={}
        for name,aliases in (("3100",[]),("AU480",["AU-480"]),("AU4800",[]),("AFIAS-6",[])):
            m=EquipmentModel(org_id=org.org_id,standard_name=name,manufacturer="Synthetic",synonyms=aliases)
            db.add(m); db.flush(); models[name]=m.model_id
        def cust(name,region="합성지역",alias=None):
            c=Customer(org_id=org.org_id,canonical_name=name,region=region);db.add(c);db.flush()
            for a in set([name,alias or name]):
                db.add(CustomerAlias(org_id=org.org_id,customer_id=c.customer_id,alias=a,normalized=norm_key(a)))
            return c.customer_id
        serial=0
        def dev(cid,model,status="ACTIVE",stored=None):
            nonlocal serial
            serial+=1
            d=Device(org_id=org.org_id,customer_id=cid,model_id=models[model],model=stored or model,serial_no=f"SYN-{suffix}-{serial}",status=status,attributes={"category_major":"생화학" if model!="AFIAS-6" else "면역"})
            db.add(d);db.flush();return d.device_id
        common="합성새봄병원"+suffix
        ref=cust(common+"_시약*",alias=common); other=cust(common,alias=common)
        old=dev(ref,"3100");dev(ref,"AFIAS-6")
        dev(other,"3100")
        matches=[]
        for i in range(6):
            c=cust(f"합성비교병원{suffix}-{i}");dev(c,"AU480",stored="AU-480" if i==0 else None);matches.append(c)
            if i==1:dev(c,"AU480")
        similar=cust("합성유사병원"+suffix);dev(similar,"AU4800")
        disposed=cust("합성과거병원"+suffix);dev(disposed,"AU480","DISPOSED")
        older=cust("합성이전모델병원"+suffix);dev(older,"3100")
        forbidden=cust("합성제한병원"+suffix);dev(forbidden,"AU480")
        u=db.scalar(select(User).where(User.email==users["STAFF"]))
        for cid in [ref,other,*matches,similar,disposed,older]:
            db.add(UserCustomerScope(user_id=u.user_id,customer_id=cid))
        db.commit()
        data=dict(ref=str(ref),old=str(old),other=str(other),matches={str(c) for c in matches},similar=str(similar),disposed=str(disposed),older=str(older),forbidden=str(forbidden),common=common,suffix=suffix)
    clients={}
    for role,email in users.items():
        c=TestClient(app);r=c.post("/api/auth/login",json={"email":email,"password":PW});assert r.status_code==200,r.text
        c.headers.update({"X-Requested-With":"labmediline"});clients[role]=c
    yield data,clients["STAFF"],clients["ADMIN"]
    for c in clients.values():c.close()

def send(c,sid,text,choice=None):
    r=c.post("/api/v1/agent/runs",json={"session_id":sid,"text":text,"choice":choice,"provider":"fixture","request_id":uuid.uuid4().hex})
    assert r.status_code==202,r.text
    r=c.get("/api/v1/agent/runs/"+r.json()["run_id"]);assert r.status_code==200,r.text
    return r.json()

def block(r):
    return (r.get("assistant_message") or {}).get("content_blocks") or {}

def test_s014(scenario):
    d,staff,admin=scenario
    sid=staff.post("/api/sessions",json={}).json()["session_id"]
    first=send(staff,sid,d["common"]+" 생화학 장비가 뭐야?")
    assert first["status"]=="NEEDS_INPUT",first
    assert {o["customer_id"] for o in block(first)["options"]}=={d["ref"],d["other"]}
    chosen=send(staff,sid,"시약 거래처입니다",{"customer_id":d["ref"]})
    assert chosen["status"]=="COMPLETED",chosen
    assert block(chosen)["evidence"]["context"]["customer_id"]==d["ref"]
    # Old behavior loses the first query upon clicking a candidate.
    assert block(chosen).get("task",{}).get("original_request")==d["common"]+" 생화학 장비가 뭐야?"
    before=send(staff,sid,"그럼 같은 생화학 장비 쓰는 병원 5군데 알려줘")
    assert before["status"]=="COMPLETED",before
    assert block(before)["evidence"]["org_device_search"]["searched"]["models"]==["3100"]
    repl=send(staff,sid,"최근 3100에서 AU480으로 교체했어. DB 최신화 해줘.")
    assert block(repl).get("kind")=="master_change",repl
    reqs=block(repl)["request_ids"]
    assert len(reqs)==2
    # Still pending: do not treat proposed AU480 as current approved equipment.
    pending=send(staff,sid,"그럼 같은 생화학장비 쓰는 병원 5군데 알려줘")
    assert block(pending)["evidence"]["org_device_search"]["searched"]["models"]==["3100"]
    # User confirms real serial and category, reviewer independently approves.
    a=staff.patch("/api/master-changes/"+reqs[0],json={"changes":{"status":"INACTIVE"}});assert a.status_code==200,a.text
    b=staff.patch("/api/master-changes/"+reqs[1],json={"changes":{"model":"AU480","serial_no":"SYN-NEW-"+d["suffix"],"customer_id":d["ref"],"attr:category_major":"생화학"}});assert b.status_code==200,b.text
    for rid in reqs:
        q=staff.post("/api/master-changes/"+rid+"/submit");assert q.status_code==200,q.text
        if q.json()["status"]=="PROPOSED":  # 기존 장비 정정은 승인, 신규 장비는 A33 §12 직접 등록(APPLIED)
            q=admin.post("/api/master-changes/"+rid+"/approve",json={});assert q.status_code==200,q.text
        assert q.json()["status"]=="APPLIED"
    # Reload from persistent server state, not browser memory.
    reload=staff.get("/api/sessions/"+sid+"/messages").json()
    assert reload["session"]["context"]["customer_id"]==d["ref"]
    final=send(staff,sid,"그럼 이제 "+d["common"]+"하고 같은 생화학장비 쓰는 병원 5군데 알려줘.")
    assert final["status"]=="COMPLETED",final
    b=block(final);res=b["evidence"]["org_device_search"]; recs=res["records"]
    assert res["searched"]["models"]==["AU480"],res
    assert res["total_count"]==6 and len(recs)==5,res
    assert len({r["customer_id"] for r in recs})==5
    assert {r["customer_id"] for r in recs}<=d["matches"]
    assert all(r["customer"] in final["assistant_message"]["content"] for r in recs)
    assert b["task"]["status"]=="COMPLETED",b["task"]
    with SessionLocal() as db:
        assert db.get(Device,uuid.UUID(d["old"])).status=="INACTIVE"
        assert not db.scalar(select(SessionWorkRecord).where(SessionWorkRecord.session_id==uuid.UUID(sid)))

def test_s014_less_than_limit_and_no_match_and_failure(scenario, monkeypatch):
    from app.harness import tools
    d,staff,admin=scenario
    sid=staff.post("/api/sessions",json={}).json()["session_id"]
    r=send(staff,sid,d["common"]+" 생화학 장비가 뭐야?")
    task=block(r)["task"]
    bad=send(staff,sid,"선택",{"customer_id":d["forbidden"],"task_id":task["task_id"]})
    assert bad["status"]=="NEEDS_INPUT"
    r=send(staff,sid,"선택",{"customer_id":d["ref"],"task_id":task["task_id"]})
    assert block(r)["task"]["task_id"]==task["task_id"]
    r=send(staff,sid,"같은 생화학장비 쓰는 병원 5군데 알려줘")
    result=block(r)["evidence"]["org_device_search"]
    assert result["total_count"]==2 and len(result["records"])==2
    assert block(r)["task"]["status"]=="COMPLETED"
    # Change approved state via the existing approval API, not an unapproved draft.
    with SessionLocal() as db:
        ids=[str(x.device_id) for x in db.scalars(select(Device).where(Device.customer_id.in_([uuid.UUID(d["other"]),uuid.UUID(d["older"])]),Device.status=="ACTIVE"))]
    for did in ids:
        rr=admin.post("/api/master-changes",json={"kind":"UPDATE","target_type":"DEVICE","target_id":did,"changes":{"status":"INACTIVE"}})
        assert rr.status_code==200,rr.text
        rid=rr.json()["request_id"]
        assert admin.post("/api/master-changes/"+rid+"/submit").status_code==200
        assert admin.post("/api/master-changes/"+rid+"/approve",json={}).status_code==200
    r=send(staff,sid,"같은 생화학장비 쓰는 병원 5군데 알려줘")
    assert block(r)["task"]["status"]=="NO_MATCH"
    assert block(r)["evidence"]["org_device_search"]["total_count"]==0
    original=tools.execute
    def fail(ctx,name,args):
        if name=="search_devices_org":
            return tools._out("ERROR",ctx,error="synthetic outage")
        return original(ctx,name,args)
    monkeypatch.setattr(tools,"execute",fail)
    r=send(staff,sid,"같은 생화학장비 쓰는 병원 5군데 알려줘")
    assert r["status"]=="FAILED" and r["verification"]["status"]!="PASS"
    assert block(r)["task"]["status"]=="FAILED"


def test_s014_distance_unavailable_and_stale_choice(scenario):
    d,staff,_=scenario
    sid=staff.post("/api/sessions",json={}).json()["session_id"]
    r=send(staff,sid,d["common"]+" 장비가 뭐야?")
    oldtask=block(r)["task"]["task_id"]
    r=send(staff,sid,d["common"]+" 생화학 장비가 뭐야?")
    task=block(r)["task"]["task_id"]
    r=send(staff,sid,"이전 선택",{"customer_id":d["ref"],"task_id":oldtask})
    assert r["status"]=="NEEDS_INPUT"
    r=send(staff,sid,"시약",{"customer_id":d["ref"],"task_id":task})
    assert block(r)["task"]["task_id"]==task
    r=send(staff,sid,"같은 생화학장비 쓰는 가까운 병원 5군데 알려줘")
    assert r["status"]=="NEEDS_INPUT"
    assert block(r)["task"]["reason"]=="DISTANCE_UNAVAILABLE"
    assert r["verification"]["status"]!="PASS"


def test_model_token_not_substring():
    from app.harness.planner import detect_models
    assert "AU480" not in detect_models("AU4800 장비",["AU480","AU4800"])
    assert "3100" not in detect_models("13100 장비",["3100","13100"])
