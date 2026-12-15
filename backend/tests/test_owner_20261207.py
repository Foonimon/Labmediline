"""Owner 2026-12-07 결정 시험(합성 데이터, 외부 호출 없음 — Gemini·Hermes 는 모의).
N1 전 직원 전체 거래처 권한·Hermes DB 변경 보고 / N2 기억·맥락 최대화·도구 결과 무절단 / N3 웹 결과 승인 저장 /
N4 직원→Hermes 위임 / N5 웹 근거 답변 Hermes 사후 검증 / S-014 필수 회귀(직접 에이전트 기준)."""
import json
import uuid

import httpx
import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.db import SessionLocal
from app.harness import direct_agent, gemini_web
from app.models import (Agent, AgentMemory, AuditLog, ChatSession, Customer, CustomerNote, Device, EquipmentModel, MemoryVersion, Message,
                        SessionInbox, User, UserCustomerScope, WorkJob)
from app.security import allowed_customer_ids
from tests import direct_mock as dm
from tests.conftest import client_for


def _user(db, email):
    return db.scalar(select(User).where(User.email == email))


# ---------------------------------------------------------------- N1
def test_all_staff_all_customers_flag_overrides_scope_without_deleting_rows(monkeypatch):
    with SessionLocal() as db:
        u = _user(db, "staff.b@demo.local")
        scoped = set(db.scalars(select(UserCustomerScope.customer_id).where(UserCustomerScope.user_id == u.user_id)))
        total = db.scalar(select(func.count()).select_from(Customer).where(Customer.org_id == u.org_id))
        assert scoped and len(allowed_customer_ids(db, u)) == len(scoped)
        monkeypatch.setattr(get_settings(), "all_staff_all_customers", True)
        assert len(allowed_customer_ids(db, u)) == total
        assert set(db.scalars(select(UserCustomerScope.customer_id).where(UserCustomerScope.user_id == u.user_id))) == scoped  # 범위 행 보존


def test_hermes_recent_db_changes_lists_staff_changes():
    from app.hermes_tools import ChangesIn, recent_db_changes
    with SessionLocal() as db:
        u = _user(db, "staff.a@demo.local")
        c = db.scalar(select(Customer).where(Customer.org_id == u.org_id).limit(1))
        from app.audit import audit
        audit(db, org_id=u.org_id, actor_id=u.user_id, action="customer_note.create", target_type="customer", target_id=c.customer_id, detail={"by": "AI"})
        db.flush()
        r = recent_db_changes(db, u.org_id, u, ChangesIn(hours=1))
        assert r["by_action"].get("customer_note.create", 0) >= 1 and any(i["staff"] == u.name for i in r["items"])
        db.rollback()


# ---------------------------------------------------------------- N2
def _session_with(db, email, pairs):
    u = _user(db, email)
    ag = db.scalar(select(Agent).where(Agent.user_id == u.user_id))
    s = ChatSession(agent_id=ag.agent_id, user_id=u.user_id, org_id=u.org_id, title="합성 2026-12-07")
    db.add(s)
    db.flush()
    seq = 0
    for role, content in pairs:
        seq += 1
        db.add(Message(session_id=s.session_id, seq=seq, role=role, content=content))
    um = Message(session_id=s.session_id, seq=seq + 1, role="user", content="다음")
    db.add(um)
    db.flush()
    return u, s, um


def test_history_unlimited_no_per_message_cut_and_oldest_dropped_only_over_model_limit(monkeypatch):
    long = "가" * 9000
    pairs = [(("user", "assistant")[i % 2], f"턴{i} {long}") for i in range(40)]
    with SessionLocal() as db:
        _, s, um = _session_with(db, "staff.a@demo.local", pairs)
        h = direct_agent.history(db, s, um, 0)
        assert len(h) == 40 and all(len(x["content"]) > 9000 for x in h)          # 12턴·4,000자 제한 없음
        monkeypatch.setattr(get_settings(), "chat_agent_history_max_chars", 100_000)
        h2 = direct_agent.history(db, s, um, 0)
        assert sum(len(x["content"]) for x in h2) <= 100_000 + 200 and "앞선 대화" in h2[0]["content"] and h2[-1]["content"].startswith("턴39")
        db.rollback()


