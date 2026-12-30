"""거래처 온라인 점검 신청(Owner 2026-12-23): 공개 신청 → 직원 접수 → 콜·방문 일정. 합성."""
import io
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import func, select

from app import service_requests as sr
from app.config import get_settings
from app.db import SessionLocal
from app.harness.practical import KST
from app.main import app
from app.models import Customer, Device, PracticalTask, ServiceRequest, TeamEvent, User
from app.security import allowed_customer_ids

H = {"X-Requested-With": "labmediline", "Origin": "http://testserver"}


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "public_request_enabled", True)
    monkeypatch.setattr(s, "public_request_per_ip_hour", 1000)
    monkeypatch.setattr(s, "public_request_per_day", 100000)
    sr._hits.clear()
    yield
    sr._hits.clear()


def _day(n=3):
    return (datetime.now(KST).date() + timedelta(days=n)).isoformat()


def _form(**kw):
    return {"client_key": uuid.uuid4().hex, "hospital": f"합성신청병원{uuid.uuid4().hex[:6]}", "department": "검사실", "requester": "합성담당", "phone": "02-0000-0000",
            "address": "합성시 합성로 1", "model": "SYN-100", "pre_visit": "YES", "category": "FAILURE", "device_state": "STOPPED",
            "symptom": "전원이 켜지지 않음", "visit1_date": _day(), "visit1_part": "AM", "consent": "true", **kw}


def _png(size=(40, 30)):
    b = io.BytesIO()
    Image.new("RGB", size, "red").save(b, "PNG")
    return b.getvalue()


def _send(form, files=None, headers=H):
    return TestClient(app).post("/api/public/request", data=form, files=files, headers=headers)


def _row(no):
    with SessionLocal() as db:
        return db.scalar(select(ServiceRequest).where(ServiceRequest.request_no == no))


def _device(email="staff.a@demo.local"):
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email))
        d = db.scalar(select(Device).where(Device.org_id == u.org_id, Device.customer_id.in_(allowed_customer_ids(db, u))).limit(1))
        return str(d.customer_id), str(d.device_id), db.get(Customer, d.customer_id).canonical_name, d.model, str(u.user_id)


def test_public_submit_accept_creates_call_and_visit(staff_a):
    cid, did, hospital, model, uid = _device()
    with SessionLocal() as db:
        customers = db.scalar(select(func.count()).select_from(Customer))
    form = _form(hospital=hospital, model=model)
    r = _send(form, [("photos", ("a.png", _png(), "image/png"))])
    assert r.status_code == 201 and set(r.json()) == {"request_no", "key"}, r.text   # 공개 쪽에는 번호와 조회용 값만
    no = r.json()["request_no"]
    assert _send(form).json()["request_no"] == no                              # 다시 보내도 1건
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Customer)) == customers   # 신청으로 거래처를 만들지 않음
    item = next(x for x in staff_a.get("/api/service-requests").json()["items"] if x["no"] == no)
    rid = item["request_id"]
    sug = staff_a.get(f"/api/service-requests/{rid}").json()["suggest"]
    assert cid in [c["customer_id"] for c in sug["customers"]] and sug["by"] == "기관명 일치"
    assert item["pre_visit"] == "필요" and item["serial_no"] == ""
    p = staff_a.get(f"/api/service-requests/{rid}/photos/0")
    assert p.status_code == 200 and Image.open(io.BytesIO(p.content)).format == "JPEG"
    assert staff_a.get(f"/api/service-requests/{rid}/photos/9").status_code == 404
    before = staff_a.get("/api/me/badges").json()["requests_new"]
    a = staff_a.post(f"/api/service-requests/{rid}/accept", json={"customer_id": cid, "device_id": did, "assignee_id": uid, "visit_date": _day(), "visit_time": "10:00"})
    assert a.status_code == 200, a.text
    call = a.json()["call"]
    assert call["status"] == "ASSIGNED" and call["priority"] == "URGENT" and call["channel_label"] == "온라인 신청"
    assert "사전 방문: 필요" in call["detail"] and "S/N" not in call["detail"]
    assert call["request"]["phone"] == form["phone"] and form["phone"] not in call["detail"] and form["requester"] not in call["detail"]
    assert staff_a.get("/api/me/badges").json()["requests_new"] == before - 1
    with SessionLocal() as db:
        ev = db.scalar(select(TeamEvent).where(TeamEvent.note.like(f"온라인 신청 {no}번%")))
        assert ev.kind == "VISIT" and str(ev.customer_id) == cid and ev.start_time == "10:00" and form["phone"] not in ev.note
    assert staff_a.post(f"/api/service-requests/{rid}/accept", json={"customer_id": cid}).status_code == 409   # 두 번 접수 불가


