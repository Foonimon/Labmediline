"""v2.4 (Owner 2026-12-15): 직원 채팅 세션 유지 + 한도 근처에서 오래된 대화를 버리지 않고 요약 압축, 요약은 세션 맥락에 저장(화면 표시). 합성."""
import json

import httpx

from app.config import get_settings
from app.db import SessionLocal
from app.harness import compaction, direct_agent
from app.models import Message
from tests.test_owner_20261207 import _session_with


def test_old_turns_are_summarized_not_dropped_and_kept_in_session(monkeypatch):
    monkeypatch.setattr(get_settings(), "test_ai_enabled", False)
    pairs = [(("user", "assistant")[i % 2], f"턴{i} 합성병원{i} 장비 BS-{i:03d} " + "다" * 2000) for i in range(30)]
    with SessionLocal() as db:
        _, s, um = _session_with(db, "staff.a@demo.local", pairs)
        monkeypatch.setattr(get_settings(), "chat_agent_history_max_chars", 20_000)
        h = direct_agent.history(db, s, um, 0)
        summ = s.context["summary"]
        assert summ["method"] == "EXTRACT" and summ["covered"] > 0 and summ["times"] == 1       # 모델 없음 → 핵심 발췌(버리지 않음)
        assert h[0]["content"].startswith("[이전 대화 요약") and "턴0" in h[0]["content"] and h[-1]["content"].startswith("턴29")
        assert sum(len(x["content"]) for x in h) <= 20_000 and "생략됨" not in h[0]["content"]
        assert db.query(Message).filter(Message.session_id == s.session_id).count() == 31           # 원문은 DB 그대로
        h2 = direct_agent.history(db, s, um, 0)                                                    # 한도 안이면 다시 요약하지 않음
        assert s.context["summary"]["times"] == 1 and h2[0]["content"] == h[0]["content"]
        seq = um.seq
        for i in range(30, 40):                                                                   # 대화가 더 쌓이면 이전 요약 + 새 부분을 다시 압축
            seq += 1
            db.add(Message(session_id=s.session_id, seq=seq, role=("user", "assistant")[i % 2], content=f"턴{i} " + "라" * 2000))
        um2 = Message(session_id=s.session_id, seq=seq + 1, role="user", content="다음")
        db.add(um2); db.flush()
        h3 = direct_agent.history(db, s, um2, 0)
        s2 = s.context["summary"]
        assert s2["times"] == 2 and s2["covered"] > summ["covered"] and s2["upto_seq"] > summ["upto_seq"] and "턴0" in s2["text"]
        assert h3[-1]["content"] == "다음" or h3[-1]["content"].startswith("턴")
        db.rollback()


def test_model_summary_used_when_available(monkeypatch):
    s = get_settings()
    for k, v in {"test_ai_enabled": True, "test_ai_gemini_api_key": "synthetic-key", "chat_agent_history_max_chars": 20_000,
                 "gemini_daily_budget_usd": 0}.items():
        monkeypatch.setattr(s, k, v)
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "- 합성병원0 BS-000 점검 요청, 후속 방문 약속"}}]})
    monkeypatch.setattr(compaction, "TRANSPORT", httpx.MockTransport(handler))
    pairs = [(("user", "assistant")[i % 2], f"턴{i} " + "마" * 2000) for i in range(30)]
    with SessionLocal() as db:
        _, sess, um = _session_with(db, "staff.a@demo.local", pairs)
        h = direct_agent.history(db, sess, um, 0)
        assert sess.context["summary"]["method"] == "MODEL" and "후속 방문 약속" in h[0]["content"]
        assert seen and "원문에 없는 내용 금지" in seen[0]["messages"][0]["content"]
        db.rollback()


