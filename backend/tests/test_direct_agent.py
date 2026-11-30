"""직접 대화형 에이전트(Owner 2026-11-30): 일반 AI 채팅 + 회사 DB 도구. 외부 호출은 MockTransport 만 사용."""
import json
import uuid

import httpx
import httpx2
import pytest

from app.config import get_settings
from app.harness import direct_agent
from app.providers import test_ai
from app.providers.base import ModelResponse
from tests.conftest import run_chat


def _last_assistant(c, sid):
    return [m for m in c.get(f"/api/sessions/{sid}/messages").json()["items"] if m["role"] == "assistant"][-1]


@pytest.fixture
def gemini_on(monkeypatch):
    s = get_settings()
    for k, v in {"chat_agent_mode": "direct", "test_ai_enabled": True, "test_ai_gemini_api_key": "synthetic-key",
                 "test_ai_users": "staff.a@demo.local,staff.b@demo.local"}.items():
        monkeypatch.setattr(s, k, v)
    yield
    direct_agent.GEMINI_TRANSPORT = None


def _gemini_script(steps):
    """steps: list of callables(messages)->assistant message dict. Records request bodies."""
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        msg = steps[min(len(seen) - 1, len(steps) - 1)](body["messages"])
        return httpx.Response(200, json={"choices": [{"message": msg}], "usage": {"prompt_tokens": 100, "completion_tokens": 20}})
    return handler, seen


def _call(name, args, cid="c1"):
    return {"role": "assistant", "content": None,
            "tool_calls": [{"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}}]}


def _last_tool(messages):
    return json.loads([m for m in messages if m["role"] == "tool"][-1]["content"])


def test_gemini_direct_uses_db_tools_and_general_knowledge(staff_a, gemini_on):
    def s1(m):
        return _call("resolve_customer", {"query": "다온"})

    def s2(m):
        cid = _last_tool(m)["records"][0]["customer_id"]
        return _call("list_devices", {"customer_id": cid}, "c2")

    def s3(m):
        models = [r["model"] for r in _last_tool(m)["records"]]
        return {"role": "assistant", "content": f"다온의원 설치 장비는 {', '.join(models)} 입니다. A1c는 당화혈색소를 뜻합니다."}
    handler, seen = _gemini_script([s1, s2, s3])
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(handler)
    sid, run = run_chat(staff_a, "다온 a1c 장비 뭐야?", provider="test_gemini")
    assert run["status"] == "COMPLETED", run
    a = _last_assistant(staff_a, sid)
    b = a["content_blocks"]
    assert b["execution_route"] == "DIRECT_AGENT" and b["provider"] == "test_gemini"
    assert [t["tool"] for t in b["evidence"]["direct_tools"]] == ["resolve_customer", "list_devices"]
    assert all(t["status"] == "OK" for t in b["evidence"]["direct_tools"])
    assert "LX-7180" in a["content"] and "당화혈색소" in a["content"] and "[제한 모드" not in a["content"]
    # Owner 2026-11-30: 직접 경로에는 답변 검증기 없음 — AI 답을 그대로 전달
    assert b["verification"]["status"] == "NOT_RUN" and not a["content"].startswith("[검증 차단")
    # 모델에는 짧은 시스템 지침 + 대화 + 도구 정의만 — 회사 DB 원문을 미리 밀어 넣지 않는다
    first = seen[0]
    assert first["model"] == "gemini-3.5-flash-lite"  # Owner: Sonnet 전환 전까지 flash-lite 고정
    assert [c["status"] for c in b["agent_usage"]["calls"]] == [200, 200, 200]
    assert first["messages"][0]["role"] == "system" and len(first["messages"]) == 2
    assert {t["function"]["name"] for t in first["tools"]} >= {"resolve_customer", "search_failure_cases", "prepare_visit"}


def test_scope_is_enforced_on_tool_calls(staff_b, gemini_on):
    from app.db import SessionLocal
    from app.models import Customer
    from sqlalchemy import select
    with SessionLocal() as db:
        mir = str(db.scalar(select(Customer.customer_id).where(Customer.canonical_name == "미르병원")))

    def s1(m):
        return _call("list_devices", {"customer_id": mir})

    def s2(m):
        return {"role": "assistant", "content": "해당 거래처는 조회 권한이 없습니다."}
    handler, _ = _gemini_script([s1, s2])
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(handler)
    sid, run = run_chat(staff_b, "미르병원 장비 알려줘", provider="test_gemini")
    t = _last_assistant(staff_b, sid)["content_blocks"]["evidence"]["direct_tools"][0]
    assert t["tool"] == "list_devices" and t["status"] == "DENIED" and not t["result"]["records"]


def test_model_failure_is_reported_without_rule_engine_answer(staff_a, gemini_on, monkeypatch):
    """Owner 2026-11-30: 직접 경로 실패 시 규칙 엔진이 정상 답변처럼 대신 응답하지 않는다."""
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(lambda req: httpx.Response(503, json={}))
    called = []
    monkeypatch.setattr(test_ai.TestAIProvider, "generate", lambda self, req: called.append(1) or ModelResponse(status="ERROR", provider="test_gemini"))
    sid, run = run_chat(staff_a, "다온의원 장비 알려줘", provider="test_gemini")
    assert run["status"] == "FAILED" and run["error_code"] == "DIRECT_GEMINI_HTTP_503"
    a = _last_assistant(staff_a, sid)
    assert a["content"].startswith("[AI 응답 실패]") and a["content_blocks"]["execution_route"] == "DIRECT_AGENT_FAILED"
    assert "evidence" not in a["content_blocks"] and not called  # 규칙 조회·기존 대화 경로 미실행
    assert "LX-7180" not in a["content"]


def test_timeout_budget_stops_before_external_call(staff_a, gemini_on, monkeypatch):
    calls = []
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(lambda req: calls.append(1) or httpx.Response(200, json={}))
    monkeypatch.setattr(get_settings(), "chat_agent_deadline_seconds", 2)
    sid, run = run_chat(staff_a, "다온의원 장비 알려줘", provider="test_gemini")
    assert run["status"] == "FAILED" and run["error_code"] == "DIRECT_AGENT_TIMEOUT" and not calls
    assert "시간이 초과" in _last_assistant(staff_a, sid)["content"]


def test_call_timeout_moves_to_next_model(staff_a, gemini_on):
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append(body["model"])
        if body["model"] == "gemini-3.5-flash-lite":
            raise httpx.ReadTimeout("slow", request=req)
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "안녕하세요."}}]})
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(handler)
    sid, run = run_chat(staff_a, "안녕", provider="test_gemini")
    assert run["status"] == "COMPLETED", run
    b = _last_assistant(staff_a, sid)["content_blocks"]
    assert seen == ["gemini-3.5-flash-lite", "gemini-flash-lite-latest"]
    assert [c["status"] for c in b["agent_usage"]["calls"]] == ["TIMEOUT", 200]