def test_tool_result_not_truncated_and_valid_json():
    big = {"status": "OK", "records": [{"i": i, "text": "나" * 200} for i in range(300)], "total_count": 300}
    out = direct_agent._compact(big)
    assert len(out) > 60_000 and json.loads(out)["total_count"] == 300


def test_memories_and_shared_memory_reach_model_and_inbox_marked_delivered(monkeypatch):
    with SessionLocal() as db:
        u = _user(db, "staff.a@demo.local")
        ag = db.scalar(select(Agent).where(Agent.user_id == u.user_id))
        mem = AgentMemory(agent_id=ag.agent_id, content="합성기억-" + uuid.uuid4().hex[:6])
        db.add(mem)
        db.commit()
        mtext = mem.content
    seen = dm.install(monkeypatch, "staff.a@demo.local", lambda n, last: dm.text("확인"))
    c = client_for("staff.a@demo.local")
    sid, run, _ = dm.run(c, "내 기억 확인")
    assert mtext in seen[0]["messages"][0]["content"]                            # 개인 기억 전부 시스템 지침에
    with SessionLocal() as db:                                                    # 공용 메모리 전달 → 다음 실행에 포함·전달 처리
        from app.models import Outbox
        ev = Outbox(org_id=u.org_id, event_type="synthetic", dedupe_key="syn:" + uuid.uuid4().hex, payload={})
        db.add(ev); db.flush()
        db.add(SessionInbox(session_id=uuid.UUID(sid), event_id=ev.event_id, summary="합성공용기억-" + uuid.uuid4().hex[:6]))
        db.commit()
        inbox_text = db.scalar(select(SessionInbox.summary).where(SessionInbox.session_id == uuid.UUID(sid)))
    r = c.post("/api/v1/agent/runs", json={"session_id": sid, "text": "다시", "request_id": uuid.uuid4().hex})
    c.get(f"/api/v1/agent/runs/{r.json()['run_id']}")
    assert inbox_text in seen[-1]["messages"][0]["content"]
    with SessionLocal() as db:
        assert db.scalar(select(SessionInbox.delivered_at).where(SessionInbox.session_id == uuid.UUID(sid))) is not None


def _run(db, u, s, um):
    from app.models import AgentRun
    run = AgentRun(org_id=u.org_id, agent_id=s.agent_id, user_id=u.user_id, session_id=s.session_id, user_message_id=um.message_id,
                   request_id=uuid.uuid4().hex, status="RUNNING", policy_version="t", prompt_version="t", provider="test_gemini",
                   trace_id="trace-" + uuid.uuid4().hex)
    db.add(run)
    db.flush()
    return run


# ---------------------------------------------------------------- N3
def _grounded_prev(db, email, prev_text, customer=True):
    u, s, um = _session_with(db, email, [("user", "웹으로 찾아줘"), ("assistant", prev_text)])
    prev = db.scalar(select(Message).where(Message.session_id == s.session_id, Message.role == "assistant"))
    prev.content_blocks = {"evidence": {"web": {"status": "OK", "results": [{"url": "https://maker.example/manual", "title": "합성 매뉴얼"}]}}}
    db.commit()
    return u, s, um


def _attach(db, s, r, tool="save_web_finding"):
    """실행이 끝나면 AI 답변 메시지 evidence 에 남는 도구 결과(저장 제안)를 시험에서 재현."""
    prev = db.scalar(select(Message).where(Message.session_id == s.session_id, Message.role == "assistant").order_by(Message.seq.desc()).limit(1))
    cb = dict(prev.content_blocks or {})
    ev = dict(cb.get("evidence") or {})
    ev["direct_tools"] = [*(ev.get("direct_tools") or []), {"tool": tool, "status": r["status"], "result": r}]
    prev.content_blocks = {**cb, "evidence": ev}
    db.flush()


def _fake_web_check(db, user, url):
    """Hermes 가 web_check 를 실제로 실행했을 때 남는 서버 기록(합성) — 실행 시각은 지금(트랜잭션 시작 시각 아님)."""
    from datetime import datetime, timezone
    from app.harness.gemini_web import PROVIDER
    from app.models import WebSearchRequest, WebSource
    req = WebSearchRequest(org_id=user.org_id, user_id=user.user_id, provider=PROVIDER, is_mock=True, sanitized_query="합성 재검색", policy_version="test", status="OK",
                           result_count=1, created_at=datetime.now(timezone.utc))
    db.add(req)
    db.flush()
    db.add(WebSource(search_id=req.search_id, rank=1, url=url, domain="maker.example", title="합성", snippet="합성", tier="OTHER",
                     verification_status="UNVERIFIED", is_mock=True))
    db.flush()


