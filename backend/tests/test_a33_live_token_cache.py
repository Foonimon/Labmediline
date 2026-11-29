"""Owner-approved JSON planner transport, exercised only through MockTransport."""
import hashlib
import json
from contextlib import contextmanager

import httpx
import pytest

from app.config import get_settings
from app.providers import gemini_plan
from tests.test_a33_live_owner import KEY, _network
from tests.test_gemini_plan import MODEL, model_spec, req, result


@pytest.fixture(autouse=True)
def owner_approval(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_planner_gemini_enabled", True)
    monkeypatch.setattr(settings, "llm_planner_live_enabled", True)
    monkeypatch.setattr(settings, "llm_planner_live_fallback", "")


@contextmanager
def owner_trial(request):
    approval = gemini_plan.OwnerLiveApproval(MODEL, hashlib.sha256(KEY.encode()).hexdigest())
    token = gemini_plan.trial_context.set(gemini_plan.Trial(
        request.planner_run_id, MODEL, "LIVE_FREE_TRIAL", KEY, lambda _: True, free_proof=approval))
    try:
        yield
    finally:
        gemini_plan.trial_context.reset(token)


def transport(monkeypatch, *, unavailable_model=None):
    received = []

    def handler(query):
        model, _, operation = query.url.path.rsplit("/", 1)[-1].partition(":")
        received.append((model, operation or "get", query.content))
        if not operation:
            return httpx.Response(200, json=model_spec() | {"name": "models/" + model})
        if operation == "countTokens":
            return httpx.Response(200, json={"totalTokens": 1111 if model == MODEL else 2222})
        if model == unavailable_model:
            return httpx.Response(503, json={"error": {"code": 503}})
        decision = {"action": "DONE", "intent": "GENERAL", "objective": "합성", "answer": "합성 답변"}
        return httpx.Response(200, json=result(decision))

    _network(monkeypatch, handler)
    return received


def assert_count_matches_generation(count_wire, generation_wire, model):
    counted = json.loads(count_wire)["generateContentRequest"]
    assert counted.pop("model") == "models/" + model
    assert gemini_plan.encode(counted) == generation_wire


def test_count_cache_reuses_only_identical_sealed_wire_and_stays_in_run(monkeypatch):
    request = req()
    received = transport(monkeypatch)
    with owner_trial(request):
        first = gemini_plan.generate(request)
        repeat = gemini_plan.generate(request)
        request.evidence["new_evidence"] = "새 합성 근거"
        changed = gemini_plan.generate(request)
    assert all(run.status == "COMPLETED" for run in (first, repeat, changed))
    assert [operation for _, operation, _ in received] == [
        "get", "countTokens", "generateContent", "generateContent", "countTokens", "generateContent"]
    assert_count_matches_generation(received[1][2], received[2][2], MODEL)
    assert_count_matches_generation(received[4][2], received[5][2], MODEL)
    assert received[2][2] == received[3][2] != received[5][2]
    assert json.loads(received[2][2])["systemInstruction"]["parts"][0]["text"] == gemini_plan.OWNER_LIVE_POLICY
    assert [run.usage["model_spec"]["cache_hit"] for run in (first, repeat, changed)] == [False, True, True]
    assert [run.usage["token_budget"]["cache_hit"] for run in (first, repeat, changed)] == [False, True, False]
    assert all(run.usage["token_budget"]["counted_generation_sha256"] == hashlib.sha256(wire).hexdigest()
               for run, wire in zip((first, repeat, changed), (received[2][2], received[3][2], received[5][2])))

    received.clear()
    with owner_trial(request):
        new_capability = gemini_plan.generate(request)
    assert new_capability.status == "COMPLETED"
    assert not new_capability.usage["model_spec"]["cache_hit"]
    assert not new_capability.usage["token_budget"]["cache_hit"]
    assert [operation for _, operation, _ in received] == ["get", "countTokens", "generateContent"]


@pytest.mark.parametrize("tamper, error", [(False, "PLAN_EXECUTION_REVOKED"), (True, "PLAN_PAYLOAD_INTEGRITY")])
def test_cached_request_rechecks_permission_and_sealed_body(monkeypatch, tamper, error):
    request = req()
    received = transport(monkeypatch)

    def before_http():
        if tamper:
            request.evidence["tampered"] = True
        return tamper

    with owner_trial(request):
        assert gemini_plan.generate(request).status == "COMPLETED"
        received.clear()
        request.before_http = before_http
        blocked = gemini_plan.generate(request)
    assert blocked.error_code == error
    assert blocked.usage["model_spec"]["cache_hit"]
    assert blocked.usage["token_budget"]["cache_hit"]
    assert not received


def test_fallback_uses_separate_model_proofs_even_for_same_generation_wire(monkeypatch):
    request = req()
    alternate = "gemini-3.8-flash"
    monkeypatch.setattr(get_settings(), "llm_planner_live_fallback", alternate)
    received = transport(monkeypatch, unavailable_model=MODEL)
    with owner_trial(request):
        reply = gemini_plan.generate(request)
    assert reply.status == "COMPLETED" and reply.model_id == alternate
    assert [model for model, _, _ in received] == [MODEL] * 3 + [alternate] * 3
    assert received[2][2] == received[5][2]
    assert_count_matches_generation(received[1][2], received[2][2], MODEL)
    assert_count_matches_generation(received[4][2], received[5][2], alternate)
    assert reply.usage["model_spec"]["cache_hit"] is False
    assert reply.usage["token_budget"]["cache_hit"] is False
    assert reply.usage["token_budget"]["input"] == 2222