def test_failed_visit_leaves_request_waiting(staff_a):
    cid, *_ = _device()
    no = _send(_form()).json()["request_no"]
    rid = str(_row(no).request_id)
    r = staff_a.post(f"/api/service-requests/{rid}/accept", json={"customer_id": cid, "visit_date": _day(), "visit_time": "99:99"})
    assert r.status_code == 400
    assert _row(no).status == "NEW"
    with SessionLocal() as db:
        assert db.scalar(select(PracticalTask).where(PracticalTask.request_key == f"call:request:{rid}")) is None
    assert staff_a.post(f"/api/service-requests/{rid}/accept", json={"customer_id": str(uuid.uuid4())}).status_code == 422
    assert staff_a.post(f"/api/service-requests/{rid}/reject", json={"reason": "중복 신청"}).status_code == 200
    assert staff_a.post(f"/api/service-requests/{rid}/reject", json={"reason": "중복 신청"}).status_code == 409
    assert staff_a.post(f"/api/service-requests/{rid}/accept", json={"customer_id": cid}).status_code == 200   # 잘못 반려한 신청은 다시 접수


@pytest.mark.parametrize("bad,word", [
    ({"consent": "false"}, "동의"), ({"phone": "없음"}, "연락처"), ({"hospital": ""}, "기관명"), ({"category": "X"}, "신청 구분"), ({"pre_visit": ""}, "사전 방문"),
    ({"visit1_date": "2020-01-01"}, "방문 희망일"), ({"email": "a b"}, "이메일"), ({"symptom": "환자 900101-1234567 결과 이상"}, "환자 정보"),
    ({"visit2_date": _day(5)}, "2순위"), ({"symptom": "x" * 2001}, "증상")])
def test_rejects_bad_input(bad, word):
    r = _send(_form(**bad))
    assert r.status_code == 422 and word in r.json()["detail"]["message"], r.text


def test_public_side_is_closed_or_limited(monkeypatch):
    s = get_settings()
    anon = TestClient(app)
    for path in ("/api/service-requests", f"/api/service-requests/{uuid.uuid4()}/photos/0", "/api/service-requests/qr?url=https://x/request"):
        assert anon.get(path).status_code == 401
    assert anon.post(f"/api/service-requests/{uuid.uuid4()}/accept", json={"customer_id": "x"}).status_code == 401
    assert _send(_form(), headers={"X-Requested-With": "labmediline", "Origin": "https://other.example"}).status_code == 403
    assert _send(_form(), headers={"Origin": "http://testserver"}).status_code == 403
    assert _send(_form(lm_extra="x")).status_code == 400
    assert _send(_form(), [("photos", ("a.png", b"not an image", "image/png"))]).status_code == 422
    assert _send(_form(), [("photos", (f"{i}.png", _png(), "image/png")) for i in range(4)]).status_code == 400
    monkeypatch.setattr(s, "public_request_per_day", 0)
    assert _send(_form()).status_code == 429
    monkeypatch.setattr(s, "public_request_per_day", 100000)
    monkeypatch.setattr(s, "public_request_per_ip_hour", 1)
    sr._hits.clear()
    assert _send(_form()).status_code == 201 and _send(_form()).status_code == 429
    monkeypatch.setattr(s, "public_request_enabled", False)
    assert _send(_form()).status_code == 404 and anon.get("/api/public/request").json()["enabled"] is False


def test_accepted_request_follows_customer_scope(staff_a, staff_b, admin):
    with SessionLocal() as db:
        a, b = (db.scalar(select(User).where(User.email == f"staff.{x}@demo.local")) for x in "ab")
        only_a = allowed_customer_ids(db, a) - allowed_customer_ids(db, b)
        assert only_a
    no = _send(_form(), [("photos", ("a.png", _png(), "image/png"))]).json()["request_no"]
    rid = str(_row(no).request_id)
    assert staff_b.get(f"/api/service-requests/{rid}/photos/0").status_code == 200   # 접수 전: 전 직원
    assert staff_a.post(f"/api/service-requests/{rid}/accept", json={"customer_id": str(next(iter(only_a)))}).status_code == 200
    assert staff_b.get(f"/api/service-requests/{rid}/photos/0").status_code == 404
    assert no not in [x["no"] for x in staff_b.get("/api/service-requests?status=ALL").json()["items"]]
    assert no in [x["no"] for x in admin.get("/api/service-requests?status=ALL").json()["items"]]


