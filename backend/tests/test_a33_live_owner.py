"""ADR-A33-LIVE-01: Owner 승인 운영 AI-first 실행 경로. 네트워크는 HTTP 경계에서 MockTransport 로 대체(실제 Gemini 미호출).

확인: ① 두 스위치를 켠 허용 계정만 실제(LIVE) 경로로 계획·도구 실행·최종 응답 ② 모델 실패 시 채팅이 끊기지 않고
기존 Gemini 대화로 [제한 모드] 표시 응답 ③ 스위치가 하나라도 꺼져 있으면 Owner 승인 근거가 무효.
"""
import json

import httpx
import pytest

from app.config import get_settings
from app.providers import gemini_plan, test_ai
from app.providers.base import ModelResponse
from tests.test_gemini_plan import MODEL, model_spec, result
from tests.test_h01_s014 import scenario  # noqa: F401
from tests.test_gemini_plan import api_send

KEY = "synthetic-live-key"


def _enable(monkeypatch, d, live=True):
    s = get_settings()
    monkeypatch.setattr(s, "llm_planner_gemini_enabled", True)
    monkeypatch.setattr(s, "llm_planner_live_enabled", live)
    monkeypatch.setattr(s, "llm_planner_live_model", MODEL)
    monkeypatch.setattr(s, "llm_planner_live_fallback", "")  # 모델 전환 없이 단일 모델로 고정(전환은 별도 확인)
    monkeypatch.setattr(s, "test_ai_enabled", True)
    monkeypatch.setattr(s, "test_ai_gemini_api_key", KEY)
    monkeypatch.setattr(s, "test_ai_users", f"h01-staff-{d['suffix']}@demo.local")


def _network(monkeypatch, handler):
    """LIVE 모드는 transport=None(실제 네트워크)이므로, 이 시험에서만 클라이언트 생성 시 MockTransport 를 주입한다."""
    orig = httpx.AsyncClient

    def client(*a, **kw):
        assert kw.get("transport") is None  # 운영 경로는 실제 네트워크용 설정이어야 함
        kw["transport"] = httpx.MockTransport(handler)
        return orig(*a, **kw)
    monkeypatch.setattr(gemini_plan.httpx, "AsyncClient", client)


def _gemini(decide):
    rounds = []

    def handler(q):
        assert q.url.host == "generativelanguage.googleapis.com" and q.headers["x-goog-api-key"] == KEY
        if q.method == "GET":
            return httpx.Response(200, json=model_spec())
        if q.url.path.endswith(":countTokens"):
            return httpx.Response(200, json={"totalTokens": 1234})
        pc = json.loads(json.loads(q.content)["contents"][-1]["parts"][1]["text"])["planner_contract"]
        rounds.append(pc)
        out = decide(pc, len(rounds))
        if isinstance(out, httpx.Response):
            return out
        return httpx.Response(200, json=result(out))
    return handler, rounds


def test_live_owner_route_runs_tools_and_verified_final_response(scenario, monkeypatch):  # noqa: F811
    d, staff, _ = scenario
    _enable(monkeypatch, d)

    def decide(pc, n):
        if n == 1:
            return {"action": "CALL", "intent": "READ", "objective": "장비 조회", "calls": [{"tool": "list_devices", "args": {"customer_id": d["ref"]}}]}
        ref = pc["results"][-1]["ref"]
        row = next(x for x in pc["results"][-1]["result"]["records"] if x["device_id"] == d["old"])
        st = f"장비 모델은 {row['model']}입니다."
        return {"action": "DONE", "intent": "READ", "objective": "장비 조회", "answer_refs": [ref], "result_ref": ref,
                "final_response": {"objective": "장비 조회", "completion_status": "COMPLETED",
                                   "claims": [{"claim_id": "C1", "kind": "ROW_FIELD", "evidence_ref": ref, "record_id_field": "device_id",
                                               "record_id": d["old"], "field_path": "model", "value": row["model"], "statement": st}],
                                   "segments": [{"kind": "FACT", "text": st, "claim_id": "C1"}]}}
    handler, rounds = _gemini(decide)
    _network(monkeypatch, handler)
    r = api_send(staff, "합성 기준 병원 장비 모델 알려줘")
    out = r["assistant_message"]["content_blocks"]["evidence"]["llm_plan"]
    assert r["status"] == "COMPLETED", r
    assert out["mode"] == "LIVE_FREE_TRIAL" and out["is_demo"] is False and len(rounds) == 2, out
    assert out["final_response_status"] == "AI_VERIFIED", out
    assert "장비 모델은 3100입니다." in r["assistant_message"]["content"]
    assert r["assistant_message"]["content_blocks"]["execution_route"] == "AI_FIRST_TRIAL"


def test_live_model_failure_falls_back_to_chat_with_limited_mode(scenario, monkeypatch):  # noqa: F811
    d, staff, _ = scenario
    _enable(monkeypatch, d)
    handler, _ = _gemini(lambda pc, n: httpx.Response(503, json={"error": {"code": 503}}))
    _network(monkeypatch, handler)
    monkeypatch.setattr(test_ai.TestAIProvider, "_generate",
                        lambda self, req, receipts: ModelResponse(status="COMPLETED", provider="test_gemini", model_id="synthetic-chat",
                                                                  text="합성 일반 대화 답변입니다.", is_demo=False))
    r = api_send(staff, "합성 기준 병원 장비 모델 알려줘")
    assert r["status"] == "COMPLETED", r
    text = r["assistant_message"]["content"]
    assert text.startswith("[제한 모드 · AI-first 실행 실패(PLAN_HTTP_503)"), text
    assert "합성 일반 대화 답변입니다." in text


@pytest.mark.parametrize("gemini,live", [(True, False), (False, True)])
def test_owner_approval_requires_both_switches(monkeypatch, gemini, live):
    import hashlib
    s = get_settings()
    monkeypatch.setattr(s, "llm_planner_gemini_enabled", gemini)
    monkeypatch.setattr(s, "llm_planner_live_enabled", live)
    ok = gemini_plan.OwnerLiveApproval(MODEL, hashlib.sha256(KEY.encode()).hexdigest())
    assert ok.valid(KEY, MODEL) is False
    monkeypatch.setattr(s, "llm_planner_gemini_enabled", True)
    monkeypatch.setattr(s, "llm_planner_live_enabled", True)
    assert ok.valid(KEY, MODEL) is True
    assert ok.valid("other-key", MODEL) is False and ok.valid(KEY, "gemini-unknown") is False
