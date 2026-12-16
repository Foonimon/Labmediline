"""REC-01(AF-01·AF-13) 권한·웹 데이터 보호 경계 — 합성 데이터, 외부 호출 없음(Gemini·Hermes 모의).
전 직원 전체 거래처 접근(Owner 2026-12-07)은 조직 간 격리·비활성 계정·개인 세션·기억 보호를 없애지 않는다.
웹 자료는 직원의 명시적 승인(서버 확인) → Hermes 검수 대기 → 통과분만 반영. 권한이 줄면 이전 답변·맥락이 외부 모델로 다시 나가지 않는다."""
import uuid
from datetime import date

from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.harness import direct_agent, memory_tools as mt, tools, visit_prep
from app.models import Agent, AgentMemory, ChatSession, Customer, CustomerNote, Message, Org, User, WorkJob
from app.security import allowed_customer_ids


def _user(db, email):
    return db.scalar(select(User).where(User.email == email))


def test_approval_reply_must_be_explicit():
    for t in ("응, 저장해줘", "네", "저장 부탁해", "ok 저장", "그래"):
        assert mt.approved(t), t
    for t in ("아니, 저장하지 마", "다음", "취소", "괜찮아요", "저장 안 해도 돼", "", "no"):
        assert not mt.approved(t), t


def test_all_staff_access_keeps_org_isolation(monkeypatch):
    monkeypatch.setattr(get_settings(), "all_staff_all_customers", True)
    with SessionLocal() as db:
        u = _user(db, "staff.b@demo.local")
        other = Org(name="합성 타 조직")
        db.add(other); db.flush()
        foreign = Customer(org_id=other.org_id, canonical_name="합성 타조직 거래처")
        db.add(foreign); db.flush()
        allowed = allowed_customer_ids(db, u)
        assert foreign.customer_id not in allowed and allowed
        assert all(db.get(Customer, c).org_id == u.org_id for c in allowed)
        ctx = tools.ToolContext(db=db, user=u, allowed=allowed, trace_id="t")
        assert visit_prep.prepare(ctx, foreign.customer_id, date.today())["status"] == "DENIED"
        db.rollback()


def test_history_and_context_drop_answers_for_revoked_customers():
    """권한 회수 후: 그 거래처 조회 결과에 근거한 이전 답변·확인 거래처 맥락은 외부 모델 입력에서 빠진다."""
    with SessionLocal() as db:
        u = _user(db, "staff.a@demo.local")
        cid = str(db.scalar(select(Customer.customer_id).where(Customer.org_id == u.org_id).limit(1)))
        ag = db.scalar(select(Agent).where(Agent.user_id == u.user_id))
        s = ChatSession(agent_id=ag.agent_id, user_id=u.user_id, org_id=u.org_id, title="합성 REC-01",
                        context={"confirmed_customers": [{"customer_id": cid, "name": "합성 거래처"}]})
        db.add(s); db.flush()
        blocks = {"evidence": {"direct_tools": [{"tool": "list_devices", "args": {"customer_id": cid}, "status": "OK",
                                                 "result": {"records": [{"customer_id": cid, "serial_no": "SYN-REVOKED-1"}]}}]}}
        db.add_all([Message(session_id=s.session_id, seq=1, role="user", content="그 거래처 장비?"),
                    Message(session_id=s.session_id, seq=2, role="assistant", content="S/N SYN-REVOKED-1", content_blocks=blocks),
                    Message(session_id=s.session_id, seq=3, role="assistant", content="합성 일반 답변")])
        um = Message(session_id=s.session_id, seq=4, role="user", content="다음")
        db.add(um); db.flush()
        kept = direct_agent.history(db, s, um, 0, {uuid.UUID(cid)})
        assert any("SYN-REVOKED-1" in m["content"] for m in kept)
        cut = direct_agent.history(db, s, um, 0, set())
        txt = " ".join(m["content"] for m in cut)
        assert "SYN-REVOKED-1" not in txt and direct_agent.REVOKED_NOTE in txt and "합성 일반 답변" in txt
        assert cid in direct_agent.confirmed_context(s, {uuid.UUID(cid)}) and direct_agent.confirmed_context(s, set()) == ""
        db.add(Message(session_id=s.session_id, seq=5, role="assistant", content="합성 웹 근거 본문",
                       content_blocks={"evidence": {"web": {"results": [{"url": "https://a.example"}]}}}))
        um2 = Message(session_id=s.session_id, seq=6, role="user", content="다음")
        db.add(um2); db.flush()
        assert "합성 웹 근거 본문" in " ".join(m["content"] for m in direct_agent.history(db, s, um2, 0, None))           # Gemini 그대로
        other = " ".join(m["content"] for m in direct_agent.history(db, s, um2, 0, None, web_ok=False))                # 다른 제공자
        assert "합성 웹 근거 본문" not in other and direct_agent.WEB_OTHER_PROVIDER_NOTE in other
        db.rollback()