def test_summary_refs_and_invalidation_on_scope_knowledge_report_web(monkeypatch):
    """지시서 §8.1: 요약에 원문 범위·거래처·웹 여부·공용 지식 버전·리포트 개정 연결. 권한 회수·지식 수정·리포트 개정·웹 불가 제공자 전환 시
    요약 무효화 후 현재 권한·표지 적용 원문으로 재구성. §8.2: 수정된 공용 지식에 근거한 이전 답에는 표지. 합성."""
    import uuid as _uuid
    from sqlalchemy import select
    from app import chat_knowledge
    from app.models import Customer, MemoryVersion, ServiceReport
    monkeypatch.setattr(get_settings(), "test_ai_enabled", False)
    monkeypatch.setattr(get_settings(), "chat_agent_history_max_chars", 20_000)
    with SessionLocal() as db:
        u, s, um = _session_with(db, "staff.a@demo.local", [])
        cs = list(db.scalars(select(Customer).where(Customer.org_id == u.org_id).limit(2)))
        rep = db.scalar(select(ServiceReport).where(ServiceReport.org_id == u.org_id).limit(1))
        kid = _uuid.uuid4()
        db.add(MemoryVersion(org_id=u.org_id, subject_type=chat_knowledge.TYPE, subject_id=kid, version=1, summary="합성 공용 지식 v1", approved_by=u.user_id))
        db.flush()
        ev = {"evidence": {"direct_tools": [
            {"tool": "resolve_customer", "result": {"status": "OK", "records": [{"customer_id": str(cs[0].customer_id)}]}},
            {"tool": "get_service_report", "result": {"status": "OK", "records": [{"report_id": str(rep.report_id)}]}},
            {"tool": "search_shared_knowledge", "result": {"status": "OK", "records": [
                {"knowledge_id": str(kid), "subject_type": chat_knowledge.TYPE, "version": 1, "summary": "합성 공용 지식 v1"}]}}]}}
        web = {"evidence": {"web": {"provider": "gemini_google_search", "status": "OK", "results": [{"url": "https://example.invalid/a", "domain": "example.invalid"}]}}}
        seq = um.seq
        for i in range(30):
            seq += 1
            role = ("user", "assistant")[i % 2]
            blocks = ev if i == 1 else web if i == 3 else None
            db.add(Message(session_id=s.session_id, seq=seq, role=role, content=f"턴{i} " + ("웹근거답 " if i == 3 else "") + "바" * 2000, content_blocks=blocks))
        um2 = Message(session_id=s.session_id, seq=seq + 1, role="user", content="다음")
        db.add(um2)
        db.flush()
        allowed = {c.customer_id for c in cs}
        direct_agent.history(db, s, um2, 0, allowed)
        summ = s.context["summary"]
        r = summ["refs"]
        assert r["customers"] == [str(cs[0].customer_id)] and r["reports"] == [str(rep.report_id)] and r["web"] is True
        assert r["knowledge"] == {f"{chat_knowledge.TYPE}:{kid}": 1} and r["report_revisions"] == {str(rep.report_id): rep.revision}
        assert r["knowledge_state"] == {f"{chat_knowledge.TYPE}:{kid}": "v1"}
        assert r["from_seq"] <= um.seq + 2 and r["upto_seq"] == summ["upto_seq"] and "웹근거답" in summ["text"]
        assert direct_agent.history(db, s, um2, 0, allowed) and s.context["summary"]["times"] == 1          # 바뀐 것 없으면 그대로
        # 웹 근거를 받을 수 없는 제공자 → 요약 버리고 웹 답은 표지로 바꾼 원문에서 재구성
        h = direct_agent.history(db, s, um2, 0, allowed, web_ok=False)
        s2 = s.context["summary"]
        assert s2["invalidated"][-1]["reason"] == "WEB_NOT_ALLOWED_FOR_PROVIDER" and "웹근거답" not in s2["text"] and s2["refs"]["web"] is False
        assert "웹근거답" not in h[0]["content"]
        # 공용 지식 수정 → 재구성 + 근거로 쓴 이전 답에 표지(§8.2)
        db.add(MemoryVersion(org_id=u.org_id, subject_type=chat_knowledge.TYPE, subject_id=kid, version=2, summary="합성 공용 지식 v2", approved_by=u.user_id))
        db.flush()
        direct_agent.history(db, s, um2, 0, allowed, web_ok=False)
        s4 = s.context["summary"]
        assert s4["invalidated"][-1]["reason"] == "KNOWLEDGE_CHANGED" and "수정·삭제됨" in s4["text"]
        assert s4["refs"]["knowledge_state"] == {f"{chat_knowledge.TYPE}:{kid}": "v2"}
        direct_agent.history(db, s, um2, 0, allowed, web_ok=False)                                     # 재구성 뒤에는 다시 무효화하지 않음(매 턴 재요약 방지)
        assert s.context["summary"]["times"] == s4["times"] and len(s.context["summary"]["invalidated"]) == len(s4["invalidated"])
        # 리포트 개정 → 재구성
        rep.revision += 1
        db.flush()
        direct_agent.history(db, s, um2, 0, allowed, web_ok=False)
        s5 = s.context["summary"]
        assert s5["invalidated"][-1]["reason"] == "REPORT_REVISED" and s5["refs"]["report_revisions"][str(rep.report_id)] == rep.revision
        # 권한 회수 → 그 거래처 근거 답은 생략 표지로, 요약 재구성(그 거래처 ID 없음)
        direct_agent.history(db, s, um2, 0, {cs[1].customer_id}, web_ok=False)
        s3 = s.context["summary"]
        assert s3["invalidated"][-1]["reason"] == "SCOPE_CHANGED" and s3["refs"]["customers"] == [] and "턴1 " not in s3["text"]
        assert db.query(Message).filter(Message.session_id == s.session_id).count() == 32               # 원문은 그대로
        db.rollback()


