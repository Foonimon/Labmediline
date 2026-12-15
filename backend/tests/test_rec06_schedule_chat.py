"""REC-06(AF-18, 인터뷰 16 옵션 1) 일정 추천·제안의 직접 AI 채팅 연결 — Gemini 모의, 격리 PG18 합성 데이터.
AI 의 자발적 제안은 사용자 확정 전 실제 일정 변경 금지, 확정 시 apply_schedule 이 권한·충돌·지문을 재검증, 만료 제안 적용 거부."""
import random
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm.attributes import flag_modified

from app.db import SessionLocal
from app.harness import practical
from app.models import Customer, Message, TeamEvent, User
from tests import direct_mock as dm
from tests.conftest import client_for


def _events(title):
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(TeamEvent).where(TeamEvent.title == title, TeamEvent.active.is_(True)))


def test_recommendation_and_proposal_tools_exposed(monkeypatch):
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        from app.security import allowed_customer_ids
        from app.models import Customer
        ok = allowed_customer_ids(db, u)
        cid = str(db.scalar(select(Customer.customer_id).where(Customer.customer_id.in_(ok), Customer.active.is_(True)).order_by(Customer.customer_code).limit(1)))
    seen = dm.install(monkeypatch, "staff.a@demo.local", lambda n, last: dm.call(
        "get_schedule_recommendation", {"customer_id": cid, "start": (practical.today() + timedelta(days=1)).isoformat()}) if n == 1 else dm.text("추천 결과"))
    _, run, b = dm.run(client_for("staff.a@demo.local"), "이 병원 언제 방문하면 좋아?")
    names = {t["function"]["name"] for t in seen[0]["tools"]}
    assert {"get_schedule_recommendation", "propose_schedule", "apply_schedule"} <= names
    st = dm.tool_status(b, "get_schedule_recommendation")
    assert st and st[0] != "DENIED"                                                    # 도구 노출·실행(결과는 조건에 따라 OK/ERROR)


def test_ai_proposal_not_applied_until_user_confirms_then_revalidated(monkeypatch):
    title = "합성제안일정-" + uuid.uuid4().hex[:6]
    day = (practical.today() + timedelta(days=random.randint(30, 600))).isoformat()   # 기존 일정과 충돌 없는 날
    op = {"operation": "CREATE", "kind": "ETC", "title": title, "start_date": day}
    c = client_for("staff.a@demo.local")
    dm.install(monkeypatch, "staff.a@demo.local", lambda n, last: dm.call("propose_schedule", op) if n == 1
               else dm.call("apply_schedule", {"operations": [op]}) if n == 2 else dm.text("이렇게 등록할까요?"))
    sid, run1, b1 = dm.run(c, "다음 주 업무 정리해줘")
    assert dm.tool_status(b1, "propose_schedule") == ["OK"] and dm.tool_status(b1, "apply_schedule") == ["DENIED"]
    assert _events(title) == 0                                                         # 확정 전 실제 변경 없음
    assert b1["task_status"]["state"] == "PENDING_APPROVAL"
    prop = [t for t in b1["evidence"]["direct_tools"] if t["tool"] == "propose_schedule"][0]["result"]["records"][0]
    assert prop["auto_applied"] is False and prop["before"] is None and prop["after"]["title"] == title   # 기존안·변경안 비교

    dm.install(monkeypatch, "staff.a@demo.local", lambda n, last: dm.call("apply_schedule", {"operations": [op]}) if n == 1 else dm.text("등록했습니다."))
    r = c.post("/api/v1/agent/runs", json={"session_id": sid, "text": "응 그렇게 확정해", "request_id": uuid.uuid4().hex})
    assert c.get(f"/api/v1/agent/runs/{r.json()['run_id']}").json()["status"] == "COMPLETED"
    assert _events(title) == 1                                                         # 사용자 확정 후 적용

    dm.install(monkeypatch, "staff.a@demo.local", lambda n, last: dm.call("apply_schedule", {"operations": [op]})
               if n <= 2 else dm.text("완료"))
    r = c.post("/api/v1/agent/runs", json={"session_id": sid, "text": "한 번 더 확정", "request_id": uuid.uuid4().hex})
    c.get(f"/api/v1/agent/runs/{r.json()['run_id']}")
    assert _events(title) == 1                                                         # 같은 확정 반복 → 중복 등록 없음
    last = c.get(f"/api/sessions/{sid}/messages").json()["items"][-1]["content_blocks"]
    assert [t["result"].get("error") for t in last["evidence"]["direct_tools"] if t["tool"] == "apply_schedule"][0] == "SCHEDULE_ALREADY_APPLIED"


def _free_day():
    """시험 DB 에 쌓인 일정과 겹치지 않는 날(무작위 날짜가 기존 일정과 겹쳐 DESTINATION_CONFLICT 로 가끔 실패하던 것 방지)."""
    from app.models import TeamEvent
    with SessionLocal() as db:
        for _ in range(200):
            d = practical.today() + timedelta(days=random.randint(30, 3000))
            if not db.scalar(select(TeamEvent.event_id).where(TeamEvent.start_date <= d, TeamEvent.active.is_(True),
                                                               ((TeamEvent.end_date.is_(None)) & (TeamEvent.start_date == d)) | (TeamEvent.end_date >= d)).limit(1)):
                return d
    raise AssertionError("빈 날짜를 찾지 못함")


def test_expired_proposal_cannot_be_applied(monkeypatch):
    title = "합성만료제안-" + uuid.uuid4().hex[:6]
    op = {"operation": "CREATE", "kind": "ETC", "title": title, "start_date": _free_day().isoformat()}
    c = client_for("staff.a@demo.local")
    dm.install(monkeypatch, "staff.a@demo.local", lambda n, last: dm.call("propose_schedule", op) if n == 1 else dm.text("등록할까요?"))
    sid, _, _ = dm.run(c, "일정 하나 제안해줘")
    with SessionLocal() as db:   # 제안 유효 시간(10분)이 지난 상황
        m = db.scalar(select(Message).where(Message.session_id == uuid.UUID(sid), Message.role == "assistant").order_by(Message.seq.desc()).limit(1))
        for t in m.content_blocks["evidence"]["direct_tools"]:
            for rec in t["result"].get("records", []):
                rec["expires_at"] = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        flag_modified(m, "content_blocks")
        db.commit()
    dm.install(monkeypatch, "staff.a@demo.local", lambda n, last: dm.call("apply_schedule", {"operations": [op]}) if n == 1 else dm.text("만료됨"))
    r = c.post("/api/v1/agent/runs", json={"session_id": sid, "text": "확정", "request_id": uuid.uuid4().hex})
    c.get(f"/api/v1/agent/runs/{r.json()['run_id']}")
    last = c.get(f"/api/sessions/{sid}/messages").json()["items"][-1]["content_blocks"]
    t = [x for x in last["evidence"]["direct_tools"] if x["tool"] == "apply_schedule"][0]
    assert t["status"] == "DENIED" and t["result"]["error"] == "PROPOSAL_EXPIRED" and _events(title) == 0
