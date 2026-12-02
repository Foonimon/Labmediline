"""직접 에이전트(Gemini) 실제 웹 검색 도구 — 체크박스·서버 설정 분리, 정제 질의, 실패 명시, MOCK 표시.
외부 호출 없음: 채팅·검색 모두 httpx.MockTransport."""
import json

import httpx
import pytest
from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.harness import direct_agent, gemini_web
from app.models import WebSearchRequest
from tests.conftest import run_chat


def _call(name, args, cid="c1"):
    return {"role": "assistant", "content": None,
            "tool_calls": [{"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}}]}


@pytest.fixture
def gemini_on(monkeypatch):
    s = get_settings()
    for k, v in {"chat_agent_mode": "direct", "test_ai_enabled": True, "test_ai_gemini_api_key": "synthetic-key",
                 "test_ai_users": "staff.a@demo.local,staff.b@demo.local", "web_search_provider": "mock",
                 "gemini_web_search_enabled": True}.items():
        monkeypatch.setattr(s, k, v)
    yield
    direct_agent.GEMINI_TRANSPORT = None
    gemini_web.TRANSPORT = None


def _chat(steps):
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        return httpx.Response(200, json={"choices": [{"message": steps[min(len(seen) - 1, len(steps) - 1)](body["messages"])}]})
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(handler)
    return seen


GROUNDED = {"candidates": [{"content": {"parts": [{"text": "AFIAS-6 정기 점검은 제조사 매뉴얼의 청소·보정 절차를 따른다."}]},
                            "groundingMetadata": {"webSearchQueries": ["AFIAS-6 maintenance manual"],
                                                  "groundingChunks": [{"web": {"uri": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/x1", "title": "boditech.example"}},
                                                                      {"web": {"uri": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/x2", "title": "manualslib.example"}}],
                                                  "groundingSupports": [{"segment": {"text": "정기 점검은 청소·보정 절차"}, "groundingChunkIndices": [0, 1]}]}}]}


def _search(resp):
    seen = []

    def handler(req):
        seen.append({"url": str(req.url), "headers": dict(req.headers), "body": json.loads(req.content)})
        return resp() if callable(resp) else resp
    gemini_web.TRANSPORT = httpx.MockTransport(handler)
    return seen


def _tool_result(messages):
    return json.loads([m for m in messages if m["role"] == "tool"][-1]["content"])


def _last(c, sid):
    return [m for m in c.get(f"/api/sessions/{sid}/messages").json()["items"] if m["role"] == "assistant"][-1]


def test_checkbox_on_exposes_web_search_and_strips_pii(staff_a, gemini_on):
    chat = _chat([lambda m: _call("web_search", {"query": "다온의원 AFIAS-6 수리 방법 010-1234-5678 홍길동@x.com"}),
                  lambda m: {"role": "assistant", "content": "웹검색 결과: AFIAS-6 정기 점검 절차 (출처 boditech.example)"}])
    search = _search(httpx.Response(200, json=GROUNDED))
    sid, run = run_chat(staff_a, "AFIAS-6 관련해서 장비 수리방법을 웹검색해서 알아볼 수 있어?", provider="test_gemini")
    assert run["status"] == "COMPLETED", run
    assert "web_search" in {t["function"]["name"] for t in chat[0]["tools"]}
    assert "web_search" in chat[0]["messages"][0]["content"] and "활성화되어 있지 않아" not in chat[0]["messages"][0]["content"]
    # 외부 검색 호출: Native generateContent + google_search, 정제 질의만
    assert len(search) == 1 and search[0]["url"].endswith("/models/gemini-2.5-flash-lite:generateContent")
    assert search[0]["body"]["tools"] == [{"google_search": {}}]
    sent = json.dumps(search[0]["body"], ensure_ascii=False)
    assert "AFIAS-6" in sent and "다온의원" not in sent and "010-1234-5678" not in sent and "@x.com" not in sent
    assert search[0]["headers"]["x-goog-api-key"] == "synthetic-key"
    # 모델에 돌아간 결과: 웹검색 결과로 구분, 출처 포함, MOCK 시험 표시
    res = _tool_result(chat[1]["messages"])
    assert res["status"] == "OK" and res["source"] == "WEB_SEARCH" and "회사 DB 아님" in res["label"] and "MOCK" in res["label"]
    assert [x["domain"] for x in res["sources"]] == ["boditech.example", "manualslib.example"]
    assert res["redaction_removed"].get("customer_name") and res["redaction_removed"].get("phone")
    b = _last(staff_a, sid)["content_blocks"]
    assert b["web_search"]["requested"] and b["web_search"]["available"]
    web = b["evidence"]["web"]
    assert web["status"] == "OK" and web["count"] == 2 and web["is_mock"] is True  # MockTransport → 실제 검색으로 표시하지 않음
    assert all(r["is_mock"] for r in web["results"])
    assert all(t["tool"] != "web_search" for t in b["evidence"]["direct_tools"])  # 회사 DB 조회와 분리
    with SessionLocal() as db:
        req = db.scalar(select(WebSearchRequest).where(WebSearchRequest.run_id == run["run_id"]))
        assert req.provider == "gemini_google_search" and req.is_mock and "다온의원" not in req.sanitized_query


def test_checkbox_off_hides_tool_and_says_off(staff_a, gemini_on):
    chat = _chat([lambda m: {"role": "assistant", "content": "웹 검색이 꺼져 있습니다."}])
    search = _search(httpx.Response(200, json=GROUNDED))
    sid = staff_a.post("/api/sessions", json={}).json()["session_id"]
    staff_a.patch(f"/api/sessions/{sid}", json={"web_enabled": False})
    _, run = run_chat(staff_a, "AFIAS-6 수리방법 웹검색해줘", session_id=sid, provider="test_gemini")
    assert run["status"] == "COMPLETED"
    assert "web_search" not in {t["function"]["name"] for t in chat[0]["tools"]}
    assert "웹 검색을 껐다" in chat[0]["messages"][0]["content"] and not search
    b = _last(staff_a, sid)["content_blocks"]
    assert b["web_search"]["requested"] is False and "web" not in b["evidence"]


def test_internal_only_mode_hides_tool(staff_a, gemini_on):
    chat = _chat([lambda m: {"role": "assistant", "content": "내부 DB 전용입니다."}])
    sid = staff_a.post("/api/sessions", json={}).json()["session_id"]
    staff_a.patch(f"/api/sessions/{sid}", json={"search_mode": "INTERNAL_ONLY"})
    run_chat(staff_a, "AFIAS-6 수리방법 웹검색해줘", session_id=sid, provider="test_gemini")
    assert "web_search" not in {t["function"]["name"] for t in chat[0]["tools"]}


def test_server_flag_off_reports_unavailable_and_mock_provider_not_real(staff_a, gemini_on, monkeypatch):
    monkeypatch.setattr(get_settings(), "gemini_web_search_enabled", False)  # WEB_SEARCH_PROVIDER=mock 그대로
    chat = _chat([lambda m: {"role": "assistant", "content": "현재 웹 검색 기능이 서버에서 활성화되어 있지 않습니다."}])
    search = _search(httpx.Response(200, json=GROUNDED))
    sid, run = run_chat(staff_a, "AFIAS-6 수리방법 웹검색해줘", provider="test_gemini")
    assert "web_search" not in {t["function"]["name"] for t in chat[0]["tools"]} and not search
    assert "활성화되어 있지 않아" in chat[0]["messages"][0]["content"]
    b = _last(staff_a, sid)["content_blocks"]
    assert b["web_search"] == {"requested": True, "available": False, "provider": None, "reason": "GEMINI_WEB_SEARCH_ENABLED_FALSE"}
    assert "web" not in b["evidence"] and not b["web_available"]  # MOCK 결과를 웹 결과로 붙이지 않음


@pytest.mark.parametrize("resp,status,msg", [
    (httpx.Response(500, json={"error": {}}), "ERROR", "검색 실패"),
    (httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "일반 지식 답"}]}}]}), "NO_RESULTS", "실제로 실행되지 않았"),
])
def test_search_failure_is_explicit(staff_a, gemini_on, resp, status, msg):
    chat = _chat([lambda m: _call("web_search", {"query": "AFIAS-6 maintenance manual"}),
                  lambda m: {"role": "assistant", "content": "웹 검색에 실패해 결과가 없습니다."}])
    _search(resp)
    sid, run = run_chat(staff_a, "AFIAS-6 수리방법 웹검색해줘", provider="test_gemini")
    assert run["status"] == "COMPLETED"
    res = _tool_result(chat[1]["messages"])
    assert res["status"] == status and msg in res["message"] and "sources" not in res
    web = _last(staff_a, sid)["content_blocks"]["evidence"]["web"]
    assert web["status"] in ("ERROR", "NOT_EXECUTED") and web["count"] == 0


def test_query_only_pii_is_blocked_without_external_call(staff_a, gemini_on):
    chat = _chat([lambda m: _call("web_search", {"query": "다온의원 010-1234-5678"}),
                  lambda m: {"role": "assistant", "content": "검색하지 않았습니다."}])
    search = _search(httpx.Response(200, json=GROUNDED))
    run_chat(staff_a, "웹검색해줘", provider="test_gemini")
    assert not search and _tool_result(chat[1]["messages"])["status"] == "BLOCKED"


def test_per_run_limit(staff_a, gemini_on, monkeypatch):
    monkeypatch.setattr(get_settings(), "web_search_max_per_run", 1)
    chat = _chat([lambda m: _call("web_search", {"query": "AFIAS-6 manual"}), lambda m: _call("web_search", {"query": "AFIAS-6 error"}, "c2"),
                  lambda m: {"role": "assistant", "content": "끝"}])
    search = _search(httpx.Response(200, json=GROUNDED))
    run_chat(staff_a, "웹검색해줘", provider="test_gemini")
    assert len(search) == 1 and _tool_result(chat[2]["messages"])["status"] == "LIMIT"
