"""Run endpoints must hide verified schedule claims when their scope changes."""
import uuid

from sqlalchemy import select

from app.db import SessionLocal
from app.models import User, UserCustomerScope
from tests.test_a33_live_owner import _enable, _gemini, _network
from tests.test_gemini_plan import api_send
from tests.test_h01_s014 import scenario  # noqa: F401


def test_revoked_scope_hides_live_claims_from_get_and_idempotent_post(scenario, monkeypatch):  # noqa: F811
    data, staff, _ = scenario
    _enable(monkeypatch, data)
    text = "합성 기준 병원 장비 모델 알려줘"

    def decide(contract, turn):
        if turn == 1:
            return {"action": "CALL", "intent": "READ", "objective": "장비 조회",
                    "calls": [{"tool": "list_devices", "args": {"customer_id": data["ref"]}}]}
        ref = contract["results"][-1]["ref"]
        statement = "장비 모델은 3100입니다."
        return {
            "action": "DONE", "intent": "READ", "objective": "장비 조회", "answer_refs": [ref], "result_ref": ref,
            "final_response": {
                "objective": "장비 조회", "completion_status": "COMPLETED",
                "claims": [{"claim_id": "C1", "kind": "ROW_FIELD", "evidence_ref": ref,
                            "record_id_field": "device_id", "record_id": data["old"],
                            "field_path": "model", "value": "3100", "statement": statement}],
                "segments": [{"kind": "FACT", "text": statement, "claim_id": "C1"}],
            },
        }

    handler, _ = _gemini(decide)
    _network(monkeypatch, handler)
    run = api_send(staff, text)
    assert run["verification"]["claims"][0]["status"] == "VERIFIED"
    with SessionLocal() as db:
        staff_id = db.scalar(select(User.user_id).where(User.email == f"h01-staff-{data['suffix']}@demo.local"))
        db.delete(db.get(UserCustomerScope, (staff_id, uuid.UUID(data["ref"]))))
        db.commit()

    session_id = run["session_id"]
    detail = staff.get(f"/api/v1/agent/runs/{run['run_id']}")
    assert detail.status_code == 200
    assert detail.json()["assistant_message"]["content_blocks"]["kind"] == "scope_revoked"
    redacted = {"status": "NOT_VERIFIED", "reason": "SCOPE_CHANGED"}
    assert detail.json()["verification"] == redacted
    duplicate = staff.post("/api/v1/agent/runs", json={
        "session_id": session_id, "text": text, "provider": "test_gemini", "request_id": run["request_id"],
    })
    assert duplicate.status_code == 202
    assert duplicate.json()["created"] is False
    assert duplicate.json()["verification"] == redacted
