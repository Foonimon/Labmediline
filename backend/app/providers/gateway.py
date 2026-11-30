"""공용 모델 Gateway: provider 선택, 동시성 상한, timeout, trace. 키·모델은 서버 설정에서만 결정한다
(호출자는 model/도구 정의를 임의 변경할 수 없다)."""
import threading
import time

from ..config import get_settings
from .anthropic import AnthropicProvider
from .base import ModelRequest, ModelResponse
from .fixture import FixtureProvider
from .manual import ManualProvider
from .test_ai import PRESETS as TEST_AI_PRESETS, TestAIProvider, user_allowed

PROVIDERS = {"fixture": FixtureProvider(), "manual": ManualProvider(), "anthropic": AnthropicProvider(), **{n: TestAIProvider(n) for n in TEST_AI_PRESETS}}
# "claude" 는 직접 대화형 에이전트(harness/direct_agent.py)로만 응답한다. 실패 시 기존 경로는 DEMO 로 표시.
PROVIDERS["claude"] = FixtureProvider()
_sem = threading.BoundedSemaphore(4)  # 동시 모델 호출 상한 (제안값)


def provider_names() -> list[str]:
    return list(PROVIDERS)


def default_provider() -> str:
    p = get_settings().model_provider
    return p if p in PROVIDERS else "fixture"


def preflight(provider: str, req: ModelRequest):
    p = PROVIDERS.get(provider)
    if provider in TEST_AI_PRESETS:
        return p.preflight(req)
    # Anthropic remains a disabled contract, not an external request.
    return None


def generate(provider: str, req: ModelRequest) -> ModelResponse:
    p = PROVIDERS.get(provider)
    if p is None:
        return ModelResponse(status="ERROR", provider=provider, error_code="UNKNOWN_PROVIDER", error=provider)
    wait = 30.0
    if req.purpose == "PLAN" and req.deadline_monotonic is not None:
        wait = min(wait, req.deadline_monotonic-time.monotonic())
        if wait <= 0:
            return ModelResponse(status="ERROR",provider=provider,error_code="PLAN_TIMEOUT",error="PLAN_TIMEOUT")
    if not _sem.acquire(timeout=wait):
        return ModelResponse(status="ERROR", provider=provider, error_code="GATEWAY_BUSY", error="동시 호출 상한 초과")
    t0 = time.time()
    try:
        res = p.generate(req)
    except Exception as e:  # 명시적 실패 (성공으로 표시 금지)
        res = ModelResponse(status="ERROR", provider=provider, error_code="PROVIDER_ERROR", error=str(e)[:300])
    finally:
        _sem.release()
    res.usage = res.usage | {"latency_ms": int((time.time() - t0) * 1000)}
    return res


def provider_for_user(provider: str | None, user) -> str:
    """요청 provider 를 사용자 권한에 맞게 확정. 외부 AI 시험은 허용 계정만(그 외 DEMO).
    direct 모드(Owner 2026-12-01: 규칙 엔진 미사용)에서는 AI 가 아닌 요청을 사용자의 첫 AI 모델로 바꾼다(없으면 fixture → 실행 시 'AI 미연결' 실패)."""
    from ..config import get_settings
    if get_settings().chat_agent_mode == "direct" and provider not in ("test_gemini", "claude"):
        from .test_ai import available_for
        opts = available_for(user)
        if opts:
            return opts[0]["provider"]
    if provider in TEST_AI_PRESETS:
        return provider if user_allowed(user, provider) else "fixture"
    if provider == "claude":
        from . import claude
        return provider if claude.user_allowed(user) else "fixture"
    return provider if provider in PROVIDERS else default_provider()


def status() -> dict:
    a_ok, a_why = PROVIDERS["anthropic"].enabled()
    return {"default": default_provider(), "available": {"fixture": "DEMO 모의 응답 (실제 AI 아님)", "manual": "본인 공식 Claude 세션 수동 교환",
                                                        "anthropic": "활성" if a_ok else f"비활성 — {a_why} (5단계 후속)"},
            "anthropic_model": get_settings().anthropic_model, "paid_api_allowed": get_settings().allow_paid_api}
