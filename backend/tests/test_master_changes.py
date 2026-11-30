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
