"""C12 (A33 §12 / A33-ROLE-04 / A33-MASTER-01): 직원 신규 거래처·장비 직접 등록 — 관리자 사전 승인 없음.
기존 Master 정정(UPDATE)은 기존 승인 정책 유지."""
import uuid

from sqlalchemy import select

from app.db import SessionLocal
from app.models import AuditLog, Customer, CustomerAlias, Device, DeviceEvent


def _draft(c, target_type, changes, kind="CREATE", target_id=None):
    r = c.post("/api/master-changes", json={"kind": kind, "target_type": target_type, "changes": changes, "target_id": target_id,
                                            "reason": "C12 합성 시험"})
    assert r.status_code in (200, 201), r.text
    return r.json()["request_id"]


def test_staff_creates_customer_and_device_directly(staff_a):
    name = "C12합성의원" + uuid.uuid4().hex[:6]
    rid = _draft(staff_a, "CUSTOMER", {"canonical_name": name, "region": "합성시"})
    r = staff_a.post(f"/api/master-changes/{rid}/submit", json={})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "APPLIED"
    with SessionLocal() as db:
        c = db.scalar(select(Customer).where(Customer.canonical_name == name))
        assert c is not None and db.scalar(select(CustomerAlias).where(CustomerAlias.customer_id == c.customer_id))
        assert db.scalar(select(AuditLog).where(AuditLog.action == "master_change.direct_create", AuditLog.target_id == str(c.customer_id)))
        cid = str(c.customer_id)
    serial = "C12-SN-" + uuid.uuid4().hex[:6]
    rid2 = _draft(staff_a, "DEVICE", {"customer_id": cid, "model": "LX-7180", "serial_no": serial})
    r2 = staff_a.post(f"/api/master-changes/{rid2}/submit", json={})
    assert r2.status_code == 200 and r2.json()["status"] == "APPLIED", r2.text
    with SessionLocal() as db:
        d = db.scalar(select(Device).where(Device.serial_no == serial))
        assert d and str(d.customer_id) == cid and d.status == "ACTIVE"
        assert db.scalar(select(DeviceEvent).where(DeviceEvent.device_id == d.device_id, DeviceEvent.event_type == "INSTALL"))
    # 같은 S/N 중복은 등록 불가
    rid3 = _draft(staff_a, "DEVICE", {"customer_id": cid, "model": "LX-7180", "serial_no": serial})
    assert staff_a.post(f"/api/master-changes/{rid3}/submit", json={}).status_code == 422


def test_same_name_customer_needs_confirmation_and_region(staff_a):
    # 공용 합성 거래처명(다온의원 등)은 다른 시험의 식별을 흐리므로 고유 이름으로 동명 상황을 만든다
    base = "C12동명의원" + uuid.uuid4().hex[:6]
    first = _draft(staff_a, "CUSTOMER", {"canonical_name": base, "region": "합성북도"})
    assert staff_a.post(f"/api/master-changes/{first}/submit", json={}).json()["status"] == "APPLIED"
    rid = _draft(staff_a, "CUSTOMER", {"canonical_name": base})
    r = staff_a.post(f"/api/master-changes/{rid}/submit", json={})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "DUPLICATE_SUSPECT"  # 자동 생성·병합 없음
    assert staff_a.post(f"/api/master-changes/{rid}/submit", json={"confirm_new": True}).status_code == 422  # 지역 필수
    rid2 = _draft(staff_a, "CUSTOMER", {"canonical_name": base, "region": "합성남도"})
    r2 = staff_a.post(f"/api/master-changes/{rid2}/submit", json={"confirm_new": True})
    assert r2.status_code == 200 and r2.json()["status"] == "APPLIED"
    with SessionLocal() as db:
        assert len(list(db.scalars(select(Customer).where(Customer.canonical_name == base)))) == 2


def test_update_still_requires_admin_and_scope_enforced(staff_a, staff_b):
    with SessionLocal() as db:
        d = db.scalar(select(Device).where(Device.model == "DPH20").limit(1))
        mir = db.scalar(select(Customer.customer_id).where(Customer.canonical_name == "미르병원"))
    rid = _draft(staff_a, "DEVICE", {"serial_no": "C12-UPD-" + uuid.uuid4().hex[:6]}, kind="UPDATE", target_id=str(d.device_id))
    r = staff_a.post(f"/api/master-changes/{rid}/submit", json={})
    # Owner 2026-12-14 결정 변경: 기존 거래처·장비 정정도 직원이 바로 반영(이전: 관리자 승인 대기). 권한 범위 검사는 그대로(아래).
    try:
        assert r.status_code == 200 and r.json()["status"] == "APPLIED", r.text
    finally:   # 공용 합성 seed 장비를 다른 시험이 그대로 쓰므로 원래 S/N 으로 되돌림
        with SessionLocal() as db:
            db.get(Device, d.device_id).serial_no = d.serial_no; db.commit()
    rid2 = _draft(staff_b, "DEVICE", {"customer_id": str(mir), "model": "LX-7180", "serial_no": "C12-X-" + uuid.uuid4().hex[:6]})
    assert staff_b.post(f"/api/master-changes/{rid2}/submit", json={}).status_code == 422  # 권한 밖 거래처에 장비 등록 불가