def test_extract_keeps_follow_up_in_long_message():
    """지시서 §8.1: 장문 앞부분만 자르지 않는다 — 뒤쪽의 후속 업무·날짜·기록 번호 문장도 발췌."""
    long = "합성 설명 " * 120 + "SR-0042 건은 다음 주 화요일 재방문 예정입니다. " + "기타 " * 200 + "마지막 문장."
    out = compaction._extract(None, [{"role": "assistant", "content": long}])
    assert "SR-0042" in out and "재방문 예정" in out and "마지막 문장." in out and len(out) < 900


def test_inbox_shared_memory_linked_to_latest_version():
    """지시서 §8.2: 이미 세션에 전달된 공용 기억 — 개정되면 최신 내용·표지, 삭제되면 사용 안 함, 리포트 수정되면 최신 확인 표지."""
    import uuid as _uuid
    from sqlalchemy import select
    from app import chat_knowledge
    from app.harness import freshness
    from app.models import MemoryVersion, Outbox, ServiceReport, SessionInbox
    with SessionLocal() as db:
        u, s, um = _session_with(db, "staff.a@demo.local", [])
        rep = db.scalar(select(ServiceReport).where(ServiceReport.org_id == u.org_id).limit(1))
        k1, k2 = _uuid.uuid4(), _uuid.uuid4()
        rows = []
        for kid, txt in ((k1, "합성 지식 A v1"), (k2, "합성 지식 B v1")):
            db.add(MemoryVersion(org_id=u.org_id, subject_type=chat_knowledge.TYPE, subject_id=kid, version=1, summary=txt, approved_by=u.user_id))
            rows.append((f"chat_knowledge.approved:{kid}", txt))
        rows.append((f"service_report.approved:{rep.report_id}", "합성 리포트 요약"))
        for key, txt in rows:
            ev = db.scalar(select(Outbox).where(Outbox.dedupe_key == key))     # 승인된 리포트는 이미 전달 이벤트가 있음
            if ev is None:
                ev = Outbox(org_id=u.org_id, event_type=key.split(":")[0], dedupe_key=key, payload={"summary": txt})
                db.add(ev)
                db.flush()
            db.add(SessionInbox(session_id=s.session_id, event_id=ev.event_id, summary=txt))
        db.add(MemoryVersion(org_id=u.org_id, subject_type=chat_knowledge.TYPE, subject_id=k1, version=2, summary="합성 지식 A v2", approved_by=u.user_id))
        db.add(MemoryVersion(org_id=u.org_id, subject_type=chat_knowledge.TYPE, subject_id=k2, version=2, summary=chat_knowledge.DELETED + " 합성", approved_by=u.user_id))
        rep.revision = max(rep.revision, 1) + 1
        db.flush()
        inbox = list(db.scalars(select(SessionInbox).where(SessionInbox.session_id == s.session_id)))
        lines = "\n".join(freshness.inbox_lines(db, u.org_id, inbox))
        assert "합성 지식 A v2" in lines and "v2 — 전달 이후 개정" in lines and "합성 지식 A v1" not in lines
        assert "합성 지식 B v1" not in lines and "폐기된 공용 기억" in lines
        assert "합성 리포트 요약" in lines and f"현재 개정 {rep.revision}" in lines
        text, _ids = direct_agent.memory_context(db, u, s)
        assert "합성 지식 A v2" in text and "합성 지식 B v1" not in text
        db.rollback()
