"""HT-602: AI 서버 혼잡(503) 자동 재시도 — 답 1번·저장 1번, 400 오류 문구 기록, 실패 사유 집계. 모의 Gemini."""
import json
import uuid

import httpx
import pytest
from sqlalchemy import select

from app import hermes_learning as hl
from app.db import SessionLocal
from app.harness import direct_agent
from app.models import AgentRun, User
from tests.direct_mock import call, install, run, text
from tests.test_rv01_audit import ACT, _count, _daon


@pytest.fixture(autouse=True)
def _waits(monkeypatch):
    slept = []
    monkeypatch.setattr(direct_agent.time, "sleep", slept.append)
    return slept


def _fail(monkeypatch, step, bad):
    """bad(n) 이 응답을 주면 그 응답, 아니면 정상. n = HTTP 호출 순번."""
    seen = install(monkeypatch, "staff.a@demo.local", step)
    real, n = direct_agent.GEMINI_TRANSPORT, {"i": 0}

    def h(req):
        n["i"] += 1
        return bad(n["i"]) or real.handle_request(req)
    monkeypatch.setattr(direct_agent, "GEMINI_TRANSPORT", httpx.MockTransport(h))
    return seen, n


def _signals():
    with SessionLocal() as db:
        return hl.tool_gap_signals(db, db.scalar(select(User.org_id).where(User.email == "staff.a@demo.local")), 1)


def _answers(client, sid):
    return [m for m in client.get(f"/api/sessions/{sid}/messages").json()["items"] if m["role"] == "assistant"]


def test_busy_after_save_retries_and_saves_once(staff_a, monkeypatch, _waits):
    """저장 도구가 실행된 뒤 모든 모델이 두 바퀴 503 → 기다렸다 이어서 답 1번, 저장 1번."""
    args = ACT(_daon(), "7")
    before = _count("7")
    seen, n = _fail(monkeypatch, lambda i, last: text("통화 기록을 남겼습니다.") if last else call("record_activity", args), lambda i: httpx.Response(503, json={}) if 2 <= i <= 5 else None)
    sid, r, b = run(staff_a, "통화 기록해줘")
    assert r["status"] == "COMPLETED" and _count("7") - before == 1
    assert len(_answers(staff_a, sid)) == 1 and _waits == [2, 5] and b["agent_usage"]["busy_retries"] == 2
    assert _signals()["recovered_after_busy"] >= 1


def test_gives_up_after_three_waits_and_reason_is_counted(staff_a, monkeypatch, _waits):
    before = _signals()["failed_runs"].get("DIRECT_GEMINI_HTTP_503", 0)
    _, n = _fail(monkeypatch, lambda i, last: text("답"), lambda i: httpx.Response(503, json={"error": {"status": "UNAVAILABLE", "message": "overloaded"}}))
    sid, r, _ = run(staff_a, "합성 질문")
    assert r["status"] == "FAILED" and _waits == [2, 5, 10] and len(_answers(staff_a, sid)) == 1
    s = _signals()
    assert s["failed_runs"]["DIRECT_GEMINI_HTTP_503"] == before + 1
    assert s["model_errors"][0]["detail"] == "UNAVAILABLE overloaded" and s["model_errors"][0]["calls"] == [503] * n["i"]


def test_400_is_not_repeated_and_body_is_recorded(staff_a, monkeypatch, _waits):
    """400 은 기다렸다 반복하지 않는다. 새 도구를 뺀 요청 1번까지도 거부되면 실패하고 문구를 남긴다(연락처는 가림)."""
    _, n = _fail(monkeypatch, lambda i, last: text("답"), lambda i: httpx.Response(400, json=[{"error": {"status": "INVALID_ARGUMENT", "message": "bad field 010-1234-5678"}}]))
    _, r, _ = run(staff_a, "합성 질문")
    assert r["status"] == "FAILED" and r["error_code"] == "DIRECT_GEMINI_HTTP_400" and n["i"] == 2 and _waits == []
    with SessionLocal() as db:
        f = db.get(AgentRun, uuid.UUID(r["run_id"])).plan["ai_first_failed"]
    assert f["detail"] == "INVALID_ARGUMENT bad field [전화번호]" and f["calls"] == [400, 400]
    assert _signals()["model_errors"][0]["detail"] == f["detail"]


def test_400_recovered_without_new_tools_keeps_reason(staff_a, monkeypatch):
    _fail(monkeypatch, lambda i, last: text("답"), lambda i: httpx.Response(400, json={"error": {"message": "Invalid schema"}}) if i == 1 else None)
    sid, r, b = run(staff_a, "합성 질문")
    e = _signals()["model_errors"][0]
    assert r["status"] == "COMPLETED" and e["answered"] and e["detail"] == "Invalid schema"
    assert "Invalid schema" not in json.dumps(b, ensure_ascii=False)
