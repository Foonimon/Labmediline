"""Owner 2026-12-08: 직원 직접 등록 SR 즉시 사내 DB + 관리자·팀장 수정, 대화 내용 사내 DB 저장. 합성 데이터, 외부 호출 없음."""
import uuid

from sqlalchemy import func, select

from app.db import SessionLocal
from app.harness import memory_tools as mt, tools
from app.models import Agent, AgentRun, AuditLog, ChatSession, MemoryVersion, Message, ServiceReport, User, UserPracticeRole
from tests.conftest import client_for
from tests.test_h01_s014 import scenario  # noqa: F401
from tests.test_rec04_records import _direct_report


def _u(db, email):
    return db.scalar(select(User).where(User.email == email))


def test_direct_sr_editable_by_admin_and_team_lead_not_staff(scenario):
    d, staff, admin = scenario
    a = _direct_report(d, staff, "합성 수정 전 증상")
    rid = a["report_id"]
    det = admin.get(f"/api/reports/{rid}").json()
    assert det["direct_registration"] and det["editable"] is True and det["revision"] >= 1
    # Owner 2026-12-11 결정 변경: 모든 직원이 서비스리포트를 직접 수정(이전: 관리자·팀장만). 수정 가능 표시만 확인하고 실제 수정은 아래 흐름 유지.
    assert staff.get(f"/api/reports/{rid}").json()["editable"] is True
    r = admin.put(f"/api/reports/{rid}", json={"expected_revision": det["revision"], "symptom": "합성 수정 후 증상", "action": "합성 부품 교체", "reason": "오기 정정"})
    assert r.status_code == 200, r.text
    assert r.json()["symptom"] == "합성 수정 후 증상" and r.json()["revision"] == det["revision"] + 1
    stale = admin.put(f"/api/reports/{rid}", json={"expected_revision": det["revision"], "symptom": "y", "reason": "늦은 수정"})
    assert stale.status_code == 409                                                                  # 동시 수정 방지
    with SessionLocal() as db:
        aud = db.scalar(select(AuditLog).where(AuditLog.action == "report.edit", AuditLog.target_id == rid))
        assert aud.detail["changed"]["symptom"] == {"before": "합성 수정 전 증상", "after": "합성 수정 후 증상"} and aud.detail["reason"] == "오기 정정"
        mv = db.scalars(select(MemoryVersion).where(MemoryVersion.subject_type == "SERVICE_REPORT", MemoryVersion.subject_id == uuid.UUID(rid))
                        .order_by(MemoryVersion.version)).all()
        assert len(mv) == 2 and "수정 전" in mv[0].summary and "부품 교체" in mv[1].summary                  # 이전 버전 보존
        lead = db.scalar(select(User).where(User.org_id == db.get(ServiceReport, uuid.UUID(rid)).org_id, User.role == "STAFF"))
        db.add(UserPracticeRole(org_id=lead.org_id, user_id=lead.user_id, role="TEAM_LEAD", granted_by=lead.user_id))
        db.commit()
        lead_email = lead.email
    from tests.test_h01_s014 import PW
    from fastapi.testclient import TestClient
    from app.main import app
    lc = TestClient(app)
    assert lc.post("/api/auth/login", json={"email": lead_email, "password": PW}).status_code == 200
    lc.headers.update({"X-Requested-With": "labmediline"})
    cur = lc.get(f"/api/reports/{rid}").json()
    assert cur["editable"] is True
    assert lc.put(f"/api/reports/{rid}", json={"expected_revision": cur["revision"], "outcome": "합성 팀장 정정", "reason": "팀장 확인"}).status_code == 200


def test_sync_existing_direct_reports_is_idempotent(scenario):
    d, staff, admin = scenario
    a = _direct_report(d, staff, "합성 동기화 대상")
    with SessionLocal() as db:   # 12-08 이전 등록분처럼 공용 기억이 없는 상태
        db.query(MemoryVersion).filter(MemoryVersion.subject_id == uuid.UUID(a["report_id"])).delete()
        db.commit()
    assert staff.post("/api/reports/direct/sync").status_code == 403
    for _ in range(2):
        r = admin.post("/api/reports/direct/sync")
        assert r.status_code == 200 and r.json()["reports"] >= 1
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(MemoryVersion).where(MemoryVersion.subject_id == uuid.UUID(a["report_id"]))) == 1


def _session_msg(email, role, content, blocks=None):
    with SessionLocal() as db:
        u = _u(db, email)
        ag = db.scalar(select(Agent).where(Agent.user_id == u.user_id))
        s = ChatSession(agent_id=ag.agent_id, user_id=u.user_id, org_id=u.org_id, title="합성 지식")
        db.add(s); db.flush()
        m = Message(session_id=s.session_id, seq=1, role=role, content=content, content_blocks=blocks)
        db.add(m); db.commit()
        return str(m.message_id)


