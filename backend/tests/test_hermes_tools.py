"""P2-C1 Hermes 작업별 선택 로딩 읽기 도구 — 읽기 전용·기록·묶음별 정의·CBR 결정론 일치(합성 seed, 외부 호출 없음)."""
import json

from sqlalchemy import func, select

from app.db import SessionLocal
from app.harness import orchestrator as orch
from app.models import AuditLog, ToolCall
from tests.test_hermes_bridge import cfg, rpc  # noqa: F401


def call(c, name, args=None):
    r = rpc(c, "tools/call", {"name": "call_read_tool", "arguments": {"name": name, "arguments": args or {}}}).json()["result"]
    assert not r["isError"], r
    return json.loads(r["content"][0]["text"])["result"]


def test_groups_load_selectively_and_tools_list_stays_small(cfg):
    tools = rpc(cfg, "tools/list").json()["result"]["tools"]
    assert len(tools) == 8 and not any("cbr" in t["name"] for t in tools)          # 묶음 도구 정의는 tools/list 에 없음(8번째 = owner_action, Owner 2026-12-09)
    g = json.loads(rpc(cfg, "tools/call", {"name": "load_tool_group", "arguments": {}}).json()["result"]["content"][0]["text"])
    assert {x["group"] for x in g["groups"]} == {"review", "registration", "independent_review", "cbr", "chat_review", "verify", "web", "ops", "report_split", "post_review", "learning", "materials"}   # materials = 직원 자료 만들기(Owner 2026-12-22), post_review = v2.4 사후 검수, learning = 지시서 PART B
    cb = json.loads(rpc(cfg, "tools/call", {"name": "load_tool_group", "arguments": {"group": "cbr"}}).json()["result"]["content"][0]["text"])
    names = {t["name"] for t in cb["tools"]}
    assert len(names) == 8 and "publish_session_context" not in names and "request_orchestrator_analysis" not in names
    assert all("input_schema" in t for t in cb["tools"])


def test_read_tools_return_counts_and_log_calls_without_writes(cfg):
    with SessionLocal() as db:
        before = db.scalar(select(func.count()).select_from(ToolCall).where(ToolCall.caller == "HERMES")) or 0
        audits = db.scalar(select(func.count()).select_from(AuditLog)) or 0
    q = call(cfg, "review_queue_summary")
    assert "pending" in q and isinstance(q["total"], int)
    b = call(cfg, "blocked_codes", {"limit": 5})
    assert all(set(x) == {"code", "severity", "count", "examples"} for x in b["codes"])
    d = call(cfg, "direct_registrations", {"days": 30})
    assert set(d) >= {"by_review_status", "by_record_type", "recent"}
    ir = call(cfg, "independent_review_status")
    assert set(ir) >= {"work_activities", "registrations", "review_jobs"}
    rep = call(cfg, "daily_report")
    assert rep["severity"] in ("OK", "CRITICAL") and isinstance(rep["critical"], list)
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(ToolCall).where(ToolCall.caller == "HERMES")) == before + 5
        assert db.scalar(select(func.count()).select_from(AuditLog)) == audits             # 읽기 도구는 업무·감사 기록을 바꾸지 않음


def test_cbr_read_tools_match_orchestrator_engine(cfg):
    m = call(cfg, "resolve_equipment_model", {"text": "AFIAS-6 오류"})
    sym = call(cfg, "expand_symptom_query", {"text": "누수가 있어요"})
    assert m["status"] == "OK" and sym["codes"] == ["LEAK"]
    model = m["models"][0]["model"]
    agg = call(cfg, "aggregate_action_outcomes", {"model": model, "symptom_codes": sym["codes"]})
    val = call(cfg, "validate_case_sources", {"model": model, "symptom_codes": sym["codes"]})
    assert val["status"] == "PASS" and agg["approved_only"] is True   # 같은 계산 코드로 독립 재검증 통과
    sim = call(cfg, "search_similar_service_cases", {"model": model, "symptom_codes": sym["codes"], "limit": 3})
    assert sim["total_count"] == agg["stats"]["unique_cases"] and len(sim["items"]) <= 3


def test_invalid_or_unknown_read_tool_rejected(cfg):
    r = rpc(cfg, "tools/call", {"name": "call_read_tool", "arguments": {"name": "drop_everything", "arguments": {}}}).json()["result"]
    assert r["isError"] and "unknown read tool" in r["content"][0]["text"]
    r = rpc(cfg, "tools/call", {"name": "call_read_tool", "arguments": {"name": "direct_registrations", "arguments": {"days": 999}}}).json()["result"]
    assert r["isError"]


# ---------------------------------------------------------------- OD-03 업무 채팅 원문 검수(기본 꺼짐)
def test_chat_review_disabled_by_default(cfg):
    r = rpc(cfg, "tools/call", {"name": "call_read_tool", "arguments": {"name": "list_work_chats", "arguments": {}}}).json()["result"]
    assert r["isError"] and "꺼져 있습니다" in r["content"][0]["text"]


