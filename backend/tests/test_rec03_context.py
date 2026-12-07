"""REC-03(AF-02·AF-04·AF-09) 기억·맥락·도구 결과 — 합성 데이터, 외부 호출 없음(Gemini·Hermes 모의).
고정 12턴·6,000자 절단을 다시 넣지 않는다. 모델 입력 한도를 넘을 때만 잘림을 명시하고, 페이지·근거 ID·전체 건수는 보존한다."""
import json
import uuid

from sqlalchemy import func, select

from app.config import get_settings
from app.db import SessionLocal
from app.harness import direct_agent, memory_tools as mt, runtime, tools
from app.models import Agent, AgentMemory, ChatSession, Customer, Message, User, WorkJob
from tests import direct_mock as dm
from tests.conftest import client_for


def _user(db, email):
    return db.scalar(select(User).where(User.email == email))


def test_tool_result_keeps_page_info_ids_and_total_for_300_rows():
    big = {"status": "OK", "records": [{"report_id": f"r{i}", "customer_id": f"c{i % 3}", "text": "나" * 200} for i in range(320)],
           "total_count": 1000, "next_cursor": "cur-320", "source_ids": [f"r{i}" for i in range(320)], "scope": {"q": "합성"}, "trace_id": "t"}
    d = json.loads(direct_agent._compact(big))
    assert len(d["records"]) == 320 and d["total_count"] == 1000 and d["next_cursor"] == "cur-320"
    assert d["source_ids"][-1] == "r319" and d["scope"] == {"q": "합성"} and "trace_id" not in d
    assert d["records"][5]["report_id"] == "r5"                                  # 기록 안의 ID 그대로


def test_over_model_limit_truncation_is_explicit_and_valid_json(monkeypatch):
    monkeypatch.setattr(get_settings(), "chat_agent_tool_result_max_chars", 30_000)
    big = {"status": "OK", "records": [{"i": i, "text": "가" * 300} for i in range(400)], "total_count": 400, "next_cursor": "c400"}
    out = direct_agent._compact(big)
    d = json.loads(out)                                                          # 항상 유효한 JSON
    assert len(out) <= 30_000 and d["truncated_for_model_limit"] is True and d["records_in_result"] == 400
    assert d["records_sent"] == len(d["records"]) < 400 and d["total_count"] == 400 and d["next_cursor"] == "c400" and "앞" in d["note"]
    assert d["records"][0]["i"] == 0 and d["records"][-1]["i"] == d["records_sent"] - 1


def test_stored_evidence_keeps_all_customer_ids_for_revocation_check():
    recs = [{"customer_id": f"00000000-0000-0000-0000-{i:012d}", "v": i} for i in range(30)]
    t = runtime._trim_result({"status": "OK", "records": recs})
    assert len(t["records"]) == 20 and t["records_truncated"] and len(t["evidence_customer_ids"]) == 30
    late = recs[25]["customer_id"]                                               # 20건 밖 거래처
    blocks = {"evidence": {"direct_tools": [{"tool": "x", "result": t}]}}
    allowed = {uuid.UUID(r["customer_id"]) for r in recs if r["customer_id"] != late}
    assert direct_agent.revoked(blocks, allowed) and not direct_agent.revoked(blocks, allowed | {uuid.UUID(late)})


def test_recent_work_index_own_sessions_only_and_scope_filtered():
    with SessionLocal() as db:
        a, b = _user(db, "staff.a@demo.local"), _user(db, "staff.b@demo.local")
        aag = db.scalar(select(Agent).where(Agent.user_id == a.user_id))
        bag = db.scalar(select(Agent).where(Agent.user_id == b.user_id))
        cid = str(db.scalar(select(Customer.customer_id).where(Customer.org_id == a.org_id).limit(1)))
        tok = uuid.uuid4().hex[:6]
        old = ChatSession(agent_id=aag.agent_id, user_id=a.user_id, org_id=a.org_id, title=f"합성 지난 업무 {tok}",
                          context={"confirmed_customers": [{"customer_id": cid, "name": "합성병원"}],
                                   "task": {"task_status": {"state": "COMPLETED"}}})
        gone = ChatSession(agent_id=aag.agent_id, user_id=a.user_id, org_id=a.org_id, title=f"합성 삭제 {tok}", archived=True)
        other = ChatSession(agent_id=bag.agent_id, user_id=b.user_id, org_id=b.org_id, title=f"합성 남의 대화 {tok}")
        cur = ChatSession(agent_id=aag.agent_id, user_id=a.user_id, org_id=a.org_id, title=f"합성 현재 {tok}")
        db.add_all([old, gone, other, cur]); db.flush()
        txt = direct_agent.recent_work_context(db, a, cur, {uuid.UUID(cid)}, limit=200)
        assert f"합성 지난 업무 {tok}" in txt and f"customer_id={cid}" in txt and "업무 상태: COMPLETED" in txt
        assert f"합성 삭제 {tok}" not in txt and f"합성 남의 대화 {tok}" not in txt and f"합성 현재 {tok}" not in txt
        assert f"customer_id={cid}" not in direct_agent.recent_work_context(db, a, cur, set(), limit=200)   # 권한 회수 거래처 제외
        db.rollback()