def test_personal_memory_is_per_staff():
    with SessionLocal() as db:
        a, b = _user(db, "staff.a@demo.local"), _user(db, "staff.b@demo.local")
        bag = db.scalar(select(Agent).where(Agent.user_id == b.user_id))
        tok = "합성B개인기억" + uuid.uuid4().hex[:6]
        db.add(AgentMemory(agent_id=bag.agent_id, content=tok)); db.flush()
        aag = db.scalar(select(Agent).where(Agent.user_id == a.user_id))
        s = ChatSession(agent_id=aag.agent_id, user_id=a.user_id, org_id=a.org_id, title="합성")
        db.add(s); db.flush()
        assert tok not in direct_agent.memory_context(db, a, s)[0]
        sb = ChatSession(agent_id=bag.agent_id, user_id=b.user_id, org_id=b.org_id, title="합성")
        db.add(sb); db.flush()
        assert tok in direct_agent.memory_context(db, b, sb)[0]
        db.rollback()


def test_pending_and_others_unapproved_notes_hidden_in_visit_prep():
    """Hermes 검수 대기(비활성)·남의 팀장 승인 대기 메모는 방문 준비에 안 보이고, 승인·기존 공용·본인 제안만 보인다."""
    with SessionLocal() as db:
        a, b = _user(db, "staff.a@demo.local"), _user(db, "staff.b@demo.local")
        cust = Customer(org_id=a.org_id, canonical_name="합성 메모 거래처 " + uuid.uuid4().hex[:5])
        db.add(cust); db.flush()
        mk = lambda who, st, act, text: CustomerNote(org_id=a.org_id, customer_id=cust.customer_id, content=text, created_by=who.user_id,
                                                      status=st, active=act)
        db.add_all([mk(b, "PROPOSED", False, "B 웹 검수 대기"), mk(b, "PROPOSED", True, "B 팀장 승인 대기"),
                    mk(b, "REJECTED", False, "B 검수 불일치"), mk(b, "APPROVED", True, "B 승인됨"), mk(a, "PROPOSED", True, "A 본인 제안")])
        db.flush()
        ctx = tools.ToolContext(db=db, user=a, allowed={cust.customer_id}, trace_id="t")
        got = {n["content"] for n in visit_prep.prepare(ctx, cust.customer_id, date.today()).get("notes", [])}
        assert got == {"B 승인됨", "A 본인 제안"}
        db.rollback()


def test_delegation_not_sent_for_inactive_staff_or_foreign_session(monkeypatch):
    from app import hermes_bridge
    called = []
    monkeypatch.setattr(hermes_bridge, "delegate", lambda *a, **k: called.append(1) or {"answer": "x", "masked": 0})
    with SessionLocal() as db:
        a, b = _user(db, "staff.a@demo.local"), _user(db, "staff.b@demo.local")
        bag = db.scalar(select(Agent).where(Agent.user_id == b.user_id))
        sb = ChatSession(agent_id=bag.agent_id, user_id=b.user_id, org_id=b.org_id, title="합성 B 세션")
        db.add(sb); db.flush()
        j = WorkJob(org_id=a.org_id, kind="HERMES_DELEGATE", ref_id=uuid.uuid4(), idempotency_key="t-rec01-" + uuid.uuid4().hex,
                    user_id=a.user_id, session_id=sb.session_id, status="RUNNING", attempts=1, max_attempts=1, checkpoint={"question": "합성"})
        db.add(j); db.flush()
        mt.execute_delegate(db, j)                                   # A 의 위임인데 B 의 세션 → 보내지 않음
        assert not called
    with SessionLocal() as db:
        a = _user(db, "staff.a@demo.local")
        aag = db.scalar(select(Agent).where(Agent.user_id == a.user_id))
        sa = ChatSession(agent_id=aag.agent_id, user_id=a.user_id, org_id=a.org_id, title="합성 A 세션")
        db.add(sa); db.flush()
        a.active = False
        j = WorkJob(org_id=a.org_id, kind="HERMES_DELEGATE", ref_id=uuid.uuid4(), idempotency_key="t-rec01-" + uuid.uuid4().hex,
                    user_id=a.user_id, session_id=sa.session_id, status="RUNNING", attempts=1, max_attempts=1, checkpoint={"question": "합성"})
        db.add(j); db.flush()
        mt.execute_delegate(db, j)                                   # 비활성 계정 → 보내지 않음
        assert not called
        a = db.get(User, a.user_id)
        a.active = True
        db.commit()


