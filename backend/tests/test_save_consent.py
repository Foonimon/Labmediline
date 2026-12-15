"""지시서 §2(2026-12-16): 공용 지식 저장 승인 오판 방지 + 화면 버튼 승인(본인·해시·만료). 합성."""
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.db import SessionLocal
from app.harness import memory_tools as mt
from app.models import Agent, ChatSession, MemoryVersion, Message, User
from tests.conftest import client_for


def test_questions_and_holds_are_not_approval():
    for t in ("예상 비용은 얼마야?", "저장하면 누가 볼 수 있어?", "네트워크 상태부터 알려줘.", "그 내용은 더 설명해 줘.",
              "저장하지 말고 다시 찾아봐.", "아직 결정하지 않았어.", "네 근데 다른 것도 찾아봐", "저장할까?", ""):
        assert not mt.approved(t), t
    for t in ("응", "네", "예", "응, 저장해", "저장해", "저장해 줘", "네 저장해주세요", "ok", "좋아", "그래 저장하자", "DB에 저장해", "응 사내 DB에 저장해 주세요"):
        assert mt.approved(t), t


def _session_with_proposal(email, content, minutes=30):
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email))
        ag = db.scalar(select(Agent).where(Agent.user_id == u.user_id))
        s = ChatSession(agent_id=ag.agent_id, user_id=u.user_id, org_id=u.org_id, title="합성 저장 제안")
        db.add(s); db.flush()
        prop = {"proposal_id": str(uuid.uuid4()), "tool": "save_chat_knowledge", "target": "SHARED_KNOWLEDGE", "customer_id": None,
                "content": content, "content_hash": mt._hash("SHARED_KNOWLEDGE", None, content), "source_type": "CHAT", "source_urls": [],
                "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat(), "scope": "모든 직원 AI 검색"}
        db.add(Message(session_id=s.session_id, seq=1, role="user", content="이 내용 저장해줘"))
        db.add(Message(session_id=s.session_id, seq=2, role="assistant", content="사내 DB로 저장할까요?",
                       content_blocks={"evidence": {"direct_tools": [{"tool": "save_chat_knowledge", "status": "NEEDS_CONFIRMATION",
                                                                      "result": {"status": "NEEDS_CONFIRMATION", "records": [prop]}}]}}))
        db.commit()
        return str(s.session_id), prop


def test_button_approval_saves_exact_content_once_and_checks_owner_hash_expiry():
    tok = "합성버튼" + uuid.uuid4().hex[:6]
    sid, p = _session_with_proposal("staff.a@demo.local", f"{tok} 장비 예열 10분 후 측정")
    a, b = client_for("staff.a@demo.local"), client_for("staff.b@demo.local")
    url = f"/api/sessions/{sid}/save-proposals/{p['proposal_id']}"
    assert b.post(url, json={"decision": "APPROVE", "content_hash": p["content_hash"]}).status_code == 404     # 남의 대화 불가
    assert a.post(url, json={"decision": "APPROVE", "content_hash": "0" * 64}).status_code == 409             # 화면 내용과 다르면 거부
    r = a.post(url, json={"decision": "APPROVE", "content_hash": p["content_hash"]})
    assert r.status_code == 200 and r.json()["status"] == "APPROVED"
    again = a.post(url, json={"decision": "APPROVE", "content_hash": p["content_hash"]}).json()
    assert again["already"] is True                                                                              # 두 번 저장 안 함
    with SessionLocal() as db:
        rows = list(db.scalars(select(MemoryVersion).where(MemoryVersion.summary.like(f"%{tok}%"))))
        assert len(rows) == 1 and rows[0].subject_type == "CHAT_KNOWLEDGE"
        from app.models import AuditLog
        log = db.scalar(select(AuditLog).where(AuditLog.action == "knowledge_save.decide", AuditLog.target_id == p["proposal_id"]))
        d = log.detail
        assert log.status == "APPROVED" and d["content_hash"] == p["content_hash"] and d["via"] == "BUTTON" and d["approver"] and d["expires_at"]
    sid2, p2 = _session_with_proposal("staff.a@demo.local", f"{tok} 만료 제안", minutes=-1)
    r = a.post(f"/api/sessions/{sid2}/save-proposals/{p2['proposal_id']}", json={"decision": "APPROVE", "content_hash": p2["content_hash"]})
    assert r.status_code == 409                                                                                   # 30분 지나면 저장 안 함
    sid3, p3 = _session_with_proposal("staff.a@demo.local", f"{tok} 거절 제안")
    assert a.post(f"/api/sessions/{sid3}/save-proposals/{p3['proposal_id']}", json={"decision": "REJECT", "content_hash": p3["content_hash"]}).json()["status"] == "REJECTED"
    with SessionLocal() as db:
        assert db.scalar(select(MemoryVersion).where(MemoryVersion.summary.like(f"%{tok} 거절%"))) is None


def test_web_content_cannot_bypass_via_other_save_tools():
    """지시서 §2: 웹 검색을 한 실행에서는 거래처 메모·개인 기억·업무 기록·업무 활동 도구로 저장 불가(웹 저장 제안·Hermes 검수 경로로만)."""
    from app.harness import tools
    from app.security import allowed_customer_ids
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        ctx = tools.ToolContext(db=db, user=u, allowed=allowed_customer_ids(db, u), trace_id="t-" + uuid.uuid4().hex)
        ctx.trace = [{"tool": "web_search", "status": "OK"}]
        from app.harness import memory_tools as m, work_tools as w
        cid = next(iter(ctx.allowed))
        assert w.save_customer_note(ctx, w.SaveCustomerNoteIn(customer_id=cid, content="웹에서 본 내용"))["error"] == "WEB_CONTENT"
        assert m.web_context(ctx, include_prev=False) is True
        assert w.update_work_record(ctx, w.UpdateWorkRecordIn.model_construct())["error"] == "WEB_CONTENT"
        assert w.record_activity(ctx, w.RecordActivityIn.model_construct())["error"] == "WEB_CONTENT"
        db.rollback()