def test_contact_and_photos_are_deleted_after_retention(admin):
    no = _send(_form(), [("photos", ("a.png", _png(), "image/png"))]).json()["request_no"]
    with SessionLocal() as db:
        r = db.scalar(select(ServiceRequest).where(ServiceRequest.request_no == no))
        r.created_at = datetime.now(timezone.utc) - timedelta(days=get_settings().public_request_retention_days + 1)
        path = sr.photo_path(r, 0)
        db.commit()
    assert path.exists()
    admin.get("/api/service-requests")
    r = _row(no)
    assert not path.exists() and r.photos == [] and r.purged_at and "0000" not in r.phone and r.symptom   # 업무 내용은 남음


def test_qr(staff_a):
    r = staff_a.get("/api/service-requests/qr", params={"url": "https://example.com/request"})
    assert r.status_code == 200 and r.text.startswith("<svg")
    assert staff_a.get("/api/service-requests/qr", params={"url": "javascript:x/request"}).status_code == 400


def test_only_one_staff_can_claim(staff_a, staff_b, admin):
    from concurrent.futures import ThreadPoolExecutor
    cid, *_ = _device()
    no = _send(_form()).json()["request_no"]
    rid = str(_row(no).request_id)
    with ThreadPoolExecutor(2) as ex:   # 동시에 눌러도 1명만
        codes = list(ex.map(lambda c: c.post(f"/api/service-requests/{rid}/claim").status_code, (staff_a, staff_b)))
    assert sorted(codes) == [200, 409]
    mine, other = (staff_a, staff_b) if codes[0] == 200 else (staff_b, staff_a)
    assert mine.post(f"/api/service-requests/{rid}/claim").status_code == 200                       # 다시 눌러도 그대로
    seen = next(x for x in other.get("/api/service-requests").json()["items"] if x["no"] == no)     # 다른 직원에게도 누가 맡았는지 보임
    assert seen["status"] == "CLAIMED" and seen["handled_by"] and not seen["mine"] and not seen["can_handle"]
    for path, body in (("accept", {"customer_id": cid}), ("reject", {"reason": "중복"}), ("release", {})):
        assert other.post(f"/api/service-requests/{rid}/{path}", json=body).status_code == 409
    assert admin.post(f"/api/service-requests/{rid}/release").json()["status"] == "NEW"              # 관리자는 풀어 줄 수 있음
    assert other.post(f"/api/service-requests/{rid}/claim").status_code == 200


def test_visit_assignee_falls_back_to_same_name_member():
    from app.models import TeamMember
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        nu = User(org_id=u.org_id, email=f"{uuid.uuid4().hex[:8]}@demo.local", name=f"합성팀원{uuid.uuid4().hex[:6]}", role="STAFF", department="", password_hash="x")
        db.add(nu)
        db.flush()
        assert sr.member_for(db, nu.user_id, u.org_id) is None
        m = TeamMember(org_id=u.org_id, name=nu.name)
        db.add(m)
        db.flush()
        assert sr.member_for(db, nu.user_id, u.org_id).member_id == m.member_id and m.user_id is None
        db.add(TeamMember(org_id=u.org_id, name=nu.name))
        db.flush()
        assert sr.member_for(db, nu.user_id, u.org_id) is None   # 동명이인이면 고르지 않음
        db.rollback()


def test_excel_form_download_and_read():
    anon = TestClient(app)
    r = anon.get("/api/public/request/form.xlsx")
    assert r.status_code == 200 and r.content[:2] == b"PK"
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(r.content))
    sheet, cell = next(iter(wb.defined_names["rq_hospital"].destinations))
    wb[sheet][cell.replace("$", "").split(":")[0]] = "합성병원"
    b = io.BytesIO()
    wb.save(b)
    up = anon.post("/api/public/request/excel", files={"file": ("a.xlsx", b.getvalue(), "application/octet-stream")}, headers=H)
    assert up.status_code == 200 and up.json()["fields"] == {"hospital": "합성병원"}
    assert anon.post("/api/public/request/excel", files={"file": ("a.xlsx", b"x", "application/octet-stream")}, headers=H).status_code == 422


