"""Direct 에이전트용 Mock Gemini(외부 호출 없음). R1 이후 planner 시험 도우미를 대신한다."""
import json
import uuid

import httpx

from app.config import get_settings
from app.harness import direct_agent


def call(name, args, cid=None):
    return {"role": "assistant", "content": None, "tool_calls": [
        {"id": cid or uuid.uuid4().hex[:8], "type": "function", "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}}]}


def text(t):
    return {"role": "assistant", "content": t}


def install(monkeypatch, email, step):
    """step(n, last_tool_result | None) -> assistant message. n 은 1부터 모델 호출 순번."""
    s = get_settings()
    for k, v in {"test_ai_enabled": True, "test_ai_gemini_api_key": "synthetic-key", "test_ai_users": email}.items():
        monkeypatch.setattr(s, k, v)
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        tools_msgs = [m for m in body["messages"] if m["role"] == "tool"]
        try:
            last = json.loads(tools_msgs[-1]["content"]) if tools_msgs else None
        except ValueError:  # 6000자 초과로 잘린 결과
            last = {"truncated": tools_msgs[-1]["content"][:200]}
        return httpx.Response(200, json={"choices": [{"message": step(len(seen), last)}]})
    monkeypatch.setattr(direct_agent, "GEMINI_TRANSPORT", httpx.MockTransport(handler))
    return seen


def run(client, msg="요청"):
    sid = client.post("/api/sessions", json={}).json()["session_id"]
    r = client.post("/api/v1/agent/runs", json={"session_id": sid, "text": msg, "request_id": uuid.uuid4().hex})
    run_ = client.get(f"/api/v1/agent/runs/{r.json()['run_id']}").json()
    msgs = client.get(f"/api/sessions/{sid}/messages").json()["items"]
    a = [m for m in msgs if m["role"] == "assistant"]
    return sid, run_, (a[-1]["content_blocks"] if a else {}) or {}


def tool_status(blocks, name):
    return [t["status"] for t in (blocks.get("evidence") or {}).get("direct_tools") or [] if t["tool"] == name]