def test_chat_knowledge_save_list_edit_delete_and_search():
    tok = "합성사내지식" + uuid.uuid4().hex[:6]
    mid = _session_msg("staff.a@demo.local", "assistant", f"{tok} 장비 예열은 30분")
    a, b, adm = client_for("staff.a@demo.local"), client_for("staff.b@demo.local"), client_for("admin@demo.local")
    assert b.post("/api/knowledge/from-message", json={"message_id": mid}).status_code == 404        # 남의 대화
    r = a.post("/api/knowledge/from-message", json={"message_id": mid, "content": f"{tok} 장비 예열은 30분 필요"})
    assert r.status_code == 200
    kid, ver = r.json()["knowledge_id"], r.json()["version"]
    assert a.post("/api/knowledge/from-message", json={"message_id": mid, "content": f"{tok} 장비 예열은 30분 필요"}).json()["knowledge_id"] == kid   # 재시도 1건
    web = _session_msg("staff.a@demo.local", "assistant", "웹 답", {"evidence": {"web": {"results": [{"url": "https://a.example"}]}}})
    assert a.post("/api/knowledge/from-message", json={"message_id": web}).status_code == 409        # 웹 근거 답변 거부
    assert any(x["knowledge_id"] == kid for x in b.get("/api/knowledge", params={"q": tok}).json()["items"])   # 모든 직원 열람
    assert b.put(f"/api/knowledge/{kid}", json={"content": "남이 수정", "expected_version": ver}).status_code == 403
    e = a.put(f"/api/knowledge/{kid}", json={"content": f"{tok} 장비 예열은 40분 필요", "expected_version": ver})
    assert e.status_code == 200 and e.json()["version"] == ver + 1
    assert adm.put(f"/api/knowledge/{kid}", json={"content": "x" * 3, "expected_version": ver}).status_code == 409   # 오래된 버전
    with SessionLocal() as db:
        u = _u(db, "staff.b@demo.local")
        ctx = tools.ToolContext(db=db, user=u, allowed=set(), trace_id="t")
        found = mt.search_shared_knowledge(ctx, mt.SearchSharedKnowledgeIn(query=tok))["records"]
        assert [x["summary"] for x in found] == [f"{tok} 장비 예열은 40분 필요"] and found[0]["kind"] == "직원 대화 저장 지식"   # 최신만
    assert a.delete(f"/api/knowledge/{kid}?expected_version={ver + 1}").status_code == 403          # 삭제는 관리자·팀장
    assert adm.delete(f"/api/knowledge/{kid}?expected_version={ver + 1}").status_code == 200
    assert not [x for x in b.get("/api/knowledge", params={"q": tok}).json()["items"] if x["knowledge_id"] == kid]
    with SessionLocal() as db:
        ctx = tools.ToolContext(db=db, user=_u(db, "staff.b@demo.local"), allowed=set(), trace_id="t")
        assert mt.search_shared_knowledge(ctx, mt.SearchSharedKnowledgeIn(query=tok))["status"] == "EMPTY"
        assert db.scalar(select(func.count()).select_from(MemoryVersion).where(MemoryVersion.subject_id == uuid.UUID(kid))) == 3   # 이력 보존


def test_save_chat_knowledge_tool_from_conversation():
    tok = "합성도구지식" + uuid.uuid4().hex[:6]
    with SessionLocal() as db:
        u = _u(db, "staff.a@demo.local")
        ag = db.scalar(select(Agent).where(Agent.user_id == u.user_id))
        s = ChatSession(agent_id=ag.agent_id, user_id=u.user_id, org_id=u.org_id, title="합성")
        db.add(s); db.flush()
        m = Message(session_id=s.session_id, seq=1, role="user", content="이 내용 사내 DB에 저장해"); db.add(m); db.flush()
        run = AgentRun(org_id=u.org_id, agent_id=ag.agent_id, user_id=u.user_id, session_id=s.session_id, user_message_id=m.message_id,
                       request_id=uuid.uuid4().hex, status="RUNNING", policy_version="t", prompt_version="t", provider="test_gemini",
                       trace_id="trace-" + uuid.uuid4().hex)
        db.add(run); db.flush()
        ctx = tools.ToolContext(db=db, user=u, allowed=set(), trace_id=run.trace_id, calendar_run_id=run.run_id)   # 채팅 실행과 같은 연결
        r = tools.execute(ctx, "save_chat_knowledge", {"content": f"{tok} 분기 점검 체크리스트 5항목"})
        assert r["status"] == "NEEDS_CONFIRMATION" and r["records"][0]["content"].startswith(tok)   # 지시서 §2: 먼저 내용을 보여 주는 제안
        assert mt.search_shared_knowledge(ctx, mt.SearchSharedKnowledgeIn(query=tok))["status"] == "EMPTY"
        a = Message(session_id=s.session_id, seq=2, role="assistant", content="사내 DB로 저장할까요?",
                    content_blocks={"evidence": {"direct_tools": [{"tool": "save_chat_knowledge", "status": r["status"], "result": r}]}})
        m2 = Message(session_id=s.session_id, seq=3, role="user", content="응, 저장해"); db.add_all([a, m2]); db.flush()
        run.user_message_id = m2.message_id; db.flush()
        r2 = tools.execute(ctx, "save_chat_knowledge", {"content": "다르게 바뀐 내용"})
        assert r2["status"] == "OK" and r2["records"][0]["content"].startswith(tok)                 # 저장은 제안 내용 그대로
        assert mt.search_shared_knowledge(ctx, mt.SearchSharedKnowledgeIn(query=tok))["total_count"] == 1
        db.rollback()


def test_direct_sr_pdf_available(scenario):
    """Owner 2026-12-08: 직원 직접 등록 SR 도 사내 DB 이므로 PDF 를 열 수 있다(이전 409 제거)."""
    d, staff, admin = scenario
    a = _direct_report(d, staff, "합성 PDF 대상")
    r = staff.get(f"/api/reports/{a['report_id']}/pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