def test_assign_to_chosen_staff(staff_a, staff_b, admin):
    no = _send(_form()).json()["request_no"]
    rid = str(_row(no).request_id)
    names = {s["user_id"]: s["name"] for s in staff_a.get("/api/service-requests").json()["staff"]}
    with SessionLocal() as db:
        ids = {x: str(db.scalar(select(User.user_id).where(User.email == f"{x}@demo.local"))) for x in ("staff.a", "staff.b", "admin")}
    assert set(ids.values()) <= set(names)
    before = staff_b.get("/api/me/badges").json()["requests_new"]
    r = staff_a.post(f"/api/service-requests/{rid}/assign", json={"user_id": ids["staff.b"]})
    assert r.status_code == 200 and r.json()["handled_by"] == names[ids["staff.b"]] and not r.json()["mine"]
    assert staff_b.get("/api/me/badges").json()["requests_new"] == before                         # 배정받은 직원의 메뉴 건수에는 남는다
    assert staff_a.post(f"/api/service-requests/{rid}/assign", json={"user_id": ids["staff.a"]}).status_code == 409   # 맡은 직원·관리자만 변경
    assert staff_b.post(f"/api/service-requests/{rid}/assign", json={"user_id": str(uuid.uuid4())}).status_code == 422
    assert staff_b.post(f"/api/service-requests/{rid}/assign", json={"user_id": ids["admin"]}).json()["status"] == "CLAIMED"
    assert admin.post(f"/api/service-requests/{rid}/assign", json={"user_id": ids["staff.a"]}).json()["handled_by"] == names[ids["staff.a"]]


def test_device_suggested_only_when_single_same_model(staff_a):
    from app.models import CustomerAlias
    from app.identify import norm_key
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "admin@demo.local"))
        c = Customer(org_id=u.org_id, canonical_name=f"합성후보{uuid.uuid4().hex[:8]}", region="합성")
        db.add(c)
        db.flush()
        db.add(CustomerAlias(org_id=u.org_id, customer_id=c.customer_id, alias=c.canonical_name, normalized=norm_key(c.canonical_name)))
        d = Device(org_id=u.org_id, customer_id=c.customer_id, model="SYN-77", serial_no="Z" + uuid.uuid4().hex[:8])
        db.add(d)
        db.flush()
        allowed = {c.customer_id}
        r = ServiceRequest(org_id=u.org_id, hospital=c.canonical_name, model="syn-77", serial_no="")
        assert sr.suggest(db, u, allowed, r)["device"]["device_id"] == str(d.device_id)
        db.add(Device(org_id=u.org_id, customer_id=c.customer_id, model="SYN-77", serial_no="Z" + uuid.uuid4().hex[:8]))
        db.flush()
        assert sr.suggest(db, u, allowed, r)["device"] is None
        db.rollback()


# ---------------------------------------------------------------- 설치 요청·AS 요청 구분, 공동 담당(Owner 2026-12-30)
def _ids():
    with SessionLocal() as db:
        return {x: str(db.scalar(select(User.user_id).where(User.email == f"{x}@demo.local"))) for x in ("staff.a", "staff.b", "admin")}


def test_install_request_is_told_apart_by_the_form(staff_a):
    info = TestClient(app).get("/api/public/request").json()["types"]
    assert info["INSTALL"]["label"] == "설치 요청" and set(info["INSTALL"]["categories"]) == {"NEW", "MOVE"} and "FAILURE" in info["AS"]["categories"]
    r = _send(_form(category="FAILURE", device_state=""))
    assert r.status_code == 422 and "장비 상태" in r.json()["detail"]["message"]      # AS 는 장비 상태 필수
    f = _form(category="NEW", symptom="새 장비 설치를 요청합니다")
    del f["device_state"]
    no_i, no_a = _send(f).json()["request_no"], _send(_form(category="QC")).json()["request_no"]
    items = {x["no"]: x for x in staff_a.get("/api/service-requests").json()["items"]}
    assert (items[no_i]["type"], items[no_i]["type_label"], items[no_i]["category_label"], items[no_i]["device_state_label"]) == ("INSTALL", "설치 요청", "신규 설치", None)
    assert (items[no_a]["type"], items[no_a]["type_label"]) == ("AS", "AS 요청")
    cid, _, _, _, uid = _device()
    a = staff_a.post(f"/api/service-requests/{items[no_i]['request_id']}/accept", json={"customer_id": cid, "assignee_ids": [uid], "visit_date": _day()}).json()
    assert a["call"]["title"].startswith("[설치 요청·신규 설치]") and a["call"]["category"] == "INSTALL" and a["call"]["request"]["type_label"] == "설치 요청"
    assert "요청 종류: 설치 요청 - 신규 설치" in a["call"]["detail"] and a["call"]["priority"] == "NORMAL"
    ev = next(e for e in staff_a.get(f"/api/team/events?start={_day()}&end={_day()}").json()["items"] if e["event_id"] == a["event"]["event_id"])
    assert ev["request_type"] == "INSTALL" and not ev["repair_in"]


