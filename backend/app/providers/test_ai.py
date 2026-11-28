"""임시 외부 AI 시험 provider (Owner 2026-11-28 요청, PROPOSED·임시) — LG EXAONE·Google Gemini 두 가지.

- 무료 API 키를 TEST_AI_USERS 에 지정한 테스트 계정에서만 사용한다. 다른 계정의 요청은 gateway·runtime 에서 DEMO 로 강제.
- 제공자별 키: TEST_AI_EXAONE_API_KEY, TEST_AI_GEMINI_API_KEY (설정된 것만 채팅 '응답 방식'에 표시).
- OpenAI 호환 Chat Completions REST(POST {base}/chat/completions, Bearer 키). 도구 호출 없이,
  서버가 미리 조회한 EVIDENCE(권한 범위 SQL 결과)와 대화만 전달한다. 모델은 DB 에 접근하지 않는다.
- 응답은 기존 verifier(근거 없는 수치·기록 ID 차단)를 그대로 거친다. 키는 로그·응답·감사 기록에 남기지 않는다.
- 주의: EVIDENCE 에는 거래처·장비 정보가 들어 있어 외부 제공자에게 전송된다(무료 등급은 학습 활용 가능성 — 제공자 약관 확인).
"""
import json
import threading
import time
from dataclasses import dataclass
from datetime import date

import httpx

from ..config import get_settings
from .base import ModelRequest, ModelResponse


@dataclass(frozen=True)
class Preset:
    key: str
    label: str
    base_url: str
    model: str


PRESETS = {
    # LG AI연구원 EXAONE API Platform (docs.exaone.ai, 2026-11-28 확인): POST /v1/chat/completions, 항상 추론 후 답변
    "test_exaone": Preset("exaone", "LG EXAONE", "https://api.exaone.ai/v1", "k-exaone_v2.5"),
    # Google Gemini OpenAI 호환 엔드포인트
    "test_gemini": Preset("gemini", "Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-3.8-flash"),  # Owner 지정(2026-11-28)
}
_lock = threading.Lock()
_count: dict = {"day": None}
RETRY_WAITS = [3, 8]  # 초 (PROPOSED)


def api_key(name: str) -> str:
    s = get_settings()
    k = {"test_exaone": s.test_ai_exaone_api_key, "test_gemini": s.test_ai_gemini_api_key}.get(name, "")
    if not k and s.test_ai_api_key and PRESETS[name].key == (s.test_ai_provider or ("gemini" if s.test_ai_api_key.startswith("AIza") else "")):
        k = s.test_ai_api_key  # 이전 단일 키 설정 호환
    return k


def model_for(name: str) -> str:
    s = get_settings()
    return {"test_exaone": s.test_ai_exaone_model, "test_gemini": s.test_ai_gemini_model}.get(name) or PRESETS[name].model


def allowed_users() -> set[str]:
    return {e.strip().lower() for e in get_settings().test_ai_users.split(",") if e.strip()}


def user_allowed(email: str | None, name: str | None = None) -> bool:
    s = get_settings()
    if not (s.test_ai_enabled and email and email.lower() in allowed_users()):
        return False
    return bool(api_key(name)) if name else any(api_key(n) for n in PRESETS)


def available_for(email: str | None) -> list[dict]:
    return [{"provider": n, "label": p.label, "model": model_for(n)} for n, p in PRESETS.items() if user_allowed(email, n)]


class TestAIProvider:
    def __init__(self, name: str):
        self.name = name
        self.preset = PRESETS[name]

    def enabled(self) -> tuple[bool, str]:
        if not get_settings().test_ai_enabled:
            return False, "TEST_AI_ENABLED=false"
        if not api_key(self.name):
            return False, f"{self.preset.label} 키 미설정"
        return True, "enabled"

    def _body(self, msgs: list) -> dict:
        body = {"model": model_for(self.name), "messages": msgs, "max_tokens": 1200, "stream": False}
        if self.preset.key == "exaone":  # 항상 추론 후 답변 — max_tokens 는 추론 포함, 기본 강도 max 는 느림 → 업무 채팅은 low
            body.update(max_tokens=6000, reasoning_effort="low")
        return body

    def generate(self, req: ModelRequest) -> ModelResponse:
        ok, why = self.enabled()
        model = model_for(self.name)
        if not ok:
            return ModelResponse(status="DISABLED", provider=self.name, model_id=model, error_code="PROVIDER_DISABLED", error=why)
        s = get_settings()
        with _lock:
            today = date.today().isoformat()
            if _count["day"] != today:
                _count.clear()
                _count["day"] = today
            if _count.get(self.name, 0) >= s.test_ai_max_calls_per_day:
                return ModelResponse(status="ERROR", provider=self.name, model_id=model, error_code="DAILY_LIMIT", error="일일 시험 호출 상한 도달")
            _count[self.name] = _count.get(self.name, 0) + 1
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
        key = api_key(self.name)
        r = None
        for attempt, wait in enumerate(RETRY_WAITS + [None]):  # 일시 과부하(429·503)·시간 초과만 짧게 재시도
            try:
                r = httpx.post(f"{self.preset.base_url}/chat/completions", headers={"Authorization": f"Bearer {key}"}, json=self._body(msgs), timeout=90)
            except httpx.HTTPError as e:
                r = None
                if wait is None:
                    return ModelResponse(status="ERROR", provider=self.name, model_id=model, error_code="NETWORK", error=type(e).__name__)
            if r is not None and r.status_code not in (429, 500, 502, 503, 504):
                break
            if wait is not None:
                time.sleep(wait)
        if r.status_code == 403:
            return ModelResponse(status="ERROR", provider=self.name, model_id=model, error_code="HTTP_403",
                                 error="접근 거부 — 키 권한 또는 접속 지역(해외 서버 차단 가능성) 확인 필요")
        if r.status_code != 200:
            return ModelResponse(status="ERROR", provider=self.name, model_id=model, error_code=f"HTTP_{r.status_code}", error=r.text[:200].replace(key, "***"))
        d = r.json()
        text = ((d.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        if not text.strip():
            return ModelResponse(status="ERROR", provider=self.name, model_id=model, error_code="EMPTY", error="빈 응답")
        u = d.get("usage") or {}
        return ModelResponse(status="COMPLETED", text=text.strip(), provider=self.name, model_id=d.get("model") or model, is_demo=False,
                             usage={"input_tokens": u.get("prompt_tokens"), "output_tokens": u.get("completion_tokens"),
                                    "reasoning_tokens": u.get("reasoning_tokens"), "external_test": True})
