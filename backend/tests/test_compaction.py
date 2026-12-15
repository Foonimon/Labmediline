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
