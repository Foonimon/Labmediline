"""Owner 2026-12-14: ① Gemini 채팅에서 사내 DB 바로 저장(save_work_record) ② Hermes 지시 없이 자동 점검(주기·대기 자료 변경 시). 합성."""
import uuid
from datetime import timedelta

from sqlalchemy import select

from app import hermes_bridge as hb
from app.db import SessionLocal
from app.harness import practical, tools
from app.models import Agent, AgentRun, ChatSession, Device, ServiceReport, User, WorkJob
from tests.test_direct_register_chat_sr import _ai_record
from tests.test_h01_s014 import scenario  # noqa: F401
from tests.test_hermes_bridge import cfg  # noqa: F401


def _run_ctx(db, user, sid):
    agent = db.scalar(select(Agent).where(Agent.user_id == user.user_id))
    run = AgentRun(org_id=user.org_id, user_id=user.user_id, session_id=uuid.UUID(sid), agent_id=agent.agent_id, request_id=uuid.uuid4().hex,
                   status="MODEL", policy_version=agent.policy_version, prompt_version="test", provider="test_gemini", trace_id=uuid.uuid4().hex)
    db.add(run); db.flush()
    from app.security import allowed_customer_ids
    return tools.ToolContext(db, user, allowed_customer_ids(db, user), run.trace_id, calendar_run_id=run.run_id)


def test_ai_saves_chat_service_report_directly(scenario):
    d, staff, admin = scenario
    sid = staff.post("/api/sessions", json={}).json()["session_id"]
    day = practical.today() - timedelta(days=1)
    with SessionLocal() as db:
        sn = db.get(Device, uuid.UUID(d["old"])).serial_no
    _ai_record(sid, d, {"serial_no": sn, "symptom": "합성 오류 표시", "action": "합성 세척\n재측정 정상", "outcome": "합성 정상",
                        "staff": "합성 담당", "occurred_at": day.isoformat()})
    with SessionLocal() as db:
        u = db.get(ChatSession, uuid.UUID(sid)).user_id
        user = db.get(User, u)
        res = tools.execute(_run_ctx(db, user, sid), "save_work_record", {})
        db.commit()
    assert res["status"] == "OK" and res["records"][0]["registered"] is True, res
    with SessionLocal() as db:
        cid = uuid.UUID(res["records"][0]["candidate_id"])
        assert db.scalar(select(ServiceReport).where(ServiceReport.candidate_id == cid)) is not None   # 사내 DB 정식 리포트


def test_hermes_auto_check_trigger(cfg, monkeypatch):
    from app.config import get_settings as _gs
    monkeypatch.setattr(_gs(), "hermes_read_enabled", False)   # 자료 판독(채팅 첨부) 경로는 test_hermes_doc_structuring 에서 — 여기선 후보 점검만
    with SessionLocal() as db:
        from datetime import datetime, timezone
        for j in db.scalars(select(WorkJob).where(WorkJob.kind == hb.INSTRUCT_KIND)):
            if j.status in ("QUEUED", "RUNNING"):
                j.status = "SUCCEEDED"
            if (j.checkpoint or {}).get("auto"):   # 이전 실행이 남긴 자동 점검은 오래된 것으로(간격 판정 영향 제거)
                j.created_at = datetime.now(timezone.utc) - timedelta(hours=3)
                j.checkpoint = {**j.checkpoint, "fingerprint": "old"}
        db.commit()
        first = hb.maybe_auto(db)
        assert first in ("enqueued", "nothing"), first
        if first == "enqueued":
            j = db.scalar(select(WorkJob).where(WorkJob.kind == hb.INSTRUCT_KIND).order_by(WorkJob.created_at.desc()).limit(1))
            assert j.checkpoint["auto"] is True and j.checkpoint["question"] == hb.AUTO_LABEL and "자동 점검" in j.checkpoint["prompt"]
            assert hb.maybe_auto(db) == "busy"                        # 처리 중이면 또 만들지 않음
            j.status = "SUCCEEDED"; db.commit()
            assert hb.maybe_auto(db) == "unchanged"                   # 대기 자료가 그대로면 다시 돌지 않음
            assert hb.instruct_dict(j)["auto"] is True
            j.status = "FAILED"; db.commit()                          # 실패한 점검은 간격이 지나면 다시 시도(지금은 간격 전)
            assert hb.maybe_auto(db) == "too_soon"
    from app.config import get_settings
    s = get_settings()
    old = s.hermes_autonomous_enabled
    s.hermes_autonomous_enabled = False
    try:
        with SessionLocal() as db:
            assert hb.maybe_auto(db) == "disabled"
    finally:
        s.hermes_autonomous_enabled = old
