"""Owner 실사이트 실패 사례(2026-11-30): '오늘 내 일정에 A, B, C 등록해줘' → 등록 불가 답변.
A33 §19 '실제 도구가 존재하는데 등록 불가/다른 프로그램 권유' 회귀. 합성 거래처명 사용."""
import uuid

from sqlalchemy import select

from app.db import SessionLocal
from app.models import TeamEvent
from app.schedule_chat import detect
from tests.conftest import run_chat


def test_detect_target_between_schedule_and_verb():
    assert detect("오늘 내 일정에 다온의원, 가람내과의원, 나래병원 등록해줘")
    assert detect("내일 스케줄에 다온의원 넣어줘")
    assert not detect("오늘 내 일정에 다온의원 등록할 수 있어?")


def _events(msg_id):
    with SessionLocal() as db:
        return list(db.scalars(select(TeamEvent).where(TeamEvent.note.like(f"%[msg:{msg_id}#%"))))


def test_multi_customer_registration_one_event_each_and_skip_reasons(staff_a, staff_b):
    sid, run = run_chat(staff_a, "오늘 내 일정에 다온의원, 가람내과의원, 없는합성병원 등록해줘")
    assert run["status"] == "COMPLETED", run
    msgs = staff_a.get(f"/api/sessions/{sid}/messages").json()["items"]
    user_msg = [m for m in msgs if m["role"] == "user"][-1]
    answer = [m for m in msgs if m["role"] == "assistant"][-1]
    evs = _events(user_msg["message_id"])
    assert sorted(e.title for e in evs) == ["가람내과의원", "다온의원"]
    assert all(e.start_date is not None for e in evs)
    assert "2건 등록" in answer["content"] and "찾지 못해" in answer["content"]
    assert "제공하지 않" not in answer["content"]
    assert answer["content_blocks"]["kind"] == "team_event" and len(answer["content_blocks"]["schedule_refs"]) == 2
    # 같은 요청 재전송(중복 클릭) → 새 일정 없음
    r = staff_a.post("/api/v1/agent/runs", json={"session_id": sid, "text": "x", "request_id": run["request_id"]})
    assert r.status_code == 202 and r.json()["created"] is False
    assert len(_events(user_msg["message_id"])) == 2
    # 권한 범위 밖 거래처는 등록하지 않음
    sid2, run2 = run_chat(staff_b, "오늘 내 일정에 다온의원, 미르병원 등록해줘")
    msgs2 = staff_b.get(f"/api/sessions/{sid2}/messages").json()["items"]
    um2 = [m for m in msgs2 if m["role"] == "user"][-1]
    assert [e.title for e in _events(um2["message_id"])] == ["다온의원"]
    assert "권한 범위 밖" in [m for m in msgs2 if m["role"] == "assistant"][-1]["content"]


def test_session_delete_hides_everywhere_but_preserves_source(staff_a, staff_b):
    from app.models import ChatSession, Message
    sid, _ = run_chat(staff_a, "다온의원 장비 모델 알려줘")
    assert staff_b.delete(f"/api/sessions/{sid}").status_code == 404  # 타인 세션 삭제 불가
    assert staff_a.delete(f"/api/sessions/{sid}").status_code == 204
    assert sid not in {x["session_id"] for x in staff_a.get("/api/sessions").json()["items"]}
    assert sid not in {x["session_id"] for x in staff_a.get("/api/sessions", params={"archived": True}).json()["items"]}
    assert staff_a.get(f"/api/sessions/{sid}/messages").status_code == 404
    r = staff_a.post("/api/v1/agent/runs", json={"session_id": sid, "text": "이어서", "request_id": uuid.uuid4().hex})
    assert r.status_code == 404
    assert staff_a.delete(f"/api/sessions/{sid}").status_code == 404  # 재삭제
    with SessionLocal() as db:  # 원본 메시지는 출처·감사용으로 보존
        assert db.scalar(select(Message).where(Message.session_id == uuid.UUID(sid))) is not None
        assert db.get(ChatSession, uuid.UUID(sid)).settings["deleted_at"]
