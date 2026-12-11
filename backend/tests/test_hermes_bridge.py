"""Hermes 연결 계층 — 실제 Hermes 없이(가짜 HTTP) 인증·Human Gate·멱등·비상 중지·회로 차단·권한 확인. 합성 데이터만."""
import json
import uuid

import httpx
import pytest

from app import hermes_bridge as hb
from app.config import get_settings
from app.db import SessionLocal
from sqlalchemy import select

from app.models import AuditLog, User, WorkJob
from tests.conftest import client_for

TOKEN = "m" * 40


@pytest.fixture
def cfg(monkeypatch):
    s = get_settings()
    for k, v in {"hermes_enabled": True, "hermes_base_url": "http://hermes.test:8642", "hermes_api_key": "k" * 20,
                 "hermes_mcp_token": TOKEN, "hermes_agent_email": "admin@demo.local", "hermes_owner_email": "admin@demo.local", "hermes_timeout_seconds": 5}.items():
        monkeypatch.setattr(s, k, v)
    hb.BREAKER.ok()
    admin = client_for("admin@demo.local")
    admin.post("/api/admin/hermes/kill", json={"on": False})
    yield admin
    admin.post("/api/admin/hermes/kill", json={"on": False})
    hb.BREAKER.ok()


def rpc(c, method, params=None, id_=1, token=TOKEN):
    return c.post("/api/hermes/mcp", headers={"Authorization": f"Bearer {token}"}, json={"jsonrpc": "2.0", "id": id_, "method": method, "params": params or {}})


def test_mcp_auth_and_tool_list(cfg):
    c = cfg
    assert rpc(c, "tools/list", token="x" * 40).status_code == 401
    r = rpc(c, "initialize", {"protocolVersion": "2025-06-18"})
    assert r.json()["result"]["serverInfo"]["name"] == "labmediline-ops"
    names = {t["name"] for t in rpc(c, "tools/list").json()["result"]["tools"]}
    assert names == {"get_system_status", "list_failed_jobs", "list_failed_documents", "propose_task", "load_tool_group", "call_read_tool", "call_change_tool", "owner_action"}   # SQL 도구 없음, 실행은 owner_action(Owner 지시 처리 중에만)
    st = json.loads(rpc(c, "tools/call", {"name": "get_system_status", "arguments": {}}).json()["result"]["content"][0]["text"])
    assert set(st) == {"work_jobs", "documents", "candidates", "orchestrator_requests", "backup"}
    assert rpc(c, "tools/call", {"name": "run_sql", "arguments": {"q": "drop table x"}}).json()["error"]["code"] == -32602


def test_mcp_disabled_without_token(monkeypatch):
    monkeypatch.setattr(get_settings(), "hermes_mcp_token", "")
    assert rpc(client_for("admin@demo.local"), "tools/list").status_code == 404


def test_propose_is_gated_idempotent_and_never_claimed(cfg):
    c = cfg
    title = "합성 점검 제안 " + uuid.uuid4().hex[:6]
    args = {"title": title, "description": "합성 설명", "action_type": "REPROCESS", "risk": "LOW"}
    a = json.loads(rpc(c, "tools/call", {"name": "propose_task", "arguments": args}).json()["result"]["content"][0]["text"])
    b = json.loads(rpc(c, "tools/call", {"name": "propose_task", "arguments": args}).json()["result"]["content"][0]["text"])
    assert a["created"] is True and b["created"] is False and a["task"]["task_id"] == b["task"]["task_id"]
    assert a["task"]["status"] == "AWAITING_APPROVAL"
    from app import jobs
    with SessionLocal() as db:
        assert jobs.claim(db, uuid.UUID(a["task"]["task_id"])) is None          # 작업 큐가 집어 가지 않음
    staff = client_for("staff.a@demo.local")
    tid = a["task"]["task_id"]
    assert staff.post(f"/api/admin/hermes/tasks/{tid}/decide", json={"decision": "APPROVE"}).status_code == 403
    ok = c.post(f"/api/admin/hermes/tasks/{tid}/decide", json={"decision": "APPROVE", "note": "합성 승인"})
    assert ok.status_code == 200 and ok.json()["status"] == "APPROVED"
    assert c.post(f"/api/admin/hermes/tasks/{tid}/decide", json={"decision": "REJECT"}).status_code == 409
    assert c.post(f"/api/admin/hermes/tasks/{tid}/decide", json={"decision": "STOP"}).json()["status"] == "CANCELLED"
    with SessionLocal() as db:
        acts = [x.action for x in db.query(AuditLog).filter(AuditLog.target_id == tid).all()]
        assert {"hermes.propose", "hermes.task.approve", "hermes.task.stop"} <= set(acts)