def test_web_finding_saved_only_after_prompt_and_approval_then_hermes_review(monkeypatch):
    """직원 승인 후 저장 → 'Hermes 검수 대기'(검색·공유 안 됨) → Hermes 웹 검수 통과 시에만 사내 DB 반영(Owner 2026-12-07).
    지시서 §2(2026-12-16): 저장은 '제안(내용·해시·만료)' → 명시적 승인(버튼 또는 짧은 승인 문장) 순서. 거절·질문은 승인 아님."""
    from app import hermes_bridge, hermes_verify
    from app.harness import memory_tools as mt, tools
    monkeypatch.setattr(get_settings(), "hermes_verify_enabled", True)
    tok = "합성검수" + uuid.uuid4().hex[:8]
    with SessionLocal() as db:
        u, s, um = _grounded_prev(db, "staff.a@demo.local", "합성 웹 답변(저장 질문 없음)")
        run = _run(db, u, s, um)
        ctx = tools.ToolContext(db=db, user=u, allowed=allowed_customer_ids(db, u), trace_id=run.trace_id)
        r = mt.save_web_finding(ctx, mt.SaveWebFindingIn(target="SHARED_KNOWLEDGE", content=f"{tok} 점검 주기 6개월", source_urls=["https://maker.example/manual"]))
        assert r["status"] == "NEEDS_CONFIRMATION" and r["records"][0]["content"].startswith(tok)    # 저장 안 함 — 제안만
        assert db.scalar(select(func.count()).select_from(MemoryVersion).where(MemoryVersion.summary.like(f"%{tok}%"))) == 0
        _attach(db, s, r)
        prev = db.scalar(select(Message).where(Message.session_id == s.session_id, Message.role == "assistant"))
        prev.content = "합성 웹 답변. " + mt.SAVE_PROMPT
        for no in ("아니, 저장하지 마", "저장하면 누가 볼 수 있어?", "예상 비용은 얼마야?"):   # 거절·질문은 승인 아님
            um.content = no
            db.flush()
            r2 = mt.save_web_finding(ctx, mt.SaveWebFindingIn(target="SHARED_KNOWLEDGE", content=f"{tok} 점검 주기 6개월", source_urls=[]))
            assert r2["status"] == "NEEDS_CONFIRMATION", no
        assert db.scalar(select(func.count()).select_from(MemoryVersion).where(MemoryVersion.summary.like(f"%{tok}%"))) == 0
        um.content = "응, 저장해줘"
        db.flush()
        r = mt.save_web_finding(ctx, mt.SaveWebFindingIn(target="SHARED_KNOWLEDGE", content="AI 가 바꿔 쓴 다른 내용", source_urls=[]))
        assert r["status"] == "OK" and r["records"][0]["content"].startswith(tok)                      # 저장되는 것은 제안 내용 그대로
        mv = db.scalar(select(MemoryVersion).where(MemoryVersion.summary.like(f"%{tok}%")))
        assert mv.subject_type == mt.PENDING_TYPE and "maker.example" in mv.summary and mv.approved_by == u.user_id
        assert mt.search_shared_knowledge(ctx, mt.SearchSharedKnowledgeIn(query=tok))["status"] == "EMPTY"   # 검수 전 검색 불가
        mt.save_web_finding(ctx, mt.SaveWebFindingIn(target="SHARED_KNOWLEDGE", content=f"{tok} 점검 주기 6개월", source_urls=[]))
        assert db.scalar(select(func.count()).select_from(MemoryVersion).where(MemoryVersion.summary.like(f"%{tok}%"))) == 1  # 재시도 중복 없음
        cust = db.scalar(select(Customer).where(Customer.customer_id.in_(ctx.allowed)).limit(1))
        um.content = "거래처 메모도"
        db.flush()
        rc = mt.save_web_finding(ctx, mt.SaveWebFindingIn(target="CUSTOMER_NOTE", customer_id=cust.customer_id, content="합성 거래처 웹 메모"))
        assert rc["status"] == "NEEDS_CONFIRMATION"
        _attach(db, s, rc)
        um.content = "응, 저장해"
        db.flush()
        assert mt.save_web_finding(ctx, mt.SaveWebFindingIn(target="CUSTOMER_NOTE", customer_id=cust.customer_id, content="합성 거래처 웹 메모"))["status"] == "OK"
        note = db.scalar(select(CustomerNote).where(CustomerNote.source_message_id == um.message_id))
        assert note.status == "PROPOSED" and note.active is False and note.review_reason == mt.NOTE_PENDING
        jobs_ = {j.checkpoint["finding"]: j for j in db.scalars(select(WorkJob).where(WorkJob.kind == "HERMES_VERIFY", WorkJob.session_id == s.session_id))}
        assert set(jobs_) == {"SHARED_KNOWLEDGE", "CUSTOMER_NOTE"}
        # 지시서 §9.2: web_check 재검색 기록 없이 OK → 판단 보류(반영 안 함). Gemini 결과 재열람만으로는 이중 검수 아님
        monkeypatch.setattr(hermes_bridge, "_call", lambda *a, **k: ('확인\n{"verdict": "OK", "notes": "제조사 자료 일치"}', {}))
        hermes_verify.execute(db, jobs_["SHARED_KNOWLEDGE"])
        assert db.get(MemoryVersion, mv.memory_version_id).subject_type == mt.PENDING_TYPE
        assert any("판단 보류" in m.content and "재검색 기록 없음" in m.content for m in db.scalars(select(Message).where(Message.session_id == s.session_id)))
        monkeypatch.setattr(hermes_bridge, "_call", lambda *a, **k: (_fake_web_check(db, u, "https://maker.example/manual"),
                                                                     ('확인\n{"verdict": "OK", "notes": "제조사 자료 일치", "self_search": "NOT_AVAILABLE", '
                                                                      '"sources": ["https://maker.example/manual"]}', {}))[1])
        hermes_verify.execute(db, jobs_["SHARED_KNOWLEDGE"])
        monkeypatch.setattr(hermes_bridge, "_call", lambda *a, **k: ('{"verdict": "MISMATCH", "notes": "공개 자료와 다름"}', {}))
        hermes_verify.execute(db, jobs_["CUSTOMER_NOTE"])
        assert db.get(MemoryVersion, mv.memory_version_id).subject_type == "WEB_FINDING"
        n2 = db.get(CustomerNote, note.note_id)
        assert n2.status == "REJECTED" and n2.active is False and "불일치" in n2.review_reason   # 불일치 → 반영 안 함
        found = mt.search_shared_knowledge(ctx, mt.SearchSharedKnowledgeIn(query=tok))
        assert found["status"] == "OK" and any("6개월" in x["summary"] for x in found["records"])
        notes = [m.content for m in db.scalars(select(Message).where(Message.session_id == s.session_id, Message.role == "assistant"))]
        assert any("반영했습니다" in t for t in notes) and any("반영하지 않았습니다" in t for t in notes)
        db.rollback()


