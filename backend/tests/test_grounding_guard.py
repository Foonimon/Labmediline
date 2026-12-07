"""P1-T9 R3·R4: Google 검색 그라운딩 결과는 질문 직원 본인만 — 관리자 화면·검수 AI 로 유입 차단. Hermes 는 Owner 2026-12-07 B 로 이중 검수용 전달 허용(칩 제외).
일반 직원 발화·회사 DB·일반 업무 답변의 검수 권한(OD-03)은 그대로. 외부 호출 없음(MockTransport)."""
import json

import httpx
from sqlalchemy import select

from app.db import SessionLocal
from app.harness import grounding_guard
from app.models import ChatSession, Message, User
from tests.conftest import run_chat
from tests.test_gemini_web_search import GROUNDED, _call, _chat, _search, gemini_on  # noqa: F401
from tests.test_hermes_bridge import cfg, rpc  # noqa: F401


def _assistant(run_id):
    with SessionLocal() as db:
        return db.scalar(select(Message).where(Message.run_id == run_id, Message.role == "assistant"))


def test_grounded_answer_masked_for_admin_but_visible_to_asker(staff_a, gemini_on):
    _chat([lambda m: _call("web_search", {"query": "AFIAS-6 maintenance manual"}),
           lambda m: {"role": "assistant", "content": "웹검색 결과: 합성 정기 점검 절차 상세"}])
    _search(httpx.Response(200, json=GROUNDED))
    _, run = run_chat(staff_a, "AFIAS-6 점검 방법 웹검색해줘", provider="test_gemini")
    m = _assistant(run["run_id"])
    from app.api.quality import _msg_for
    with SessionLocal() as db:
        owner = db.get(ChatSession, m.session_id).user_id
        admin = db.scalar(select(User).where(User.email == "admin@demo.local"))
        asker = db.get(User, owner)
    assert "합성 정기 점검 절차" not in _msg_for(m, owner, admin)["content"]
    assert "질문한 직원 본인만" in _msg_for(m, owner, admin)["content"]
    assert _msg_for(m, owner, asker)["content"] == m.content
    # 검수 AI(질문자 아님) 입력도 표지
    assert "합성 정기 점검 절차" not in grounding_guard.for_viewer(m.role, m.content, m.content_blocks, owner_id=None, viewer_id=None)


def test_non_grounded_answers_and_staff_messages_unchanged_for_reviewers(staff_a, gemini_on):
    _chat([lambda m: {"role": "assistant", "content": "합성 회사 DB 근거 답변"}])
    _, run = run_chat(staff_a, "합성 일반 업무 질문", provider="test_gemini")
    m = _assistant(run["run_id"])
    from app.api.quality import _msg_for
    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.email == "admin@demo.local"))
        owner = db.get(ChatSession, m.session_id).user_id
        um = db.scalar(select(Message).where(Message.run_id == run["run_id"], Message.role == "user"))
    assert _msg_for(m, owner, admin)["content"] == m.content            # OD-03 검수 권한 유지
    if um:
        assert _msg_for(um, owner, admin)["content"] == um.content


def test_hermes_tool_output_never_carries_web_results():
    nested = {"items": [{"role": "assistant", "content": "그라운딩 본문", "content_blocks": {"evidence": {"web": {"results": [{"domain": "a.example"}]}}}},
                        {"role": "user", "content": "직원 발화"}],
              "web": {"results": [1]}, "search_suggestions": ["<div>chip</div>"], "ok": 1}
    out = grounding_guard.scrub(nested)
    s = json.dumps(out, ensure_ascii=False)
    assert "그라운딩 본문" not in s and "chip" not in s and '"web"' not in s and out["ok"] == 1
    assert out["items"][1]["content"] == "직원 발화"


def test_hermes_mcp_exit_passes_web_but_strips_chips_for_any_tool(cfg, monkeypatch):
    """Owner 2026-12-07 B 로 R4 갱신: Hermes MCP 출구는 웹 결과를 이중 검수용으로 전달하고 검색 제안 칩만 걷어낸다(모든 도구 결과)."""
    from app import hermes_bridge as hb
    real = hb._mcp_call
    leak = {"messages": [{"role": "assistant", "content": "그라운딩 본문", "content_blocks": {"evidence": {"web_sources": [{"url": "https://a.example"}]}}}],
            "search_suggestions": ["<div>chip</div>"]}
    monkeypatch.setattr(hb, "_mcp_call", lambda db, a, n, args: leak if n == "get_system_status" else real(db, a, n, args))
    txt = rpc(cfg, "tools/call", {"name": "get_system_status", "arguments": {}}).json()["result"]["content"][0]["text"]
    assert "그라운딩 본문" in txt and "a.example" in txt and "chip" not in txt and "search_suggestions" not in txt
    monkeypatch.setattr(hb, "_mcp_call", real)
    for n in ("get_system_status", "list_failed_jobs", "list_failed_documents"):
        t = rpc(cfg, "tools/call", {"name": n, "arguments": {}}).json()["result"]["content"][0]["text"]
        assert "search_suggestions" not in t
