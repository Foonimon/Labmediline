"""A31 real isolated PostgreSQL, scripted planner decisions, no live inference."""
import uuid
from datetime import timedelta
from sqlalchemy import select
from app.config import get_settings
from app.db import SessionLocal
from app.models import TeamEvent, TeamMember, User, AgentRun, CustomerNote, MasterChangeRequest, ToolCall
from app.harness import practical, runtime
from tests.test_h01_s014 import scenario,send,block
from tests.test_llm_planner import install,call,done
from tests.test_gemini_plan import setup_mock,api_send,respond
import json
import pytest

def fixture_roster(d,staff,admin):
    org=None
    with SessionLocal() as db:
        a=db.scalar(select(User).where(User.email==f"h01-admin-{d['suffix']}@demo.local"))
        u=db.scalar(select(User).where(User.email==f"h01-staff-{d['suffix']}@demo.local"))
        org=u.org_id
        u.department="학술부";a.department="기술부"
        ids=[]
        for name,x in (("합성 직원 A",u),("합성 직원 B",a)):
            m=TeamMember(org_id=org,user_id=x.user_id,name=name)
            db.add(m);db.flush();ids.append(str(m.member_id))
        db.commit()
    return org,*ids

def ev(client,day,mid,title,customer=None):
    r=client.post("/api/team/events",json={"title":title,"kind":"CONTACT","start_date":day.isoformat(),
                    "start_time":"14:00","assignee_ids":[mid],"customer_id":customer})
    assert r.status_code==200,r.text
    return r.json()["event_id"]

def sid(staff):return staff.post("/api/sessions",json={}).json()["session_id"]
def result(r):return block(r)["evidence"]["llm_plan"]
def query(period="TOMORROW",scope="TEAM",**kw):return call("get_schedule",{"period":period,"scope":scope,**kw})

def test_oqa01_departments_and_oqa02_all_team(scenario,monkeypatch):
    d,staff,admin=scenario
    org,a,b=fixture_roster(d,staff,admin)
    day=practical.today()+timedelta(days=1)
    e1=ev(staff,day,a,"합성 A 연락")
    e2=ev(admin,day,b,"합성 B 연락")
    hidden=ev(admin,day,b,"합성 제한 연락",d["forbidden"])
    # Reproduce the prior deterministic route's wrong SELF result before opting into planner.
    old=send(staff,sid(staff),"내일 학술부 기술부 일정 확인해줘.")
    assert block(old)["kind"]=="schedule_list" and len(block(old)["schedule_rows"])==1
    assert block(old)["execution_route"]=="RESTRICTED_LEGACY"
    def script(c,n):
        assert c["rule_plan"]=={}
        if n==1:return call("get_team_members",{"departments":["학술부","기술부"]})
        if n==2:
            assert {p["member_id"] for p in c["results"][0]["result"]["records"]}=={a,b}
            return query(departments=["학술부","기술부"])
        return done(c)
    observed=install(monkeypatch,script)
    r=send(staff,sid(staff),"내일 학술부 기술부 일정 확인해줘.")
    assert r["status"]=="COMPLETED",r
    rows=result(r)["results"][-1]["result"]
    assert {x["event_id"] for x in rows["records"]}=={e1,e2}
    assert hidden not in json.dumps(rows)
    assert rows["scope"]["departments"]==["학술부","기술부"]
    assert len(observed)==3 and block(r)["execution_route"]=="DEMO_PLANNER"
    assert "합성 직원 A" in r["assistant_message"]["content"] and "합성 직원 B" in r["assistant_message"]["content"]
    install(monkeypatch,lambda c,n:query() if n==1 else done(c))
    r=send(staff,sid(staff),"내일 전체직원 일정 확인해줘.")
    assert {x["event_id"] for x in result(r)["results"][-1]["result"]["records"]}=={e1,e2}