def test_write_tools_inventory_reviewed_for_rec01():
    """새 쓰기 도구가 생기면 이 목록과 함께 REC-01 보호(권한 범위·승인·감사) 검토를 거치게 한다."""
    assert direct_agent.WRITE_TOOLS == {"apply_schedule", "draft_master_change", "submit_master_change", "propose_record_registration",
                                        "classify_attachment", "save_customer_note", "update_work_record", "record_activity",
                                        "link_record_material", "register_asset_holding", "save_personal_memory", "save_web_finding",
                                        "save_chat_knowledge", "save_work_record", "register_record", "answer_question", "ask_colleague",
                                        # 지시서 2026-12-16 검토: 콜 등록(거래처 권한 범위 검사·감사)·콜 갱신(접수자·담당자·관리자·팀장만, 개정 확인, 감사)
                                        # · 문서 파일(본인만 내려받기, 조회하지 않은 기록 번호 거부, DB 미등록, 감사)
                                        "register_call", "update_call", "make_document", "generate_image"}


def test_tool_schemas_are_gemini_compatible():
    """2026-12-16 운영 사고(GEMINI_HTTP_400): make_document 의 표 칸이 anyOf + additionalProperties:true(속성 없는 object)로 나가
    Gemini 가 요청 전체를 거부 → 모든 직원 채팅 실패. 모델에 보내는 도구 스키마는 운영에서 검증된 구성만 쓴다:
    anyOf 금지(선택값은 type 배열), additionalProperties 는 false 또는 스키마(dict)만, 중첩 object 는 properties 나 값 스키마를 가진다."""
    from app.harness import direct_agent

    def walk(x, path):
        if isinstance(x, dict):
            assert "anyOf" not in x and "oneOf" not in x and "allOf" not in x, f"{path}: anyOf/oneOf/allOf"
            assert x.get("additionalProperties") is not True, f"{path}: additionalProperties true"
            # 같은 날 2차 원인: 'title' 이라는 이름의 필드가 축소 과정에서 지워져 required 만 남음 → 'requires unspecified property'
            missing = [r for r in x.get("required") or [] if r not in (x.get("properties") or {})]
            assert not missing, f"{path}: required 에 있으나 properties 에 없음 {missing}"
            t = x.get("type")
            if (t == "object" or (isinstance(t, list) and "object" in t)) and "." in path:
                assert x.get("properties") or isinstance(x.get("additionalProperties"), dict), f"{path}: 속성 없는 중첩 object"
            for k, v in x.items():
                walk(v, f"{path}.{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, f"{path}[{i}]")
    specs = direct_agent.tool_specs(direct_agent.READ_TOOLS + ["apply_schedule"])
    assert {s["name"] for s in specs} >= {"make_document", "make_chart", "register_call", "generate_image"}
    for s in specs:
        walk(s["schema"], s["name"])


def test_compact_schema_keeps_fields_named_title():
    """compact_schema 는 메타데이터 title 만 지우고, 'title'·'default' 같은 이름의 필드는 보존해야 한다(2026-12-16 운영 400)."""
    from app.harness import tools

    def names(x, acc, path=""):
        if isinstance(x, dict):
            if isinstance(x.get("properties"), dict):
                acc[path] = set(x["properties"])
            for k, v in x.items():
                names(v, acc, f"{path}/{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                names(v, acc, f"{path}[{i}]")
        return acc
    for n, (m, _, _) in (tools.REGISTRY | tools.LIVE_REGISTRY).items():
        raw = m.model_json_schema()
        assert names(raw, {}) == names(tools.compact_schema(raw), {}), n
    reg = tools.compact_schema(tools.REGISTRY["register_call"][0].model_json_schema())
    assert "title" in reg["properties"] and "title" in reg["required"]