def test_prompt_tells_model_to_ask_before_saving_web():
    from types import SimpleNamespace
    p = direct_agent.system_prompt(SimpleNamespace(name="합성", department=None), {"available": True}, "2026-12-07")
    assert "사내 DB로 저장할까요?" in p and "save_web_finding" in p and "ask_hermes" in p


# ---------------------------------------------------------------- N4
def test_ask_hermes_disabled_then_enqueued_and_reply_posted(monkeypatch):
    from app.harness import memory_tools as mt, tools
    from app import hermes_bridge
    with SessionLocal() as db:
        u, s, um = _session_with(db, "staff.a@demo.local", [("user", "지난주 그 장비 기억나?")])
        run = _run(db, u, s, um)
        ctx = tools.ToolContext(db=db, user=u, allowed=set(), trace_id=run.trace_id)
        assert mt.ask_hermes(ctx, mt.AskHermesIn(question="지난주 장비"))["status"] == "DENIED"
        monkeypatch.setattr(get_settings(), "hermes_staff_delegation_enabled", True)
        assert mt.ask_hermes(ctx, mt.AskHermesIn(question="지난주 장비"))["status"] == "OK"
        j = db.scalar(select(WorkJob).where(WorkJob.kind == "HERMES_DELEGATE", WorkJob.ref_id == um.message_id))
        assert j and j.checkpoint["question"] == "지난주 장비"
        monkeypatch.setattr(hermes_bridge, "delegate", lambda db_, staff, q, sid: {"answer": "합성 Hermes 답: 지난주 장비는 합성장비", "masked": 0})
        mt.execute_delegate(db, j)
        rep = db.scalar(select(Message).where(Message.session_id == s.session_id).order_by(Message.seq.desc()).limit(1))
        assert rep.role == "assistant" and rep.content_blocks["kind"] == "hermes_reply" and "합성 Hermes 답" in rep.content


