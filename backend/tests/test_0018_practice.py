"""0018: 실무 팀장(C11)·공용 메모 승인·QC/Cal 물질 Lot(C13)·공통 업무 활동(C14). 합성 데이터·격리 PG·Mock Gemini."""
import uuid
from datetime import date

from sqlalchemy import select

from app.db import SessionLocal
from app.harness import tools
from app.models import Customer, Device, QcResult, User
from app.security import allowed_customer_ids
from tests.direct_mock import call, install, run, text


def _cid(name):
    with SessionLocal() as db:
        return str(db.scalar(select(Customer.customer_id).where(Customer.canonical_name == name)))


def _user(email):
    with SessionLocal() as db:
        return db.scalar(select(User).where(User.email == email))


def test_note_proposal_team_lead_approval_and_visibility(staff_a, staff_b, admin):
    daon = _cid("다온의원")
    content = f"합성 메모 {uuid.uuid4().hex[:6]}: 오전 방문 선호"
    nid = staff_a.post(f"/api/customers/{daon}/notes", json={"content": content}).json()["note_id"]
    seen = lambda c: [n for n in c.get(f"/api/customers/{daon}").json()["notes"] if n["note_id"] == nid]  # noqa: E731
    assert seen(staff_a) and seen(staff_a)[0]["status"] == "PROPOSED"  # 작성자 본인에게만 '승인 대기'
    assert not seen(staff_b)  # 승인 전 다른 직원에게 공유되지 않음
    assert staff_a.get("/api/customer-notes/pending").status_code == 403  # 팀장 아님

    a = _user("staff.a@demo.local")
    b = _user("staff.b@demo.local")
    role = admin.post("/api/admin/practice-roles", json={"user_id": str(b.user_id), "department_scope": a.department, "reason": "합성 시험"}).json()
    try:
        pend = staff_b.get("/api/customer-notes/pending").json()["items"]
        assert any(n["note_id"] == nid for n in pend)
        r = staff_b.post(f"/api/customer-notes/{nid}/review", json={"decision": "APPROVE"})
        assert r.status_code == 200 and r.json()["status"] == "APPROVED"
        assert staff_b.post(f"/api/customer-notes/{nid}/review", json={"decision": "APPROVE"}).status_code == 409
        assert seen(staff_b) and seen(staff_b)[0]["status"] == "APPROVED"  # 승인 후 공유
    finally:
        admin.post(f"/api/admin/practice-roles/{role['role_id']}/revoke")
    assert staff_b.get("/api/customer-notes/pending").status_code == 403  # 해제 즉시 권한 없음

    own = admin.post(f"/api/customers/{daon}/notes", json={"content": "합성 관리자 메모"}).json()["note_id"]
    assert admin.post(f"/api/customer-notes/{own}/review", json={"decision": "APPROVE"}).status_code == 403  # 본인 제안 승인 불가
    assert admin.post(f"/api/customer-notes/{own}/review", json={"decision": "REJECT"}).status_code in (403, 422)


def test_material_lot_link_reuses_material_and_respects_scope():
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        allowed = allowed_customer_ids(db, u)
        qc = db.scalar(select(QcResult).join(Device, Device.device_id == QcResult.device_id).where(Device.customer_id.in_(allowed)).limit(1))
        assert qc is not None
        ctx = tools.ToolContext(db=db, user=u, allowed=allowed, trace_id="t-0018", calendar_run_id=uuid.uuid4())  # 쓰기 도구는 실행 안에서만
        lot = "SYN-LOT-" + uuid.uuid4().hex[:6]
        args = {"record_type": "QC", "record_id": str(qc.qc_id), "kind": "CONTROL", "product_name": "합성 컨트롤", "lot_no": lot, "level_or_point": "L1"}
        r1 = tools.execute(ctx, "link_record_material", args)
        r2 = tools.execute(ctx, "link_record_material", args)
        assert r1["status"] == "OK" and r1["records"][0]["new_material"] is True
        assert r2["status"] == "OK" and r2["records"][0]["material_id"] == r1["records"][0]["material_id"] and r2["records"][0]["new_material"] is False
        denied = tools.execute(tools.ToolContext(db=db, user=u, allowed=set(), trace_id="t-0018", calendar_run_id=uuid.uuid4()), "link_record_material", args)
        assert denied["status"] == "DENIED"
        db.rollback()


def test_activity_draft_from_chat_confirm_by_performer_only(staff_a, staff_b, monkeypatch):
    daon = _cid("다온의원")
    today = date.today().isoformat()
    install(monkeypatch, "staff.a@demo.local", lambda n, last: call("record_activity", {
        "activity_type": "VISIT", "occurred_on": today, "customer_id": daon, "start_time": "10:00", "end_time": "11:30",
        "face_to_face": True, "detail": "합성 정기 점검"}) if n == 1 else text("업무 활동 초안을 만들었습니다."))
    _, r, b = run(staff_a, "오늘 10시부터 11시 반까지 다온의원 방문해서 정기 점검했어")
    assert r["status"] == "COMPLETED", r
    (aid,) = b["activity_ids"]
    a = staff_a.get(f"/api/activities/{aid}").json()
    assert a["confirmation_status"] == "DRAFT" and a["duration_min"] == 90 and a["review_status"] == "PENDING_AI"
    assert a["travel_min"] is None  # 말하지 않은 값은 비움(0 으로 채우지 않음)
    assert staff_b.get(f"/api/activities/{aid}").status_code == 404  # 다른 직원(팀장 아님)
    assert staff_b.post(f"/api/activities/{aid}/confirm").status_code == 404
    c = staff_a.post(f"/api/activities/{aid}/confirm")
    assert c.status_code == 200 and c.json()["confirmation_status"] == "CONFIRMED" and c.json()["version"] == 2
    assert staff_a.post(f"/api/activities/{aid}/confirm").status_code == 409
    assert any(x["activity_id"] == aid for x in staff_a.get("/api/activities").json()["items"])
