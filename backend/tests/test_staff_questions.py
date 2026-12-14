"""Owner 2026-12-14: Hermes·직원 → 다른 직원 개인 에이전트에 질문·협조 요청, 받은 답만 사내 DB(대화 원문 비공유). 합성."""
import uuid

from sqlalchemy import select

from app.db import SessionLocal
from app.harness import tools
from app.models import PracticalTask, User
from tests.conftest import client_for
from tests.test_hermes_bridge import cfg  # noqa: F401
from tests.test_hermes_owner_actions import _call, _running_instruct


def test_hermes_asks_staff_and_reads_answer(cfg):
    with SessionLocal() as db:
        b = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
    q = f"합성 DOC-9999 어느 병원 데이터인가요 {uuid.uuid4().hex[:4]}"
    err, msg = _call(cfg, "ask_staff", {"to": b.name, "question": q})
    assert err                                                                      # 지시·자동 점검 중이 아니면 거부
    from app.db import SessionLocal as S
    from app.models import WorkJob
    jid = _running_instruct()
    try:
        err, out = _call(cfg, "ask_staff", {"to": b.name, "question": q, "context": "합성 비교검사 원본", "document_id": str(uuid.uuid4())})
        assert not err and out["status"] == "OPEN" and out["assignee"] == b.name, out
        tid = out["task_id"]
        err, again = _call(cfg, "ask_staff", {"to": "staff.a@demo.local", "question": q, "document_id": out["ref"].split(":", 1)[1]})
        assert again["task_id"] == tid                                              # 같은 질문은 1건
    finally:
        with S() as db:
            db.get(WorkJob, jid).status = "SUCCEEDED"; db.commit()
    staff_a, staff_b = client_for("staff.a@demo.local"), client_for("staff.b@demo.local")
    assert any(x["task_id"] == tid for x in staff_a.get("/api/questions/mine").json()["items"])
    assert not any(x["task_id"] == tid for x in staff_b.get("/api/questions/mine").json()["items"])
    assert staff_b.post(f"/api/questions/{tid}/answer", json={"answer": "남이 답함"}).status_code == 409   # 본인 질문만
    r = staff_a.post(f"/api/questions/{tid}/answer", json={"answer": "합성병원 자료입니다"})
    assert r.status_code == 200 and r.json()["status"] == "COMPLETED" and r.json()["answer"] == "합성병원 자료입니다"
    assert staff_a.post(f"/api/questions/{tid}/answer", json={"answer": "또"}).status_code == 409
    jid = _running_instruct()
    try:
        err, got = _call(cfg, "questions_asked", {})
        assert not err and any(x["task_id"] == tid and x["answer"] == "합성병원 자료입니다" for x in got["items"])
    finally:
        with S() as db:
            db.get(WorkJob, jid).status = "SUCCEEDED"; db.commit()


def test_agent_tools_answer_and_ask_colleague():
    with SessionLocal() as db:
        a = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        b = db.scalar(select(User).where(User.email == "staff.b@demo.local"))
        from app.security import allowed_customer_ids
        ctx_b = tools.ToolContext(db, b, allowed_customer_ids(db, b), "t-q", calendar_run_id=uuid.uuid4())
        res = tools.execute(ctx_b, "ask_colleague", {"to": a.name, "question": "합성 내일 장비 대여 가능한가요?", "context": "합성 협조 요청"})
        assert res["status"] == "OK", res
        tid = res["records"][0]["task_id"]
        ctx_a = tools.ToolContext(db, a, allowed_customer_ids(db, a), "t-q", calendar_run_id=uuid.uuid4())
        mine = tools.execute(ctx_a, "get_my_questions", {})
        assert any(x["task_id"] == tid and x["asked_by"] == b.name for x in mine["records"])
        ans = tools.execute(ctx_a, "answer_question", {"task_id": tid, "answer": "합성 오후 가능"})
        assert ans["status"] == "OK" and ans["scope"]["saved_to_company_db"] == "answer_only"
        t = db.get(PracticalTask, uuid.UUID(tid))
        assert t.kind == "QUESTION" and t.result == "합성 오후 가능" and t.created_by == b.user_id
        bad = tools.execute(ctx_a, "ask_colleague", {"to": "없는직원zzz", "question": "합성 질문"})
        assert bad["status"] == "NEEDS_INPUT"
        db.rollback()
