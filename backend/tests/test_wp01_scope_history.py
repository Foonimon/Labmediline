"""WP01 (A33 §4.5): 권한 회수 후 과거 AI 답변의 거래처 근거 재노출 차단. R1 이후 direct 에이전트(Mock Gemini) 기준."""
import uuid

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Customer, User, UserCustomerScope
from tests.direct_mock import call, install, text
from tests.test_h01_s014 import scenario  # noqa: F401


def _email(data):
    return f"h01-staff-{data['suffix']}@demo.local"


def _staff_id(data):
    with SessionLocal() as db:
        return db.scalar(select(User.user_id).where(User.email == _email(data)))


def _ask_devices(monkeypatch, data, staff, target):
    with SessionLocal() as db:
        name = db.get(Customer, uuid.UUID(target)).canonical_name
    install(monkeypatch, _email(data), lambda n, last: call("list_devices", {"customer_id": target}) if n == 1
            else text(f"{name} 설치 장비를 조회했습니다."))
    sid = staff.post("/api/sessions", json={}).json()["session_id"]
    r = staff.post("/api/v1/agent/runs", json={"session_id": sid, "text": f"{name} 장비 모델 알려줘", "request_id": uuid.uuid4().hex})
    run = staff.get(f"/api/v1/agent/runs/{r.json()['run_id']}").json()
    return name, sid, run


def test_ai_answer_hidden_after_scope_revoked(scenario, monkeypatch):  # noqa: F811
    data, staff, _ = scenario
    target = sorted(data["matches"])[0]
    name, sid, run = _ask_devices(monkeypatch, data, staff, target)
    assert run["status"] == "COMPLETED", run
    answer = [m for m in staff.get(f"/api/sessions/{sid}/messages").json()["items"] if m["role"] == "assistant"][-1]
    assert answer["content_blocks"].get("kind") != "scope_revoked" and target in str(answer["content_blocks"]["evidence"])

    with SessionLocal() as db:
        db.delete(db.get(UserCustomerScope, (_staff_id(data), uuid.UUID(target))))
        db.commit()
    msgs = staff.get(f"/api/sessions/{sid}/messages").json()["items"]
    answer = [m for m in msgs if m["role"] == "assistant"][-1]
    assert answer["content_blocks"]["kind"] == "scope_revoked"
    assert name not in answer["content"]
    detail = staff.get(f"/api/v1/agent/runs/{run['run_id']}").json()
    assert detail["verification"] == {"status": "NOT_VERIFIED", "reason": "SCOPE_CHANGED"}
    assert any(m["role"] == "user" and name in m["content"] for m in msgs)  # 본인 질문 원문은 유지


def test_ai_answer_still_visible_when_other_scope_changes(scenario, monkeypatch):  # noqa: F811
    data, staff, _ = scenario
    target = sorted(data["matches"])[1]
    _, sid, _ = _ask_devices(monkeypatch, data, staff, target)
    with SessionLocal() as db:  # 관련 없는 거래처 권한만 회수
        db.delete(db.get(UserCustomerScope, (_staff_id(data), uuid.UUID(data["similar"]))))
        db.commit()
    answer = [m for m in staff.get(f"/api/sessions/{sid}/messages").json()["items"] if m["role"] == "assistant"][-1]
    assert answer["content_blocks"].get("kind") != "scope_revoked"