def _member(uid):
    from app.models import TeamMember
    with SessionLocal() as db:
        u = db.get(User, uuid.UUID(uid))
        m = db.scalar(select(TeamMember).where(TeamMember.user_id == u.user_id))
        if m is None:
            m = TeamMember(org_id=u.org_id, name=u.name, user_id=u.user_id)
            db.add(m)
            db.commit()
        return str(m.member_id)


def test_several_staff_share_one_request(staff_a, staff_b, admin):
    ids = _ids()
    A, B, C = ids["staff.a"], ids["staff.b"], ids["admin"]
    ma, mb, mc = _member(A), _member(B), _member(C)
    x = _send(_form()).json()
    base = f"/api/service-requests/{x['key']}"
    badge = lambda c: c.get("/api/me/badges").json()["requests_new"]   # noqa: E731
    plan = lambda c: next((p for p in c.get("/api/service-requests/plans").json()["items"] if p["request"]["no"] == x["request_no"]), None)   # noqa: E731
    before = badge(staff_b)
    assert staff_a.post(f"{base}/assign", json={"user_ids": []}).status_code == 422
    r = staff_a.post(f"{base}/assign", json={"user_ids": [A, B, A]}).json()
    assert [p["user_id"] for p in r["team"]] == [A, B] and r["mine"]
    assert badge(staff_b) == before and plan(staff_b)["stage"] == "SCHEDULE" and staff_b.get(base).json()["can_handle"]   # 공동 담당도 자기 일로 보인다
    # 한 명이 빠져도 나머지가 이어서 맡는다
    left = staff_a.post(f"{base}/release").json()
    assert left["status"] == "CLAIMED" and [p["user_id"] for p in left["team"]] == [B]
    assert staff_a.post(f"{base}/assign", json={"user_ids": [A]}).status_code == 409
    staff_b.post(f"{base}/assign", json={"user_ids": [B, A]})
    # 접수: 주담당 = 콜 담당자, 일정에는 모두
    cid, *_ = _device()
    a = staff_a.post(f"{base}/accept", json={"customer_id": cid, "assignee_ids": [B, A], "visit_date": _day()})
    assert a.status_code == 200, a.text
    a = a.json()
    assert a["call"]["assignee_id"] == B and len(a["call"]["request"]["team"]) == 2 and a["event"]["assignee_ids"] == [mb, ma] and a["unlinked"] == []
    call = a["call"]["call_id"]
    assert plan(staff_a) and plan(staff_b)
    # 접수 뒤 변경: 콜 담당자와 일정이 함께 바뀌고, 빠진 직원의 '오늘'에서는 사라진다
    r = staff_b.post(f"{base}/assign", json={"user_ids": [C, B]}).json()
    assert [p["user_id"] for p in r["team"]] == [C, B]
    ev = next(e for e in staff_a.get(f"/api/team/events?start={_day()}&end={_day()}").json()["items"] if e["event_id"] == a["event"]["event_id"])
    assert ev["assignee_ids"] == [mc, mb] and plan(admin) and plan(staff_b)
    # 공동 담당 직원이 처리하고 종결할 수 있다
    c = next(i for i in staff_b.get("/api/calls?mine=true&status=OPEN_ALL").json()["items"] if i["call_id"] == call)
    assert c["can_edit"] and c["assignee_id"] == C
    c = staff_b.patch(f"/api/calls/{call}", json={"expected_revision": c["revision"], "status": "IN_PROGRESS"}).json()
    c = staff_b.patch(f"/api/calls/{call}", json={"expected_revision": c["revision"], "status": "COMPLETED", "result": "합성 처리 완료", "resolution": "RESOLVED"})
    assert c.status_code == 200 and plan(admin) is None
    assert staff_b.post(f"{base}/assign", json={"user_ids": [B]}).status_code == 409   # 끝난 건은 바꾸지 않음