def test_delegate_requires_flag(monkeypatch):
    from app import hermes_bridge
    with SessionLocal() as db:
        u = _user(db, "staff.a@demo.local")
        with pytest.raises(hermes_bridge.HermesUnavailable) as e:
            hermes_bridge.delegate(db, u, "질문", uuid.uuid4())
        assert e.value.code == "DELEGATION_DISABLED"


# ---------------------------------------------------------------- N5
def test_only_web_answers_auto_verified_async_and_db_answers_opt_in(monkeypatch):
    """Owner 2026-12-07 C: 자동 검수는 웹검색 답변만(답변 저장 뒤 작업 큐 — 직원 대기 없음). 내부 DB 답변은 HERMES_VERIFY_DB_ANSWERS 로만.
    B: Hermes 는 Gemini 웹 출처를 받아 web_check·자체 검색으로 이중 검수."""
    from app import hermes_bridge, hermes_verify
    from app.hermes_tools import AnswerEvidenceIn, get_answer_evidence
    db_blocks = {"evidence": {"direct_tools": [{"tool": "list_devices", "status": "OK", "result": {"records": [{"model": "SX-100", "serial_no": "SYN-1"}]}}]}}
    web_blocks = {"evidence": {"web": {"status": "OK", "summary": "합성 웹 요약", "results": [{"url": "https://x.example", "title": "합성 제조사"}], "is_mock": False}}}
    assert not hermes_verify.should_verify(web_blocks)                             # 기본 꺼짐
    monkeypatch.setattr(get_settings(), "hermes_verify_enabled", True)
    assert hermes_verify.should_verify(web_blocks) and not hermes_verify.should_verify(db_blocks) and not hermes_verify.should_verify({})
    monkeypatch.setattr(get_settings(), "hermes_verify_db_answers", True)
    assert hermes_verify.should_verify(db_blocks)
    monkeypatch.setattr(get_settings(), "hermes_verify_db_answers", False)
    assert hermes_verify.parse_verdict('검토\n{"verdict": "MISMATCH", "notes": "S/N 다름"}')["verdict"] == "MISMATCH"
    assert hermes_verify.parse_verdict("형식 없음")["verdict"] == "UNSURE"
    prompts = []
    monkeypatch.setattr(hermes_bridge, "_call", lambda db, org, uid, prompt, *a, **k: (prompts.append(prompt), ('{"verdict": "MISMATCH", "notes": "점검 주기 다름"}', {}))[1])
    with SessionLocal() as db:
        u, s, um = _session_with(db, "staff.a@demo.local", [("user", "점검 주기?")])
        m = Message(session_id=s.session_id, seq=um.seq + 1, role="assistant", content="점검 주기는 6개월(웹)", content_blocks=web_blocks)
        db.add(m); db.flush()
        ev = get_answer_evidence(db, u.org_id, u, AnswerEvidenceIn(message_id=m.message_id))
        assert ev["web_sources"][0]["url"] == "https://x.example" and ev["web_summary"] == "합성 웹 요약" and ev["answer"] == m.content
        hermes_verify.enqueue(db, m, u)
        j = db.scalar(select(WorkJob).where(WorkJob.kind == "HERMES_VERIFY", WorkJob.ref_id == m.message_id))
        assert j.status == "QUEUED"                                                # 답변은 이미 저장됨 — 검수는 비동기
        hermes_verify.execute(db, j)
        got = db.get(Message, m.message_id)
        hv = got.content_blocks["hermes_verification"]
        assert {k: hv[k] for k in ("verdict", "notes", "scope")} == {"verdict": "MISMATCH", "notes": "점검 주기 다름", "scope": "WEB"}
        dc = hv["double_check"]                                                   # 지시서 §9.2 단계 구분
        assert dc["gemini_initial"]["sources"] == 1 and dc["web_check"]["status"] == "NOT_RUN" and dc["independent"] is False
        assert dc["hermes_self_search"] == {"status": "NOT_REPORTED", "evidence": "HERMES_REPORT_UNVERIFIED"}
        assert got.content == "점검 주기는 6개월(웹)"
        assert "이중 검수" in prompts[0] and "web_check" in prompts[0] and "자체 웹검색" in prompts[0] and "저장하지" in prompts[0]


