"""Owner 2026-12-15 D3·D4: Hermes 사이트 전권(안전장치·계정은 지시 중·자동 점검 삭제 불가) + Hermes 변경 목록·되돌리기. 합성."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from app import jobs
from app.db import SessionLocal
from app.models import ServiceReport, User, WorkJob
from tests.test_hermes_bridge import cfg  # noqa: F401
from tests.test_hermes_owner_actions import _call


def _job(auto=False, doc=False):
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "admin@demo.local"))
        j = jobs.enqueue(db, org_id=u.org_id, kind="HERMES_INSTRUCT", ref_id=u.user_id, key="d34-" + uuid.uuid4().hex, user_id=u.user_id)
        j.status, j.started_at = "RUNNING", datetime.now(timezone.utc)
        j.checkpoint = {**(j.checkpoint or {}), **({"auto": True} if auto else {}), **({"document_id": str(uuid.uuid4())} if doc else {})}
        db.commit()
        return j.job_id


def _done(jid):
    with SessionLocal() as db:
        db.get(WorkJob, jid).status = "SUCCEEDED"; db.commit()


def test_site_api_auto_job_cannot_touch_accounts_or_delete(cfg):
    jid = _job(auto=True)
    try:
        err, out = _call(cfg, "site_api", {"method": "GET", "path": "/api/admin/users"})
        assert not err and out["error"] == "OWNER_INSTRUCTION_ONLY"                       # 자동 점검: 계정 화면 불가
        err, out = _call(cfg, "site_api", {"method": "DELETE", "path": "/api/team/events/" + str(uuid.uuid4())})
        assert not err and out["error"] == "OWNER_INSTRUCTION_ONLY"                       # 자동 점검: 삭제 불가
        err, out = _call(cfg, "cleanup_failed", {"document_ids": []})
        assert not err and out["error"] == "OWNER_INSTRUCTION_ONLY"
        err, out = _call(cfg, "site_api", {"method": "GET", "path": "/api/reports?page_size=1"})
        assert not err and out["status"] == 200                                            # 조회·등록·수정은 그대로(D1)
    finally:
        _done(jid)
    jid = _job(doc=True)                                                                   # 자료 판독 작업도 자동 작업
    try:
        err, out = _call(cfg, "site_api", {"method": "GET", "path": "/api/admin/practice-roles"})
        assert not err and out["error"] == "OWNER_INSTRUCTION_ONLY"
    finally:
        _done(jid)
    jid = _job()                                                                           # Owner 지시: 계정·역할 화면·삭제 가능
    try:
        err, out = _call(cfg, "site_api", {"method": "GET", "path": "/api/admin/practice-roles"})
        assert not err and out["status"] == 200
        err, out = _call(cfg, "site_api", {"method": "DELETE", "path": "/api/team/events/" + str(uuid.uuid4())})
        assert not err and out.get("error") is None and out["status"] in (404, 403, 405)   # 막힘이 아니라 실제 API 판단
    finally:
        _done(jid)


def test_hermes_report_edit_listed_and_undone(cfg):
    admin = __import__("tests.conftest", fromlist=["client_for"]).client_for("admin@demo.local")
    with SessionLocal() as db:
        org = db.scalar(select(User.org_id).where(User.email == "admin@demo.local"))
        r = db.scalar(select(ServiceReport).where(ServiceReport.org_id == org).order_by(ServiceReport.report_no).limit(1))
        rid, rev, old_follow = str(r.report_id), r.revision, r.follow_up
    new = f"합성 Hermes 후속 {uuid.uuid4().hex[:4]}"
    jid = _job()
    try:
        err, out = _call(cfg, "site_api", {"method": "PUT", "path": f"/api/reports/{rid}",
                                           "body": {"expected_revision": rev, "follow_up": new, "reason": "합성 Hermes 정정"}})
        assert not err and out["status"] == 200, out
    finally:
        _done(jid)
    items = admin.get("/api/admin/hermes/changes").json()["items"]
    it = next(x for x in items if x["action"] == "report.edit" and x["target_id"] == rid and (x["changed"].get("follow_up") or {}).get("after") == new)
    assert it["through"] == "site_api" and it["undo"]["available"] and it["report_code"].startswith("SR-")
    staff_edit = next((x for x in items if x["action"] == "report.edit" and x.get("through") is None), None)
    assert staff_edit is None                                                              # 사람이 고친 것은 Hermes 목록에 안 나옴
    r = admin.post(f"/api/admin/hermes/changes/{it['audit_id']}/undo")
    assert r.status_code == 200 and r.json()["restored_fields"] == ["follow_up"]
    with SessionLocal() as db:
        rep = db.get(ServiceReport, uuid.UUID(rid))
        assert rep.follow_up == old_follow and rep.revision == rev + 2                     # 되돌리기도 새 개정(이력 보존)
    assert admin.post(f"/api/admin/hermes/changes/{it['audit_id']}/undo").status_code == 409   # 두 번은 안 됨
    again = next(x for x in admin.get("/api/admin/hermes/changes").json()["items"] if x["audit_id"] == it["audit_id"])
    assert again["undone"] and not again["undo"]["available"]
    assert __import__("tests.conftest", fromlist=["client_for"]).client_for("staff.a@demo.local").get("/api/admin/hermes/changes").status_code == 403
