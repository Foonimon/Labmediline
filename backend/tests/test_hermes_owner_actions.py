"""Owner 2026-12-09: Hermes 는 Owner 가 대화창에서 요청한 일만 실행(owner_action). 지시 처리 중이 아니면 거부, 실행 주체·감사는 Owner. 합성 데이터."""
import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from app import jobs
from app.db import SessionLocal
from app.models import AuditLog, Document, User, WorkJob
from tests.test_hermes_bridge import cfg, rpc  # noqa: F401
from tests.test_owner_cleanup import _mk


def _call(c, name, args=None):
    r = rpc(c, "tools/call", {"name": "owner_action", "arguments": {"name": name, "arguments": args or {}}}).json()["result"]
    return r["isError"], json.loads(r["content"][0]["text"]) if not r["isError"] else r["content"][0]["text"]


def _running_instruct():
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "admin@demo.local"))
        j = jobs.enqueue(db, org_id=u.org_id, kind="HERMES_INSTRUCT", ref_id=u.user_id, key="oa-" + uuid.uuid4().hex, user_id=u.user_id)
        j.status, j.started_at = "RUNNING", datetime.now(timezone.utc)
        db.commit()
        return j.job_id


def test_owner_action_only_while_owner_instruct_running(cfg):
    c = cfg
    tools = [t["name"] for t in rpc(c, "tools/list").json()["result"]["tools"]]
    assert "owner_action" in tools
    did, okid, jid = _mk()
    err, msg = _call(c, "cleanup_failed", {"document_ids": [did]})
    assert err and "스스로 실행 불가" in msg                                              # Owner 지시 처리 중이 아니면 거부
    assert _call(c, "describe")[0] is False                                                # 설명은 언제나
    job = _running_instruct()
    try:
        err, out = _call(c, "cleanup_failed", {"document_ids": [did], "job_ids": [jid]})
        assert not err and out["documents"] and out["jobs"], out
        err, out = _call(c, "approve_verified", {"record_types": ["MANUAL"], "limit": 5})
        assert not err and "approved" in out and "skipped_by_code" in out
        c.post("/api/admin/hermes/kill", json={"on": True, "reason": "합성"})
        err, msg = _call(c, "approve_verified", {})
        assert err and "비상 중지" in msg                                                    # 비상 중지 우선
        c.post("/api/admin/hermes/kill", json={"on": False})
    finally:
        with SessionLocal() as db:
            db.get(WorkJob, job).status = "SUCCEEDED"
            db.commit()
    with SessionLocal() as db:
        assert db.get(Document, uuid.UUID(did)).status == "REJECTED"
        a = db.scalar(select(AuditLog).where(AuditLog.action == "hermes.owner_action").order_by(AuditLog.created_at.desc()).limit(1))
        assert a and a.detail["via"] == "hermes"
