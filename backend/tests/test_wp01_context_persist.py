"""WP01 C02 (A33 §3.2 / R-AI31-03): 거래처 전환·특이사항 기록이 세션의 업무 상태를 지우지 않는다."""
import uuid

from app.db import SessionLocal
from app.harness import planner
from app.models import ChatSession, Customer
from tests.test_h01_s014 import scenario, send  # noqa: F401

WORK_STATE = {"task": {"task_id": "t-1", "original_request": "원 요청", "status": "IN_PROGRESS"},
              "pending_calendar": {"run_id": "r-1", "proposal_id": "p-1"},
              "last_models": ["AU480"], "inventory_model_mentions": [{"model": "AU480"}]}


def _names(data):
    with SessionLocal() as db:
        return [db.get(Customer, uuid.UUID(c)).canonical_name for c in sorted(data["matches"])[:2]]


def test_planner_customer_switch_resets_entities_only(scenario):  # noqa: F811
    data, _, _ = scenario
    a, b = sorted(data["matches"])[:2]
    _, name_b = _names(data)
    with SessionLocal() as db:
        org = db.get(Customer, uuid.UUID(a)).org_id
        ctx = {"customer_id": a, "device_id": str(uuid.uuid4()), "chosen": True, **WORK_STATE}
        allowed = {uuid.UUID(a), uuid.UUID(b)}
        p = planner.plan(db, org, allowed, f"{name_b} 장비 알려줘", ctx)
    out = p["session_context"]
    assert out["customer_id"] == b
    assert "device_id" not in out or out["device_id"] != ctx["device_id"]  # 장비 맥락은 초기화
    assert "chosen" not in out
    for k, v in WORK_STATE.items():  # 업무 상태는 보존
        assert out[k] == v, k


def test_session_work_state_survives_legacy_customer_switch(scenario):  # noqa: F811
    data, staff, _ = scenario
    name_a, name_b = _names(data)
    sid = staff.post("/api/sessions", json={}).json()["session_id"]
    send(staff, sid, f"{name_a} 장비 모델 알려줘")
    with SessionLocal() as db:
        s = db.get(ChatSession, uuid.UUID(sid))
        s.context = {**(s.context or {}), "pending_calendar": {"run_id": "r-x", "proposal_id": "p-x"}}
        db.commit()
    send(staff, sid, f"{name_b} 장비 모델 알려줘")
    with SessionLocal() as db:
        ctx = db.get(ChatSession, uuid.UUID(sid)).context
    assert ctx["pending_calendar"] == {"run_id": "r-x", "proposal_id": "p-x"}
    assert ctx["task"]["original_request"].startswith(name_b)
    assert ctx["customer_id"] == sorted(data["matches"])[1]
