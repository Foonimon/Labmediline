"""임시 외부 AI 시험 provider (Owner 2026-11-28 요청, PROPOSED·임시).

- 무료 API 키 1개를 TEST_AI_USERS 에 지정한 테스트 계정에서만 사용한다. 다른 계정의 요청은 gateway·runtime 에서 DEMO 로 강제.
- OpenAI 호환 Chat Completions REST(POST {base}/chat/completions, Bearer 키)로 호출한다. 도구 호출 없이,
  서버가 미리 조회한 EVIDENCE(권한 범위 SQL 결과)와 대화만 전달한다. 모델은 DB 에 접근하지 않는다.
- 응답은 기존 verifier(근거 없는 수치·기록 ID 차단)를 그대로 거친다. 키는 로그·응답·감사 기록에 남기지 않는다.
- 주의: EVIDENCE 에는 거래처·장비 정보가 들어 있어 외부 제공자에게 전송된다(무료 등급은 학습 활용 가능성 — 제공자 약관 확인).
"""
import json
import threading
from datetime import date

import httpx

from ..config import get_settings
from .base import ModelRequest, ModelResponse

KNOWN = [  # 키 접두어 → (기본 URL, 기본 모델)
    ("AIza", "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.5-flash"),
    ("gsk_", "https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
    ("sk-or-", "https://openrouter.ai/api/v1", "openrouter/auto"),
]
PRESETS = {  # TEST_AI_PROVIDER 로 지정(키 접두어로 알 수 없는 제공자)
    "exaone": ("https://api.exaone.ai/v1", "k-exaone_v2.5"),  # LG AI연구원 EXAONE API Platform (docs.exaone.ai, 2026-11-28 확인)
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.5-flash"),
}
_lock = threading.Lock()
_count = {"day": None, "n": 0}


def endpoint() -> tuple[str, str]:
    s = get_settings()
    base, model = s.test_ai_base_url.rstrip("/"), s.test_ai_model
    if s.test_ai_provider in PRESETS:
        b, m = PRESETS[s.test_ai_provider]
        base, model = base or b, model or m
    for pre, b, m in KNOWN:
        if s.test_ai_api_key.startswith(pre):
            base, model = base or b, model or m
    return base, model


def allowed_users() -> set[str]:
    return {e.strip().lower() for e in get_settings().test_ai_users.split(",") if e.strip()}


def user_allowed(email: str | None) -> bool:
    s = get_settings()
    return bool(s.test_ai_enabled and s.test_ai_api_key and email and email.lower() in allowed_users())


class TestAIProvider:
    name = "test_ai"

    def enabled(self) -> tuple[bool, str]:
        s = get_settings()
        if not s.test_ai_enabled:
            return False, "TEST_AI_ENABLED=false"
        if not s.test_ai_api_key:
            return False, "TEST_AI_API_KEY 미설정"
        base, model = endpoint()
        if not base or not model:
            return False, "TEST_AI_BASE_URL/TEST_AI_MODEL 미설정(키 종류 자동 인식 실패)"
        return True, "enabled"

    @staticmethod
    def _body(base: str, model: str, msgs: list) -> dict:
        body = {"model": model, "messages": msgs, "max_tokens": 1200, "stream": False}
        if "exaone.ai" in base:  # 항상 추론 후 답변 — max_tokens 는 추론 포함, 기본 강도 max 는 느림 → 업무 채팅은 low
            body.update(max_tokens=6000, reasoning_effort="low")
        return body

    def generate(self, req: ModelRequest) -> ModelResponse:
        ok, why = self.enabled()
        base, model = endpoint()
        if not ok:
            return ModelResponse(status="DISABLED", provider=self.name, model_id=model or None, error_code="PROVIDER_DISABLED", error=why)
        s = get_settings()
        with _lock:
            today = date.today().isoformat()
            if _count["day"] != today:
                _count.update(day=today, n=0)
            if _count["n"] >= s.test_ai_max_calls_per_day:
                return ModelResponse(status="ERROR", provider=self.name, model_id=model, error_code="DAILY_LIMIT", error="일일 시험 호출 상한 도달")
            _count["n"] += 1
        evidence = json.dumps(req.evidence, ensure_ascii=False, default=str)[:24000]
        system = (req.system + "\n- 한국어로 간결하게 답한다. EVIDENCE 의 장비·S/N·이력만 근거로 말하고, 없으면 '자료 없음'이라고 한다."
                  "\n- 매출명세는 참고 자료이며 확정 사실처럼 말하지 않는다.")
        msgs = [{"role": "system", "content": system}]
        if req.memories:
            msgs.append({"role": "system", "content": "직원 개인 메모(참고): " + " / ".join(req.memories)[:2000]})
        conv = [{"role": m["role"], "content": str(m["content"])} for m in req.messages if m.get("role") in ("user", "assistant")]
        if conv and conv[-1]["role"] == "user":
            conv[-1] = {"role": "user", "content": f"EVIDENCE(서버 SQL 조회 결과, JSON):\n{evidence}\n\n질문:\n{conv[-1]['content']}"}
        msgs += conv
        try:
            r = httpx.post(f"{base}/chat/completions", headers={"Authorization": f"Bearer {s.test_ai_api_key}"},
                           json=self._body(base, model, msgs), timeout=120)
        except httpx.HTTPError as e:
            return ModelResponse(status="ERROR", provider=self.name, model_id=model, error_code="NETWORK", error=type(e).__name__)
        if r.status_code != 200:
            detail = r.text[:200].replace(s.test_ai_api_key, "***")
            return ModelResponse(status="ERROR", provider=self.name, model_id=model, error_code=f"HTTP_{r.status_code}", error=detail)
        d = r.json()
        text = ((d.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        if not text.strip():
            return ModelResponse(status="ERROR", provider=self.name, model_id=model, error_code="EMPTY", error="빈 응답")
        u = d.get("usage") or {}
        return ModelResponse(status="COMPLETED", text=text.strip(), provider=self.name, model_id=d.get("model") or model, is_demo=False,
                             usage={"input_tokens": u.get("prompt_tokens"), "output_tokens": u.get("completion_tokens"), "external_test": True})