def test_hermes_mcp_exit_passes_web_results_but_drops_chips():
    """B: Hermes 출구는 웹 결과를 전달(이중 검수용), 검색 제안 칩만 제거. 다른 직원·관리자 경로(scrub/for_viewer)는 그대로 차단."""
    from app.harness import grounding_guard
    nested = {"items": [{"role": "assistant", "content": "그라운딩 본문", "content_blocks": {"evidence": {"web": {"results": [{"domain": "a.example"}]}}}}],
              "web": {"results": [1]}, "search_suggestions": ["<div>chip</div>"], "ok": 1}
    h = json.dumps(grounding_guard.scrub_for_hermes(nested), ensure_ascii=False)
    assert "그라운딩 본문" in h and "a.example" in h and "chip" not in h
    o = json.dumps(grounding_guard.scrub(nested), ensure_ascii=False)
    assert "그라운딩 본문" not in o and "chip" not in o


def test_hermes_web_check_tool_uses_sanitized_grounding(monkeypatch):
    from app.hermes_tools import WebCheckIn, web_check
    s = get_settings()
    for k, v in {"test_ai_enabled": True, "test_ai_gemini_api_key": "synthetic-key", "gemini_web_search_enabled": True}.items():
        monkeypatch.setattr(s, k, v)
    sent = []
    grounded = {"candidates": [{"content": {"parts": [{"text": "합성 요약"}]}, "groundingMetadata": {"webSearchQueries": ["q"],
                "groundingChunks": [{"web": {"uri": "https://vertexaisearch.cloud.google.com/x", "title": "maker.example"}}]}}]}
    monkeypatch.setattr(gemini_web, "TRANSPORT", httpx.MockTransport(lambda req: (sent.append(json.loads(req.content)), httpx.Response(200, json=grounded))[1]))
    with SessionLocal() as db:
        u = _user(db, "admin@demo.local")
        r = web_check(db, u.org_id, u, WebCheckIn(query="AFIAS-6 점검 주기 010-1234-5678"))
        assert r["status"] == "OK" and r["sources"] and "010-1234-5678" not in json.dumps(sent, ensure_ascii=False)
        db.rollback()


# ---------------------------------------------------------------- S-014 (Owner 원문 A18 §2.6~2.8 필수 회귀, 직접 에이전트 기준)
@pytest.fixture
def s014():
    sfx = uuid.uuid4().hex[:5].upper()
    with SessionLocal() as db:
        admin = _user(db, "admin@demo.local")
        org = admin.org_id
        new, similar, old = f"QX{sfx}AU480", f"QX{sfx}AU4800", f"QX{sfx}3100"
        for m in (new, similar, old):
            db.add(EquipmentModel(org_id=org, standard_name=m, manufacturer="합성", synonyms=[]))
        db.flush()
        mid = {m.standard_name: m.model_id for m in db.scalars(select(EquipmentModel).where(EquipmentModel.standard_name.in_((new, similar, old))))}
        name = f"합성S014병원{sfx}"
        base = Customer(org_id=org, canonical_name=name, region="시약"); twin = Customer(org_id=org, canonical_name=name, region="장비")
        db.add_all([base, twin]); db.flush()
        for i in range(7):   # 9대 보유 시약 거래처(기타 장비 7 + 교체 전 3100 + 승인된 AU480)
            db.add(Device(org_id=org, customer_id=base.customer_id, model=f"QX{sfx}ETC{i}", serial_no=f"S{sfx}E{i}", status="ACTIVE", attributes={}))
        db.add(Device(org_id=org, customer_id=base.customer_id, model_id=mid[old], model=old, serial_no=f"S{sfx}OLD", status="REPLACED", attributes={}))
        db.add(Device(org_id=org, customer_id=base.customer_id, model_id=mid[new], model=new, serial_no=f"S{sfx}NEW", status="ACTIVE", attributes={}))
        others = []
        for i in range(7):
            c = Customer(org_id=org, canonical_name=f"합성동일장비병원{sfx}{i}", region="합성"); db.add(c); db.flush(); others.append(c.customer_id)
            db.add(Device(org_id=org, customer_id=c.customer_id, model_id=mid[new], model=new, serial_no=f"S{sfx}O{i}", status="ACTIVE", attributes={}))
        sim = Customer(org_id=org, canonical_name=f"합성유사모델병원{sfx}", region="합성"); db.add(sim); db.flush()
        db.add(Device(org_id=org, customer_id=sim.customer_id, model_id=mid[similar], model=similar, serial_no=f"S{sfx}SIM", status="ACTIVE", attributes={}))
        db.commit()
        return {"base": str(base.customer_id), "twin": str(twin.customer_id), "new": new, "old": old, "similar_customer": str(sim.customer_id),
                "others": {str(x) for x in others}, "name": name}


