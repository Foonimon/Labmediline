"""거래처·장비 기준 정보(초안 Master) 채팅 정정/추가 요청 → 관리자 승인 반영 (Owner 2026-11-28).
기존 시드 정본은 바꾸지 않도록 시험 전용 거래처를 새로 만들어 사용한다."""
import uuid

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Customer, CustomerAlias, CustomerNameHistory, Device, MasterChangeRequest
from tests.conftest import run_chat


def _last_block(c, sid):
    msgs = c.get(f"/api/sessions/{sid}/messages").json()
    items = msgs["items"] if isinstance(msgs, dict) else msgs
    return [m for m in items if m["role"] == "assistant"][-1]


def _approve(admin, rid, ok=200):
    r = admin.post(f"/api/master-changes/{rid}/approve", json={"note": "시험 승인"})
    assert r.status_code == ok, r.text
    return r.json()


def test_chat_correction_flow_create_update_stale_and_permissions(admin, staff_b):
    tag = uuid.uuid4().hex[:6].upper()
    name = f"정정시험병원{tag}"
    # 1) 화면에서 거래처 추가 요청 → 제출 → 승인
    r = admin.post("/api/master-changes", json={"kind": "CREATE", "target_type": "CUSTOMER", "changes": {"canonical_name": name, "region": "시험"}, "reason": "시험"})
    assert r.status_code == 200, r.text
    rid = r.json()["request_id"]
    # A33 §12(A33-ROLE-04): 신규 등록은 제출 즉시 검증 후 반영(관리자 승인 단계 SUPERSEDED). 정정(UPDATE)은 승인 유지.
    r = admin.post(f"/api/master-changes/{rid}/submit")
    assert r.status_code == 200 and r.json()["status"] == "APPLIED"
    cust_id = r.json()["target_id"]
    # 2) 채팅: 장비 추가 요청 → 카드 초안 자동 채움
    sid, run = run_chat(admin, f"{name}에 DPH20 장비 새로 설치됐어 등록해줘 S/N MCT{tag}1")
    assert run["status"] == "COMPLETED"
    blk = _last_block(admin, sid)
    assert blk["content_blocks"]["kind"] == "master_change"
    req = admin.get(f"/api/master-changes/{blk['content_blocks']['request_id']}").json()
    assert req["status"] == "DRAFT" and req["kind"] == "CREATE" and req["target_type"] == "DEVICE"
    assert req["changes"]["serial_no"]["new"] == f"MCT{tag}1" and req["changes"]["model"]["new"] == "DPH20"
    assert req["changes"]["customer_id"]["new"] == cust_id
    # 관리자 목록에는 DRAFT 가 보이지 않음(제출 전)
    assert all(x["status"] != "DRAFT" for x in admin.get("/api/master-changes").json()["items"])
    r = admin.post(f"/api/master-changes/{req['request_id']}/submit")
    assert r.status_code == 200 and r.json()["status"] == "APPLIED"  # 신규 장비 직접 등록(A33 §12)
    dev_id = r.json()["target_id"]
    # 3) 채팅: S/N 정정 (같은 세션 — 앞선 거래처 맥락)
    sid2, run = run_chat(admin, f"{name} MCT{tag}1 시리얼 잘못 등록됐어 실제는 MCT{tag}9야")
    rq = admin.get(f"/api/master-changes/{_last_block(admin, sid2)['content_blocks']['request_id']}").json()
    assert rq["target_id"] == dev_id and rq["changes"]["serial_no"] == {**rq["changes"]["serial_no"], "old": f"MCT{tag}1", "new": f"MCT{tag}9"}
    # 직원 B 는 남의 요청을 볼 수도 승인할 수도 없음
    assert staff_b.get(f"/api/master-changes/{rq['request_id']}").status_code == 404
    assert staff_b.post(f"/api/master-changes/{rq['request_id']}/approve", json={}).status_code == 403
    assert admin.post(f"/api/master-changes/{rq['request_id']}/submit").status_code == 200
    out = _approve(admin, rq["request_id"])
    assert out["status"] == "APPLIED" and out["applied"]["before"]["serial_no"] == f"MCT{tag}1"
    # 4) STALE: 같은 값을 바꾸는 요청 두 건 → 먼저 승인된 뒤 두 번째는 반영 거부
    ids = []
    for nv in ("세팅년월A", "세팅년월B"):
        x = admin.post("/api/master-changes", json={"kind": "UPDATE", "target_type": "DEVICE", "target_id": dev_id, "changes": {"attr:installed_ym": nv}}).json()
        assert admin.post(f"/api/master-changes/{x['request_id']}/submit").status_code == 200
        ids.append(x["request_id"])
    _approve(admin, ids[0])
    r = admin.post(f"/api/master-changes/{ids[1]}/approve", json={})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "STALE"
    # 5) 거래처명 정정: 이름 이력 + 옛 이름 별칭 보존
    x = admin.post("/api/master-changes", json={"kind": "UPDATE", "target_type": "CUSTOMER", "target_id": cust_id, "changes": {"canonical_name": name + "의원"}}).json()
    admin.post(f"/api/master-changes/{x['request_id']}/submit")
    _approve(admin, x["request_id"])
    db = SessionLocal()
    try:
        c = db.get(Customer, uuid.UUID(cust_id))
        assert c.canonical_name == name + "의원"
        aliases = set(db.scalars(select(CustomerAlias.alias).where(CustomerAlias.customer_id == c.customer_id)))
        assert {name, name + "의원"} <= aliases
        assert db.scalar(select(CustomerNameHistory).where(CustomerNameHistory.customer_id == c.customer_id, CustomerNameHistory.old_name == name))
        d = db.get(Device, uuid.UUID(dev_id))
        assert d.serial_no == f"MCT{tag}9" and d.attributes["installed_ym"] == "세팅년월A"
    finally:
        db.close()


def test_symptom_report_is_not_a_master_change(staff_a):
    sid, run = run_chat(staff_a, "다온의원 DPH20 QC 수치가 잘못 나왔어")
    assert run["status"] in ("COMPLETED", "FAILED")
    blk = _last_block(staff_a, sid)
    assert (blk.get("content_blocks") or {}).get("kind") != "master_change"
    db = SessionLocal()
    try:
        assert not db.scalar(select(MasterChangeRequest).where(MasterChangeRequest.session_id == uuid.UUID(sid)))
    finally:
        db.close()


def test_invalid_submit_rejected(staff_a):
    x = staff_a.post("/api/master-changes", json={"kind": "UPDATE", "target_type": "DEVICE", "changes": {"serial_no": ""}}).json()
    r = staff_a.post(f"/api/master-changes/{x['request_id']}/submit")
    assert r.status_code == 422
    assert staff_a.post("/api/master-changes", json={"target_type": "DEVICE", "changes": {"password": "x"}}).status_code == 422
