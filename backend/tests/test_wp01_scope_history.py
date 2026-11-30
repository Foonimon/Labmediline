"""WP01 (A33 §4.5): 권한 회수 후 제한 모드(규칙 경로) 과거 답변의 거래처 근거 재노출 차단."""
import uuid

from sqlalchemy import select

from app.db import SessionLocal
from app.models import User, UserCustomerScope
from tests.test_h01_s014 import scenario, send  # noqa: F401


def _staff_id(data):
    with SessionLocal() as db:
        return db.scalar(select(User.user_id).where(User.email == f"h01-staff-{data['suffix']}@demo.local"))


def test_legacy_answer_hidden_after_scope_revoked(scenario):  # noqa: F811
    data, staff, _ = scenario
    target = sorted(data["matches"])[0]
    with SessionLocal() as db:
        from app.models import Customer
        name = db.get(Customer, uuid.UUID(target)).canonical_name
    sid = staff.post("/api/sessions", json={}).json()["session_id"]
    run = send(staff, sid, f"{name} 장비 모델 알려줘")
    assert run["status"] in ("COMPLETED", "NEEDS_INPUT"), run
    msgs = staff.get(f"/api/sessions/{sid}/messages").json()["items"]
    answer = [m for m in msgs if m["role"] == "assistant"][-1]
    assert answer["content_blocks"].get("kind") != "scope_revoked"
    ev = answer["content_blocks"].get("evidence") or {}
    assert target in str(ev) or target in str(answer["content_blocks"]), "legacy 답변이 거래처 근거를 기록해야 함"

    with SessionLocal() as db:
        db.delete(db.get(UserCustomerScope, (_staff_id(data), uuid.UUID(target))))
        db.commit()
    msgs = staff.get(f"/api/sessions/{sid}/messages").json()["items"]
    answer = [m for m in msgs if m["role"] == "assistant"][-1]
    assert answer["content_blocks"]["kind"] == "scope_revoked"
    assert name not in answer["content"]
    detail = staff.get(f"/api/v1/agent/runs/{run['run_id']}").json()
    assert detail["verification"] == {"status": "NOT_VERIFIED", "reason": "SCOPE_CHANGED"}
    # 사용자 자신의 질문 원문은 본인 기록이므로 유지
    assert any(m["role"] == "user" and name in m["content"] for m in msgs)


def test_legacy_answer_still_visible_when_other_scope_changes(scenario):  # noqa: F811
    data, staff, _ = scenario
    target = sorted(data["matches"])[1]
    with SessionLocal() as db:
        from app.models import Customer
        name = db.get(Customer, uuid.UUID(target)).canonical_name
    sid = staff.post("/api/sessions", json={}).json()["session_id"]
    send(staff, sid, f"{name} 장비 모델 알려줘")
    with SessionLocal() as db:  # 관련 없는 거래처 권한만 회수
        db.delete(db.get(UserCustomerScope, (_staff_id(data), uuid.UUID(data["similar"]))))
        db.commit()
    answer = [m for m in staff.get(f"/api/sessions/{sid}/messages").json()["items"] if m["role"] == "assistant"][-1]
    assert answer["content_blocks"].get("kind") != "scope_revoked"
