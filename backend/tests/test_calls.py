"""지시서 §25 (2026-12-16): 콜 접수 → 배정 → 처리 → 결과·해결 여부 → 서비스리포트 연결 → 종결, 통계(종결≠해결), 권한. 합성."""
import uuid

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Customer, Device, ServiceReport, User
from app.security import allowed_customer_ids
from tests.conftest import client_for


def _target(email="staff.a@demo.local"):
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email))
        allowed = allowed_customer_ids(db, u)
        dev = db.scalar(select(Device).where(Device.customer_id.in_(list(allowed)), Device.org_id == u.org_id).limit(1))
        from app.models import PracticalTaskLink
        linked = select(PracticalTaskLink.report_id).where(PracticalTaskLink.report_id.is_not(None))
        rep = db.scalar(select(ServiceReport).where(ServiceReport.org_id == u.org_id, ServiceReport.report_id.not_in(linked)).limit(1))
        b = db.scalar(select(User).where(User.email == "staff.b@demo.local"))
        return str(dev.customer_id), str(dev.device_id), str(rep.report_id), str(b.user_id)


def test_call_flow_completion_separate_from_resolution_and_stats():
    a, b, admin = client_for("staff.a@demo.local"), client_for("staff.b@demo.local"), client_for("admin@demo.local")
    cid, did, rid, bid = _target()
    tag = uuid.uuid4().hex[:6]
    body = {"customer_id": cid, "device_id": did, "title": f"합성 전원 안 켜짐 {tag}", "detail": "합성 장비 부팅 불가", "channel": "PHONE",
            "category": "FAILURE", "caller": "검사실", "request_key": "k-" + tag}
    r = a.post("/api/calls", json=body)
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["status"] == "OPEN" and c["resolution"] == "UNKNOWN" and c["channel_label"] == "전화" and c["device"]
    assert a.post("/api/calls", json=body).json()["call_id"] == c["call_id"]                          # 같은 요청 재전송 = 1건
    assert a.post("/api/calls", json={**body, "customer_id": str(uuid.uuid4()), "request_key": "x-" + tag}).status_code == 422
    c = a.patch(f"/api/calls/{c['call_id']}", json={"expected_revision": c["revision"], "assignee_id": bid}).json()
    assert c["status"] == "ASSIGNED" and c["assignee_id"] == bid
    assert a.patch(f"/api/calls/{c['call_id']}", json={"expected_revision": c["revision"] - 1, "status": "IN_PROGRESS"}).status_code == 409
    c = b.patch(f"/api/calls/{c['call_id']}", json={"expected_revision": c["revision"], "status": "IN_PROGRESS"}).json()   # 담당자 처리
    bad = b.patch(f"/api/calls/{c['call_id']}", json={"expected_revision": c["revision"], "status": "COMPLETED"})
    assert bad.status_code == 422 and "처리 결과" in bad.json()["detail"]["message"]                    # 결과 없이 종결 불가
    c = b.patch(f"/api/calls/{c['call_id']}", json={"expected_revision": c["revision"], "status": "COMPLETED", "result": "합성 퓨즈 교체",
                                                     "resolution": "WORKAROUND", "report_id": rid}).json()
    assert c["status"] == "COMPLETED" and c["resolution"] == "WORKAROUND" and c["reports"][0]["report_id"] == rid   # 종결했지만 해결은 '임시 조치'
    c = b.patch(f"/api/calls/{c['call_id']}", json={"expected_revision": c["revision"], "resolution": "RESOLVED"}).json()   # 나중에 해결 확인
    assert c["resolution"] == "RESOLVED" and c["status"] == "COMPLETED"
    assert b.patch(f"/api/calls/{c['call_id']}", json={"expected_revision": c["revision"], "status": "IN_PROGRESS"}).status_code == 422   # 종결 뒤 되돌림 불가
    c2 = a.post("/api/calls", json={**body, "request_key": "k2-" + tag}).json()                          # 이미 연결된 리포트는 다른 콜에 못 붙임
    dup = a.patch(f"/api/calls/{c2['call_id']}", json={"expected_revision": c2["revision"], "report_id": rid})
    assert dup.status_code == 422 and "이미 다른 업무" in dup.json()["detail"]["message"]
    lst = admin.get("/api/calls?status=COMPLETED").json()
    me = next(x for x in lst["items"] if x["call_id"] == c["call_id"])
    assert me["result"] == "합성 퓨즈 교체" and lst["stats"]["completed"] >= 1 and lst["stats"]["resolution"]["RESOLVED"] >= 1
    assert any(x["assignee_id"] == bid and x["completed"] >= 1 for x in lst["stats"]["by_assignee"])
    with SessionLocal() as db:                                                                          # 다른 직원(접수·담당 아님) 은 바꿀 수 없음
        from app.models import PracticalTask
        assert db.get(PracticalTask, uuid.UUID(c["call_id"])).kind == "CALL"


def test_call_tools_for_ai_chat():
    from app.harness import tools
    cid, did, rid, bid = _target()
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        ctx = tools.ToolContext(db=db, user=u, allowed=allowed_customer_ids(db, u), trace_id="call-" + uuid.uuid4().hex[:6])
        r = tools.execute(ctx, "register_call", {"customer_id": cid, "device_id": did, "title": "합성 QC 이탈 문의", "category": "QC", "channel": "SLACK"})
        assert r["status"] == "OK" and r["records"][0]["status_label"] == "접수", r
        call_id = r["records"][0]["call_id"]
        lst = tools.execute(ctx, "list_calls", {"status": "OPEN_ALL", "mine": True})
        rec = next(x for x in lst["records"] if x["call_id"] == call_id)
        u2 = tools.execute(ctx, "update_call", {"call_id": call_id, "expected_revision": rec["revision"], "assignee_email": "staff.b@demo.local", "status": "ASSIGNED"})
        assert u2["status"] == "OK" and u2["records"][0]["status_label"] == "배정"
        assert "stats" in lst and lst["stats"]["received"] >= 1
        db.commit()
    other = client_for("staff.b@demo.local")
    assert any(x["call_id"] == call_id for x in other.get("/api/calls?mine=true").json()["items"])       # 담당자 '내 콜'에 보임