def test_new_session_gets_personal_memory_and_recent_work(monkeypatch):
    with SessionLocal() as db:
        u = _user(db, "staff.a@demo.local")
        ag = db.scalar(select(Agent).where(Agent.user_id == u.user_id))
        mem = "합성장기기억-" + uuid.uuid4().hex[:6]
        db.add(AgentMemory(agent_id=ag.agent_id, content=mem)); db.commit()
    c = client_for("staff.a@demo.local")
    dm.install(monkeypatch, "staff.a@demo.local", lambda n, last: dm.text("첫 대화"))
    sid1, _, _ = dm.run(c, "첫 업무 대화")
    seen = dm.install(monkeypatch, "staff.a@demo.local", lambda n, last: dm.text("새 대화"))
    dm.run(c, "지난번 그 건 이어서")                                              # 새 세션
    system = seen[0]["messages"][0]["content"]
    assert mem in system and "최근 다른 대화" in system


def test_customer_switching_keeps_recent_first_and_cap():
    with SessionLocal() as db:
        u = _user(db, "admin@demo.local")
        ids = [str(x) for x in db.scalars(select(Customer.customer_id).where(Customer.org_id == u.org_id).limit(3))]
        s = ChatSession(org_id=u.org_id, user_id=u.user_id, agent_id=db.scalar(select(Agent.agent_id).where(Agent.user_id == u.user_id)), title="합성")
        db.add(s); db.flush()
        for cid in ids + [ids[0]]:                                               # A→B→C→다시 A
            direct_agent.remember_customers(db, s, [{"tool": "list_devices", "args": {"customer_id": cid}, "status": "OK"}])
        order = [r["customer_id"] for r in s.context["confirmed_customers"]]
        assert order[0] == ids[0] and order[1:] == [ids[2], ids[1]]              # 최근 전환이 앞, 중복 없음
        db.rollback()


def test_delegation_idempotent_and_failure_states(monkeypatch):
    from app import hermes_bridge
    monkeypatch.setattr(get_settings(), "hermes_staff_delegation_enabled", True)
    with SessionLocal() as db:
        u = _user(db, "staff.a@demo.local")
        ag = db.scalar(select(Agent).where(Agent.user_id == u.user_id))
        s = ChatSession(agent_id=ag.agent_id, user_id=u.user_id, org_id=u.org_id, title="합성 위임")
        db.add(s); db.flush()
        um = Message(session_id=s.session_id, seq=1, role="user", content="그때 그 장비 찾아줘"); db.add(um); db.flush()
        from app.models import AgentRun
        run = AgentRun(org_id=u.org_id, agent_id=ag.agent_id, user_id=u.user_id, session_id=s.session_id, user_message_id=um.message_id,
                       request_id=uuid.uuid4().hex, status="RUNNING", policy_version="t", prompt_version="t", provider="test_gemini",
                       trace_id="trace-" + uuid.uuid4().hex)
        db.add(run); db.flush()
        ctx = tools.ToolContext(db=db, user=u, allowed=set(), trace_id=run.trace_id)
        for _ in range(2):                                                       # 재시도·중복 호출 → 작업 1건
            assert mt.ask_hermes(ctx, mt.AskHermesIn(question="그때 그 장비"))["status"] == "OK"
        jobs_ = db.scalars(select(WorkJob).where(WorkJob.kind == "HERMES_DELEGATE", WorkJob.ref_id == um.message_id)).all()
        assert len(jobs_) == 1 and jobs_[0].timeout_seconds > get_settings().hermes_timeout_seconds
        j = jobs_[0]

        def fail(code):
            def f(*a, **k):
                raise hermes_bridge.HermesUnavailable(code, "합성 실패")
            return f
        monkeypatch.setattr(hermes_bridge, "delegate", fail("CALL_FAILED"))
        try:
            mt.execute_delegate(db, j)
            raised = False
        except hermes_bridge.HermesUnavailable:
            raised = True
        assert raised                                                            # 일시 장애 → 큐 재시도(답변 메시지 없음)
        assert db.scalar(select(func.count()).select_from(Message).where(Message.session_id == s.session_id, Message.role == "assistant")) == 0
        monkeypatch.setattr(hermes_bridge, "delegate", fail("HERMES_DISABLED"))
        mt.execute_delegate(db, j)
        rep = db.scalar(select(Message).where(Message.session_id == s.session_id, Message.role == "assistant"))
        assert rep.content_blocks["status"] == "HERMES_DISABLED" and "요청하지 못했습니다" in rep.content   # 실패를 숨기지 않음
        db.rollback()