def test_oqa03_and_05_persistent_prior_scope_and_fresh_query(scenario,monkeypatch):
    d,staff,admin=scenario;org,a,b=fixture_roster(d,staff,admin)
    day=practical.today()+timedelta(days=1);dest=day+timedelta(days=2)
    e=ev(staff,day,a,"합성 단독 연락")
    s=sid(staff)
    def script(c,n):
        text=c["task"]["original_request"]
        rs=c["results"]
        if not rs:
            if text=="내일 내 일정 조회해줘":return query(scope="SELF")
            if text=="내 일정 말고 모든 팀원 일정.":
                assert c["calendar_state"]["query"]["scope"]=="SELF"
                q={**c["calendar_state"]["query"],"scope":"TEAM"}
                return call("get_schedule",q)
            if text=="합성 기술 일반 질문":return dict(action="DONE",intent="GENERAL",objective="synthetic")
            state=c["calendar_state"]
            assert state["query"]["scope"]=="TEAM" and state["query"]["start"]==day.isoformat()
            assert state["event_refs"]==[{"event_id":e,"fingerprint":state["event_refs"][0]["fingerprint"],"freshness":"CURRENT"}]
            return call("get_schedule",state["query"])
        if text.startswith("앞서 본") and len(rs)==1:
            row=rs[0]["result"]["records"][0]
            return call("propose_schedule",{"operation":"UPDATE","event_id":row["event_id"],
                "expected_fingerprint":row["fingerprint"],"start_date":dest.isoformat()})
        return done(c)
    install(monkeypatch,script)
    assert send(staff,s,"내일 내 일정 조회해줘")["status"]=="COMPLETED"
    r=send(staff,s,"내 일정 말고 모든 팀원 일정.")
    assert result(r)["results"][-1]["result"]["scope"]["scope"]=="TEAM"
    assert send(staff,s,"합성 기술 일반 질문")["status"]=="COMPLETED"
    r=send(staff,s,"앞서 본 "+day.isoformat()+" 일정을 "+dest.isoformat()+"로 옮겨줘.")
    assert r["status"]=="NEEDS_INPUT",r
    p=block(r)["calendar_proposal"];assert p["approval_status"]=="PENDING_USER" and p["before"]["event_id"]==e
    with SessionLocal() as db:assert db.get(TeamEvent,uuid.UUID(e)).start_date==day
    # A separate API request and fresh DB session retrieves the persisted server proposal.
    r=send(staff,s,"일정 제안 확정")
    assert r["status"]=="COMPLETED",r
    assert block(r)["event_id"]==e and block(r)["execution_route"]=="EXPLICIT_SERVER_CONFIRM"
    with SessionLocal() as db:
        event=db.get(TeamEvent,uuid.UUID(e))
        assert event.start_date==dest and event.start_time=="14:00" and event.title=="합성 단독 연락"
        assert len(list(db.scalars(select(TeamEvent).where(TeamEvent.org_id==org))))==1
    assert send(staff,s,"일정 제안 확정")["status"]=="NEEDS_INPUT"

@pytest.mark.parametrize("kind",["other","multiple","forged","stale"])
def test_oqa04_and_write_guards(scenario,monkeypatch,kind):
    d,staff,admin=scenario;org,a,b=fixture_roster(d,staff,admin)
    day=practical.today()+timedelta(days=1);dest=day+timedelta(days=2)
    e=ev(admin if kind=="other" else staff,day,b if kind=="other" else a,"합성 일정")
    s=sid(staff)
    if kind=="multiple":ev(staff,day,a,"합성 추가 일정")
    def script(c,n):
        rs=c["results"]
        if not rs:
            if kind=="forged":return call("propose_schedule",{"operation":"UPDATE","event_id":e,"expected_fingerprint":"a"*64,"start_date":dest.isoformat()})
            return query()
        if len(rs)==1:
            if kind=="multiple":
                assert len(rs[0]["result"]["records"])==2
                return {"action":"CLARIFY","intent":"READ","objective":"batch requires approval","question":"복수 일정 변경안 확인이 필요합니다."}
            row=rs[0]["result"]["records"][0]
            return call("propose_schedule",{"operation":"UPDATE","event_id":e,"expected_fingerprint":row["fingerprint"],"start_date":dest.isoformat()})
        return done(c)
    install(monkeypatch,script)
    r=send(staff,s,"11월 30일 모든 일정을 12월 2일로 변경해." if kind=="multiple" else "조회한 일정을 옮겨")
    if kind=="forged":assert r["status"]=="FAILED" and result(r)["reason"]=="FRESH_EVENT_REFERENCE_REQUIRED"
    elif kind=="other":assert r["status"]=="NEEDS_INPUT" and result(r)["reason"]=="OTHER_ASSIGNEE_APPROVAL_REQUIRED"
    elif kind=="multiple":assert r["status"]=="NEEDS_INPUT" and not block(r).get("calendar_proposal")
    else:
        assert r["status"]=="NEEDS_INPUT" and block(r).get("calendar_proposal")
        # Destination is changed after preview. Real event remains intact.
        ev(staff,dest,a,"합성 충돌 일정")
        r=send(staff,s,"일정 제안 확정")
        assert r["status"]=="NEEDS_INPUT",r
    with SessionLocal() as db:assert db.get(TeamEvent,uuid.UUID(e)).start_date==day