def test_instruct_redacts_and_kill_switch_and_breaker(cfg, monkeypatch):
    c = cfg
    sent = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        sent.update(json=json, headers=headers, url=url)
        return httpx.Response(200, json={"choices": [{"message": {"content": "합성 응답"}}], "usage": {"total_tokens": 10}}, request=httpx.Request("POST", url))
    monkeypatch.setattr(hb.httpx, "post", fake_post)
    r = c.post("/api/admin/hermes/instruct", json={"text": "010-1234-5678 로 연락한 건 점검"})   # 2026-12-09: 서버 작업으로 접수 → 결과 조회
    assert r.status_code == 200 and r.json()["masked"] == 1 and "010-1234-5678" not in (r.json()["question"] or "")   # 저장도 가린 문장만
    import time as _t
    for _ in range(100):
        res = c.get(f"/api/admin/hermes/instruct/{r.json()['job_id']}").json()
        if res["status"] in ("SUCCEEDED", "FAILED", "QUARANTINED"):
            break
        _t.sleep(0.1)
    assert res["status"] == "SUCCEEDED" and res["answer"] == "합성 응답", res
    assert any(x["job_id"] == r.json()["job_id"] for x in c.get("/api/admin/hermes/conversation").json()["items"])   # 서버 대화 보관
    assert "010-1234-5678" not in sent["json"]["messages"][-1]["content"] and sent["json"]["messages"][0]["role"] == "system" and "owner_action" in sent["json"]["messages"][0]["content"] and sent["headers"]["X-Hermes-Session-Key"].startswith("labmediline-admin:")
    # 비상 중지 → 지시·MCP 모두 차단, 재시작 후에도 유지(감사 기록 기반)
    assert c.post("/api/admin/hermes/kill", json={"on": True, "reason": "합성"}).json()["killed"] is True
    assert c.post("/api/admin/hermes/instruct", json={"text": "x"}).json()["detail"]["code"] == "KILLED"
    assert rpc(c, "tools/call", {"name": "get_system_status", "arguments": {}}).json()["result"]["isError"] is True
    c.post("/api/admin/hermes/kill", json={"on": False})
    # 회로 차단: 연속 실패 3회 → 열림 → 호출하지 않고 즉시 거절

    def boom(*a, **k):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(hb.httpx, "post", boom)
    codes = []
    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.email == "admin@demo.local"))
        for _ in range(4):
            try:
                hb.instruct(db, owner, "x")
            except hb.HermesUnavailable as e:
                codes.append(e.code)
        db.commit()
    assert codes[:3] == ["CALL_FAILED"] * 3 and codes[3] == "CIRCUIT_OPEN"
    assert c.get("/api/admin/hermes/status").json()["circuit"] == "OPEN"


def test_owner_only(cfg, monkeypatch):
    monkeypatch.setattr(get_settings(), "hermes_owner_email", "someone-else@demo.local")
    assert cfg.get("/api/admin/hermes/status").json()["detail"]["code"] == "OWNER_ONLY"     # 다른 관리자 차단
    monkeypatch.setattr(get_settings(), "hermes_owner_email", "")
    assert cfg.get("/api/admin/hermes/status").status_code == 403                           # 미설정이면 전부 차단


def test_disabled_by_default_and_staff_blocked(monkeypatch):
    monkeypatch.setattr(get_settings(), "hermes_enabled", False)
    monkeypatch.setattr(get_settings(), "hermes_owner_email", "admin@demo.local")
    admin, staff = client_for("admin@demo.local"), client_for("staff.a@demo.local")
    assert admin.post("/api/admin/hermes/instruct", json={"text": "x"}).json()["detail"]["code"] == "DISABLED"
    assert staff.get("/api/admin/hermes/status").status_code == 403
    assert staff.post("/api/admin/hermes/kill", json={"on": True}).status_code == 403


def test_failed_jobs_tool_redacts_errors(cfg):
    with SessionLocal() as db:
        from sqlalchemy import select
        from app.models import User
        u = db.scalar(select(User).where(User.email == "admin@demo.local"))
        db.add(WorkJob(org_id=u.org_id, kind="AGENT_RUN", ref_id=uuid.uuid4(), idempotency_key="hm-test:" + uuid.uuid4().hex, status="FAILED",
                       last_error="연락처 010-9876-5432 오류"))
        db.commit()
    out = json.loads(rpc(cfg, "tools/call", {"name": "list_failed_jobs", "arguments": {"limit": 50}}).json()["result"]["content"][0]["text"])
    assert all("010-9876-5432" not in (i["error"] or "") for i in out["items"])