def test_s014_selected_customer_carried_and_latest_model_same_device_hospitals(monkeypatch, s014):
    """S-014: 거래처 선택(동명 2곳 중 시약 거래처) → 교체 승인된 최신 모델 기준 동일 장비 병원 최대 5곳 — 다시 묻지 않음.
    모델 판단은 모의(MockTransport)로 고정하고, 서버가 보장해야 하는 것을 확인한다: ① 확정 거래처가 다음 대화의 모델 입력에 ID 로 이어짐
    ② 장비 목록이 교체 전 모델을 현재 장비로 주지 않음 ③ 동일 모델 검색이 유사 모델·기준 병원을 빼고 전체 후보를 돌려줌."""
    c = client_for("admin@demo.local")
    state = {}

    def step1(n, last):  # 1차 대화: 사용자가 '시약' 거래처를 골랐다 → 그 거래처 장비 조회
        return dm.call("list_devices", {"customer_id": s014["base"]}) if n == 1 else dm.text("생화학 장비는 교체된 최신 장비입니다.")
    dm.install(monkeypatch, "admin@demo.local", step1)
    sid, run1, b1 = dm.run(c, f"{s014['name']} 시약 거래처 장비 뭐야?")
    devs = [t for t in b1["evidence"]["direct_tools"] if t["tool"] == "list_devices"][0]["result"]["records"]
    cur = [d for d in devs if d["status"] == "ACTIVE" and d["model"] in (s014["new"], s014["old"])]
    assert [d["model"] for d in cur] == [s014["new"]]                             # 교체 전 3100 은 현재 장비 아님

    def step2(n, last):
        if n == 1:
            state["system"] = None
            return dm.call("search_devices_org", {"models": [s014["new"]], "exclude_customer_id": s014["base"], "limit": 50})
        state["last"] = last
        names = [r["customer"] for r in (last or {}).get("records", [])][:5]
        return dm.text("같은 장비 병원: " + ", ".join(names))
    seen = dm.install(monkeypatch, "admin@demo.local", step2)
    r = c.post("/api/v1/agent/runs", json={"session_id": sid, "text": "그럼 이 병원하고 같은 생화학장비 쓰는 병원 5군데 알려줘", "request_id": uuid.uuid4().hex})
    run2 = c.get(f"/api/v1/agent/runs/{r.json()['run_id']}").json()
    assert run2["status"] == "COMPLETED", run2
    sys_msg = seen[0]["messages"][0]["content"]
    assert f"customer_id={s014['base']}" in sys_msg and s014["twin"] not in sys_msg     # ① 확정 거래처가 ID 로 이어짐(동명 다른 거래처 아님)
    got = {x["customer_id"] for x in state["last"]["records"]}
    assert got == s014["others"]                                                   # ③ 전체 후보 7곳, 유사 모델·기준 병원 제외
    assert s014["similar_customer"] not in got and s014["base"] not in got
    answer = c.get(f"/api/sessions/{sid}/messages").json()["items"][-1]["content"]
    assert answer.count(",") == 4                                                  # 최대 5곳(모의 응답 기준)