@pytest.fixture
def claude_on(monkeypatch):
    s = get_settings()
    for k, v in {"chat_agent_mode": "direct", "anthropic_chat_enabled": True, "allow_paid_api": True,
                 "anthropic_api_key": "synthetic-key", "anthropic_chat_users": "staff.a@demo.local", "web_search_provider": "anthropic"}.items():
        monkeypatch.setattr(s, k, v)
    yield
    direct_agent.CLAUDE_TRANSPORT = None


def test_claude_hidden_unless_enabled(staff_a):
    assert all(x["provider"] != "claude" for x in staff_a.get("/api/auth/me").json().get("test_ai") or [])


def test_claude_direct_tool_loop_and_web_search(staff_a, claude_on):
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        base = {"id": f"msg_{len(seen)}", "type": "message", "role": "assistant", "model": "claude-sonnet-5-5",
                "usage": {"input_tokens": 120, "output_tokens": 30}}
        if len(seen) == 1:
            return httpx2.Response(200, json=base | {"stop_reason": "tool_use", "content": [
                {"type": "tool_use", "id": "toolu_1", "name": "resolve_customer", "input": {"query": "다온"}}]})
        res = json.loads(body["messages"][-1]["content"][0]["content"])
        name = res["records"][0]["name"]
        return httpx2.Response(200, json=base | {"stop_reason": "end_turn", "content": [
            {"type": "text", "text": f"{name}을 찾았습니다. HbA1c 는 당화혈색소입니다."}]})
    direct_agent.CLAUDE_TRANSPORT = httpx2.MockTransport(handler)
    me = staff_a.get("/api/auth/me").json()
    assert me["test_ai"][0]["provider"] == "claude"  # 활성화되면 첫 선택(직원 기본 모델)
    sid, run = run_chat(staff_a, "다온 hba1c 장비 있어?", provider="claude")
    assert run["status"] == "COMPLETED", run
    a = _last_assistant(staff_a, sid)
    assert a["content_blocks"]["execution_route"] == "DIRECT_AGENT" and a["content_blocks"]["provider"] == "claude"
    assert "다온의원" in a["content"]
    first = seen[0]
    assert first["model"] == "claude-sonnet-5-5" and first["output_config"]["effort"] == "low"
    assert any(t.get("type") == "web_search_20260209" for t in first["tools"])
    # tool_result 는 같은 tool_use_id 로, 한 user 메시지에 모두 담겨 돌아간다
    second = seen[1]["messages"]
    assert second[-2]["role"] == "assistant" and second[-1]["content"][0]["tool_use_id"] == "toolu_1"


def test_resolve_customer_partial_and_abbreviation(staff_a):
    from sqlalchemy import select
    from app.db import SessionLocal
    from app.harness import tools
    from app.models import User
    from app.security import allowed_customer_ids
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        ctx = tools.ToolContext(db=db, user=u, allowed=allowed_customer_ids(db, u), trace_id="t")
        r = tools.execute(ctx, "resolve_customer", {"query": "다온"})
        assert r["status"] == "OK" and r["records"][0]["name"] == "다온의원" and r["records"][0]["match"] == "PARTIAL"
        # 중간 단어를 뺀 줄임말(예: '윤건호내과' → '윤건호엔도내과의원')과 같은 형태: '가람의원' → '가람내과의원'
        r2 = tools.execute(ctx, "resolve_customer", {"query": "가람의원"})
        assert r2["records"] and r2["records"][0]["name"] == "가람내과의원"
        fz = tools.fuzzy_customers(db, u.org_id, "가람과의원", ctx.allowed)  # 정확 식별 실패 시 쓰는 줄임말 후보
        assert fz[0]["name"] == "가람내과의원" and fz[0]["match"] == "ABBREVIATION"
        assert tools.execute(ctx, "resolve_customer", {"query": "없는합성병원"})["records"] == []