def test_chat_review_web_only_scope_masking_audit_and_delegation(cfg, monkeypatch):
    """Owner 2026-12-07 C: 업무 채팅 검수는 웹검색 답변 세션만(웹 답변과 그 질문만). B: 웹 답변 본문은 Hermes 에 전달.
    위임(ask_hermes) 진행 중이면 그 직원의 업무 신호 세션도 열람 가능."""
    import uuid as _u
    from datetime import datetime, timedelta, timezone
    from app.config import get_settings
    from app.models import Agent, ChatSession, Message, SessionWorkRecord, User, WorkJob
    monkeypatch.setattr(get_settings(), "hermes_chat_review_enabled", True)
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        ag = db.scalar(select(Agent).where(Agent.user_id == u.user_id))
        web = ChatSession(agent_id=ag.agent_id, user_id=u.user_id, org_id=u.org_id, title="합성 웹 세션 " + _u.uuid4().hex[:6])
        work = ChatSession(agent_id=ag.agent_id, user_id=u.user_id, org_id=u.org_id, title="합성 업무 세션")
        other = ChatSession(agent_id=ag.agent_id, user_id=u.user_id, org_id=u.org_id, title="합성 잡담 세션")
        db.add_all([web, work, other]); db.flush()
        db.add_all([Message(session_id=web.session_id, seq=1, role="user", content="합성 DB 질문, 장비 비밀번호: abc123 연락처 010-1234-5678"),
                     Message(session_id=web.session_id, seq=2, role="assistant", content="합성 회사 DB 근거 답변"),
                     Message(session_id=web.session_id, seq=3, role="user", content="합성 제조사 점검 주기 웹에서 찾아줘"),
                     Message(session_id=web.session_id, seq=4, role="assistant", content="웹 근거 본문",
                             content_blocks={"evidence": {"web": {"results": [{"domain": "a.example", "url": "https://a.example"}]}}}),
                     Message(session_id=work.session_id, seq=1, role="user", content="합성 업무 발화"),
                     Message(session_id=other.session_id, seq=1, role="user", content="합성 잡담")])
        db.add(SessionWorkRecord(org_id=u.org_id, session_id=work.session_id, user_id=u.user_id, schema_version="t", data={}, extractor="t"))
        db.commit()
        wid, kid, oid, uid = str(web.session_id), str(work.session_id), str(other.session_id), str(u.user_id)
    ids = {i["session_id"] for i in call(cfg, "list_work_chats", {"days": 1, "limit": 100})["items"]}
    assert wid in ids and kid not in ids and oid not in ids                        # 웹검색 세션만
    r = call(cfg, "read_work_chat", {"session_id": wid})
    txt = json.dumps(r, ensure_ascii=False)
    assert "웹 근거 본문" in txt and "합성 제조사 점검 주기" in txt                  # 웹 답변과 그 질문(B: Hermes 전달)
    assert "합성 회사 DB 근거 답변" not in txt and "abc123" not in txt             # 웹 외 대화는 검수 안 함
    for sid in (kid, oid):
        bad = rpc(cfg, "tools/call", {"name": "call_read_tool", "arguments": {"name": "read_work_chat", "arguments": {"session_id": sid}}}).json()["result"]
        assert bad["isError"] and "범위 밖" in bad["content"][0]["text"]
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "hermes.chat_review.read", AuditLog.target_id == wid)) == 1
        db.add(WorkJob(org_id=u.org_id, kind="HERMES_DELEGATE", ref_id=_u.uuid4(), idempotency_key="t-deleg-" + _u.uuid4().hex, user_id=u.user_id,
                       status="RUNNING", attempts=1, max_attempts=1, checkpoint={},
                       lease_until=datetime.now(timezone.utc) + timedelta(hours=1)))   # 다른 worker 가 가져가지 않게 lease 유지
        db.commit()
    try:
        ids = {i["session_id"] for i in call(cfg, "list_work_chats", {"days": 1, "limit": 100, "staff_user_id": uid})["items"]}
        assert kid in ids and oid in ids                                           # REC-03: 위임 처리 중에는 그 직원의 대화 전체
        r = call(cfg, "read_work_chat", {"session_id": kid})
        assert "합성 업무 발화" in json.dumps(r, ensure_ascii=False)
        r = call(cfg, "read_work_chat", {"session_id": wid})
        t = json.dumps(r, ensure_ascii=False)
        assert "abc123" not in t and "010-1234-5678" not in t and "[인증정보]" in t
    finally:
        with SessionLocal() as db:
            for j in db.scalars(select(WorkJob).where(WorkJob.kind == "HERMES_DELEGATE", WorkJob.idempotency_key.like("t-deleg-%"))):
                db.delete(j)
            db.commit()