@pytest.mark.parametrize("other",[False,True])
def test_oqa06_model_selected_create_and_assignee_guard(scenario,monkeypatch,other):
    d,staff,admin=scenario;org,a,b=fixture_roster(d,staff,admin)
    day=practical.today()+timedelta(days=1);s=sid(staff)
    # The resolver may consider shared alias ambiguous; use a fresh unique canonical customer.
    with SessionLocal() as db:
        from app.models import Customer
        cust=db.get(Customer,uuid.UUID(d["ref"]))
        from app.models import CustomerAlias
        from app.ingest.extract import norm_key
        name="합성방문전용"+d["suffix"]
        cust.canonical_name=name
        db.add(CustomerAlias(org_id=org,customer_id=cust.customer_id,alias=name,normalized=norm_key(name)));db.commit()
    def script(c,n):
        rs=c["results"]
        if not rs:return call("get_team_members",{"name":"합성 직원 B" if other else "합성 직원 A"})
        if len(rs)==1:return call("resolve_customer",{"query":name})
        if len(rs)==2:
            assert rs[1]["result"]["records"][0]["customer_id"]==d["ref"]
            return call("propose_schedule",{"operation":"CREATE","kind":"VISIT","customer_id":d["ref"],
                        "member_id":rs[0]["result"]["records"][0]["member_id"],"start_date":day.isoformat()})
        return done(c)
    install(monkeypatch,script)
    r=send(staff,s,"내일 합성 직원 "+("B" if other else "A")+" 일정에 "+name+" 방문 스케줄도 잡아줘.")
    assert r["status"]=="NEEDS_INPUT",r
    if other:assert result(r)["reason"]=="OTHER_ASSIGNEE_APPROVAL_REQUIRED"
    else:assert block(r)["calendar_proposal"]["after"]["start_time"]==""
    with SessionLocal() as db:assert not list(db.scalars(select(TeamEvent).where(TeamEvent.org_id==org)))
    if not other:
        r=send(staff,s,"일정 제안 확정")
        assert r["status"]=="COMPLETED",r
        with SessionLocal() as db:
            e=db.get(TeamEvent,uuid.UUID(block(r)["event_id"]))
            assert e.customer_id==uuid.UUID(d["ref"]) and e.start_date==day and not e.start_time and e.assignee_ids==[a]

@pytest.mark.parametrize("request_text",["기억해: 합성 거래처 오전 방문 선호","합성 장비를 AU480으로 교체했어. DB 최신화 해줘.","내일 합성 연락 일정 잡아줘.","같은 생화학 장비 쓰는 병원 5군데 알려줘.","장비 이상 사례 분석해줘."])
def test_every_preemptive_route_is_model_first(scenario,monkeypatch,request_text):
    d,staff,_=scenario;seen=[]
    def handler(q):
        decision=None
        if q.url.path.endswith(":generateContent"):
            pc=json.loads(json.loads(q.content)["contents"][-1]["parts"][1]["text"])["planner_contract"]
            assert pc["results"]==[] and pc["rule_plan"]=={} and pc["task"]["original_request"]==request_text
            decision={"action":"CLARIFY","intent":"READ","objective":"synthetic control","question":"모의 계획 확인"}
        return respond(q,seen,decision=decision)
    setup_mock(monkeypatch,d,handler)
    r=api_send(staff,request_text)
    assert r["status"]=="NEEDS_INPUT",r
    assert result(r)["mode"]=="MOCK_HTTP" and result(r)["calls_executed"]==0
    assert len(seen)==3
    with SessionLocal() as db:
        run=db.get(AgentRun,uuid.UUID(r["run_id"]))
        for table in (TeamEvent,CustomerNote,MasterChangeRequest):
            assert not list(db.scalars(select(table).where(table.org_id==run.org_id)))
        assert not list(db.scalars(select(ToolCall).where(ToolCall.run_id==run.run_id)))
