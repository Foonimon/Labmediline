"""Live routing with a mocked Gemini HTTP boundary and isolated PostgreSQL."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import uuid

import httpx
import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.harness.practical import today
from app.harness.schedule_contract import period_range
from app.models import Device, TeamEvent
from tests.test_a31_ai_first import ev, fixture_roster, sid
from tests.test_a33_live_owner import _enable, _gemini, _network
from tests.test_gemini_plan import api_send, call
from tests.test_h01_s014 import block, scenario  # noqa: F401


def _read_answer(row, claims, *, completion="COMPLETED"):
    ref = row["ref"]
    return {
        "action": "DONE", "intent": "READ", "objective": "조회",
        "result_ref": ref, "answer_refs": [ref],
        "final_response": {
            "objective": "조회", "completion_status": completion,
            "claims": [
                {"claim_id": f"C{i}", "evidence_ref": ref, **claim}
                for i, claim in enumerate(claims, 1)
            ],
            "segments": [
                {"kind": "FACT", "claim_id": f"C{i}", "text": claim["statement"]}
                for i, claim in enumerate(claims, 1)
            ] + ([{"kind": "LIMITATION", "text": "확인할 수 있는 범위의 결과입니다."}]
                 if completion == "NO_RESULTS" else []),
        },
    }


def test_model_context_survives_mock_web_then_uses_exact_counts_in_one_turn(scenario, monkeypatch):
    data, staff, _ = scenario
    with SessionLocal() as db:
        org = db.get(Device, uuid.UUID(data["old"])).org_id
        for customer, model in (
            (data["ref"], "7180"),
            (data["ref"], "합성분석기, 7180(E+ID"),
            (data["other"], "7180(E+ID"),
            (data["other"], "71800"),
            (data["forbidden"], "7180"),
        ):
            db.add(Device(org_id=org, customer_id=uuid.UUID(customer), model=model,
                          serial_no=f"SYN-{uuid.uuid4()}", status="ACTIVE"))
        db.commit()
    _enable(monkeypatch, data)

    def decide(contract, _):
        text = contract["task"]["original_request"]
        if "웹 검색" in text:
            assert contract["tools"] == [] and contract["harness_context"]["mock_web"]
            return {"action": "DONE", "intent": "GENERAL", "objective": "웹 검색 상태",
                    "answer": "실제 검색 결과를 제공할 수 없습니다."}
        row, = contract["results"]
        assert row["tool"] == "search_devices_org"
        result = row["result"]
        assert len(result["records"]) == 1
        expected_model, customers, devices = ("71800", 1, 1) if "71800" in text else ("7180", 2, 3)
        assert result["scope"]["models"] == [expected_model]
        assert (result["total_count"], result["total_device_count"]) == (customers, devices)
        return _read_answer(row, [
            {"kind": "RESULT_FIELD", "field_path": "total_count", "value": customers,
             "statement": f"{expected_model} 장비를 보유한 거래처 수는 {customers}곳입니다."},
            {"kind": "RESULT_FIELD", "field_path": "total_device_count", "value": devices,
             "statement": f"{expected_model} 장비 대수는 {devices}대입니다."},
        ])

    handler, rounds = _gemini(decide)
    _network(monkeypatch, handler)
    session = sid(staff)
    first = api_send(staff, "합성 장비 7180에 대해 웹 검색 후 보고해", session)
    assert first["assistant_message"]["content"].startswith("MOCK — 실제 웹 검색 아님\n")
    second = api_send(staff, "우리 거래처 병원엔 몇 개나 있어?", session)
    assert second["status"] == "COMPLETED", second
    assert block(second)["harness_grounded"] is True
    assert "2곳" in second["assistant_message"]["content"] and "3대" in second["assistant_message"]["content"]
    third = api_send(staff, "71800 장비를 보유한 거래처엔 몇 대 있어?", session)
    assert third["status"] == "COMPLETED", third
    assert block(third)["harness_grounded"] is True
    assert len(rounds) == 3


def test_schedule_followup_requeries_previous_scope_before_single_model_response(scenario, monkeypatch):
    data, staff, admin = scenario
    _, member_a, member_b = fixture_roster(data, staff, admin)
    week = period_range("NEXT_WEEK", now=datetime.now(timezone.utc))
    event_a = ev(staff, week.start, member_a, "합성 일정 A")
    event_b = ev(admin, week.end, member_b, "합성 일정 B")
    hidden = ev(admin, week.end, member_b, "합성 권한 외 일정", data["forbidden"])
    _enable(monkeypatch, data)

    def decide(contract, n):
        if n == 1:
            assert not contract["results"]
            return call("get_schedule", {"period": "NEXT_WEEK", "scope": "TEAM"})
        row, = contract["results"]
        assert row["tool"] == "get_schedule"
        items = row["result"]["records"]
        assert {x["event_id"] for x in items} == {event_a, event_b}
        assert hidden not in str(row)
        if n == 3:
            assert row["args"]["period"] == "EXPLICIT"
            assert row["args"]["scope"] == "TEAM"
            assert row["args"]["start"] == week.start.isoformat()
        return _read_answer(row, [
            {"kind": "ROW_FIELD", "record_id_field": "event_id", "record_id": item["event_id"],
             "field_path": "assignees.0.name", "value": item["assignees"][0]["name"],
             "statement": f"담당자는 {item['assignees'][0]['name']}입니다."}
            for item in items
        ])

    handler, rounds = _gemini(decide)
    _network(monkeypatch, handler)
    session = sid(staff)
    first = api_send(staff, "다음주 전체 직원 일정 알려줘", session)
    assert first["status"] == "COMPLETED", first
    followup = api_send(staff, "그 두 일정은 누구 담당이야?", session)
    assert followup["status"] == "COMPLETED", followup
    assert block(followup)["harness_grounded"] is True
    assert "합성 직원 A" in followup["assistant_message"]["content"]
    assert "합성 직원 B" in followup["assistant_message"]["content"]
    assert len(rounds) == 3


def test_live_schedule_network_failure_cannot_fall_back_to_rule_engine_write(scenario, monkeypatch):
    data, staff, admin = scenario
    org, _, _ = fixture_roster(data, staff, admin)
    _enable(monkeypatch, data)
    handler, rounds = _gemini(lambda *_: httpx.Response(503, json={"error": {"code": 503}}))
    _network(monkeypatch, handler)
    request = api_send(staff, "다음주 수요일 합성 직원 A 일정 잡아줘")
    assert request["status"] == "FAILED", request
    assert block(request)["execution_route"] == "AI_FIRST_TRIAL"
    with SessionLocal() as db:
        assert db.scalar(select(TeamEvent).where(TeamEvent.org_id == org)) is None
    assert len(rounds) == 1


def test_explicit_web_only_stops_before_http_with_mock_disclosure(scenario, monkeypatch):
    data, staff, _ = scenario
    _enable(monkeypatch, data)
    def no_network(*_):
        raise AssertionError("Exclusively web-sourced requests cannot use local or model data")
    _network(monkeypatch, no_network)
    request = api_send(staff, "웹 검색만 해서 보고해줘")
    assert request["status"] == "FAILED", request
    assert request["assistant_message"]["content"].startswith("MOCK — 실제 웹 검색 아님\n")
    assert block(request)["evidence"]["llm_plan"]["reason"] == "SOURCE_SCOPE_UNAVAILABLE"


@pytest.mark.parametrize("interruption", ["none", "503", "cancel_before", "cancel_after"])
def test_live_gemini_moves_another_users_event_and_keeps_commit_receipt(scenario, monkeypatch, interruption):
    data, staff, admin = scenario
    _, _, member = fixture_roster(data, staff, admin)
    tomorrow = today() + timedelta(days=1)
    destination = tomorrow + timedelta(days=1)
    event = ev(admin, tomorrow, member, "합성 이동 대상 연락")
    _enable(monkeypatch, data)

    def cancel(contract):
        run_id = contract["task"]["task_id"]
        # The cancellation connection is independent of this worker's context.
        with ThreadPoolExecutor(max_workers=1) as executor:
            return executor.submit(staff.post, f"/api/v1/agent/runs/{run_id}/cancel").result(timeout=5)

    def decide(contract, n):
        if n == 1:
            fresh, = contract["results"]
            assert fresh["tool"] == "get_schedule"
            row, = fresh["result"]["records"]
            assert row["event_id"] == event
            assert any(tool["name"] == "apply_schedule" for tool in contract["tools"])
            if interruption == "cancel_before":
                assert cancel(contract).status_code == 200
            return call("apply_schedule", {"operations": [{
                "operation": "UPDATE", "event_id": event, "expected_fingerprint": row["fingerprint"],
                "start_date": destination.isoformat(),
            }]})
        evidence = contract["results"][-1]
        receipt, = evidence["result"]["records"]
        assert evidence["tool"] == "apply_schedule" and receipt["status"] == "APPLIED"
        assert receipt["start_date"] == destination.isoformat()
        if interruption == "cancel_after":
            cancelled = cancel(contract)
            assert cancelled.status_code == 409
            assert cancelled.json()["detail"]["code"] == "SCHEDULE_ALREADY_MUTATED"
        if interruption == "503":
            return httpx.Response(503, json={"error": {"code": 503}})
        return _read_answer(evidence, [{
            "kind": "ROW_FIELD", "record_id_field": "event_id", "record_id": event,
            "field_path": "status", "value": "APPLIED", "statement": "일정 상태는 적용 완료입니다.",
        }])

    handler, rounds = _gemini(decide)
    _network(monkeypatch, handler)
    response = api_send(staff, "합성 직원 B의 내일 연락 일정을 모레로 옮겨줘")
    if interruption == "cancel_before":
        assert response["status"] == "CANCELLED", response
        assert len(rounds) == 1
        with SessionLocal() as db:
            assert db.get(TeamEvent, uuid.UUID(event)).start_date == tomorrow
        assert admin.get("/api/personal-agent").json()["schedule_notifications"] == []
        return
    assert response["status"] == "COMPLETED", response
    assert len(rounds) == 2
    blocks = block(response)
    change, = blocks["calendar_changes"]
    assert change["before"]["start_date"] == tomorrow.isoformat()
    assert change["after"]["start_date"] == destination.isoformat()
    assert blocks["harness_grounded"] is (interruption != "503")
    if interruption == "503":
        assert response["assistant_message"]["content"].startswith("[제한 모드")
    with SessionLocal() as db:
        assert db.get(TeamEvent, uuid.UUID(event)).start_date == destination
    notifications = admin.get("/api/personal-agent").json()["schedule_notifications"]
    assert len(notifications) == 1 and notifications[0]["change_id"] == change["change_id"]
