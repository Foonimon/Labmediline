"""F09 integration: actual PostgreSQL, real ORM and API; isolated transaction.

Run on the project's synthetic test database only. No external model calls.
All test rows are scoped to a fresh synthetic org and rolled back.
"""
import uuid
from contextlib import contextmanager

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import engine, get_db
from app.harness import versions
from app.main import app
from app.models import (Agent, AgentRun, ChatSession, FailureItem, HarnessVersion,
                        Org, OrchestratorRequest, RegressionCase, RegressionRun,
                        ToolCall, User, ValidationCase)
from app.security import hash_password

PW = "F09-synthetic-only!"

@contextmanager
def synthetic_api():
    suffix = uuid.uuid4().hex[:12]
    with engine.connect() as conn:
        outer = conn.begin()
        db = Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
        org = Org(name="F09 synthetic isolated")
        db.add(org)
        db.flush()
        user = User(org_id=org.org_id, email=f"f09-{suffix}@demo.local", name="F09 QA",
                    role="ADMIN", password_hash=hash_password(PW))
        db.add(user)
        db.flush()
        baseline = f"f09-base-{suffix}"
        agent = Agent(org_id=org.org_id, user_id=user.user_id, policy_version=baseline)
        db.add_all([agent, HarnessVersion(org_id=org.org_id, version=baseline,
                                          config=dict(versions.DEFAULT_CONFIG), status="ACTIVE")])
        db.flush()
        session = ChatSession(org_id=org.org_id, user_id=user.user_id, agent_id=agent.agent_id)
        db.add(session)
        db.flush()
        db.commit()
        def override():
            with Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False) as request_db:
                yield request_db
        previous = app.dependency_overrides.get(get_db)
        app.dependency_overrides[get_db] = override
        client = TestClient(app)
        try:
            login = client.post("/api/auth/login", json={"email":user.email, "password":PW})
            assert login.status_code == 200, login.text
            client.headers.update({"X-Requested-With":"labmediline"})
            yield db, client, org, user, agent, session, baseline, suffix
        finally:
            client.close()
            if previous is None:
                app.dependency_overrides.pop(get_db, None)
            else:
                app.dependency_overrides[get_db] = previous
            db.close()
            outer.rollback()

def register_case(db, org, user, agent, session, *, kind="CBR_ANALYSIS", codes=("CBR-05",), verification=None):
    run = AgentRun(org_id=org.org_id, agent_id=agent.agent_id, user_id=user.user_id,
                   session_id=session.session_id, request_id=str(uuid.uuid4()), status="COMPLETED",
                   policy_version=agent.policy_version, prompt_version="qa", provider="fixture",
                   trace_id=uuid.uuid4().hex, retrieval={}, verification=verification)
    db.add(run)
    db.flush()
    if kind=="CBR_ANALYSIS":
        db.add(OrchestratorRequest(org_id=org.org_id,user_id=user.user_id,
                                   session_id=session.session_id,run_id=run.run_id,
                                   kind="CBR_ANALYSIS",input={"text":"synthetic unknown model"},status="COMPLETED",
                                   engine="cbr-rules-0.1.0"))
    case=ValidationCase(org_id=org.org_id, session_id=session.session_id, run_id=run.run_id,
                        case_type=kind, rule_version="qa", scoring_version="qa",
                        trace_id=uuid.uuid4().hex, outcome="FAIL" if codes else "PASS",blocking=bool(codes))
    db.add(case)
    db.flush()
    for code in codes:
        db.add(FailureItem(case_id=case.case_id, code=code, category=code.split("-")[0],
                           severity="MAJOR", message="synthetic expected failure"))
    db.commit()
    return case

def register(client, case):
    r=client.post(f"/api/quality/cases/{case.case_id}/reviews",
                  json={"verdict":"AGREE","comment":"synthetic F09 expected","register_regression":True})
    assert r.status_code==200, r.text

def draft(client, name, config=None):
    r=client.post("/api/harness/versions",json={"version":name,"config":config or {},"note":"F09 integration"})
    assert r.status_code==200, r.text

def regression(client, name):
    r=client.post(f"/api/harness/versions/{name}/regression")
    assert r.status_code==200, r.text
    return r.json()

def activate(client,name,status):
    r=client.post(f"/api/harness/versions/{name}/activate")
    assert r.status_code==status, r.text
    return r.json()

def test_pg_empty_and_both_miss_are_not_pass():
    with synthetic_api() as (db,c,org,u,a,s,base,suffix):
        name=f"f09-draft-{suffix}"
        draft(c,name)
        empty=regression(c,name)
        assert empty["status"]=="NOT_TESTED" and empty["total"]==0
        activate(c,name,409)
        register(c,register_case(db,org,u,a,s,codes=("CBR-02",)))
        rr=regression(c,name)
        assert rr["status"]=="FAIL"
        assert rr["results"][0]["baseline"]["detected"] is False
        assert rr["results"][0]["candidate"]["detected"] is False
        assert rr["results"][0]["regression"] is False
        activate(c,name,409)

def test_pg_real_replay_savepoint_activation_and_rollback():
    with synthetic_api() as (db,c,org,u,a,s,base,suffix):
        case=register_case(db,org,u,a,s)
        register(c,case)
        name=f"f09-good-{suffix}"
        draft(c,name)
        before=db.scalar(select(func.count()).select_from(ToolCall).where(ToolCall.org_id==org.org_id))
        db.commit()
        rr=regression(c,name)
        assert rr["status"]=="PASS", rr
        row=rr["results"][0]
        assert row["baseline"]["codes"]==row["candidate"]["codes"]==["CBR-05"]
        assert row["regression"] is False and row["absolute_status"]=="PASS"
        after=db.scalar(select(func.count()).select_from(ToolCall).where(ToolCall.org_id==org.org_id))
        assert before==after
        db.commit()
        # A new required case invalidates the stored pass until the entire dataset is rerun.
        register(c,register_case(db,org,u,a,s))
        activate(c,name,409)
        rr=regression(c,name)
        assert rr["status"]=="PASS" and rr["total"]==2
        assert activate(c,name,200)["status"]=="ACTIVE"
        db.expire_all()
        assert db.get(Agent,a.agent_id).policy_version==name
        db.commit()
        rb=c.post(f"/api/harness/versions/{base}/rollback")
        assert rb.status_code==200 and rb.json()["status"]=="ACTIVE"
        db.expire_all()
        assert db.get(Agent,a.agent_id).policy_version==base

def test_pg_unreproducible_old_verification_fails_closed():
    with synthetic_api() as (db,c,org,u,a,s,base,suffix):
        name=f"f09-old-{suffix}"
        draft(c,name)
        case=register_case(db,org,u,a,s,kind="AGENT_RUN",codes=("HAL-02",),
                           verification={"mode":"strict","status":"WARN","text":"[blocked]",
                                         "blocked_sentences":["synthetic 999"]})
        register(c,case)
        rr=regression(c,name)
        assert rr["status"]=="NOT_REPRODUCIBLE" and rr["failed"]==1
        assert rr["results"][0]["candidate"]["status"]=="NOT_REPRODUCIBLE"
        activate(c,name,409)
