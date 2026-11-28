"""임시 외부 AI 시험 provider (Owner 2026-11-28 요청, PROPOSED·임시) — Google Gemini.

- 무료 API 키(TEST_AI_GEMINI_API_KEY)를 TEST_AI_USERS 에 지정한 테스트 계정에서만 사용한다.
  다른 계정의 요청은 gateway·runtime 에서 DEMO 로 강제한다.
- 기본 모델 gemini-3.8-flash(Owner 지정). 10초 안에 첫 응답이 없거나 과부하(429·5xx)면 gemini-3.6-flash 로 자동 전환(Owner 2026-11-28).
  실제 응답한 모델은 model_id 로, 전환 여부·사유는 usage.fallback 으로 기록·표시한다.
- OpenAI 호환 Chat Completions REST(Bearer 키). 도구 호출 없이 서버가 미리 조회한 EVIDENCE(권한 범위 SQL 결과)와 대화만 전달.
  모델은 DB 에 접근하지 않는다. 응답은 기존 verifier(근거 없는 수치·기록 ID 차단)를 그대로 거친다.
- 키는 로그·응답·감사 기록에 남기지 않는다.
- 주의: EVIDENCE 의 거래처·장비 정보가 외부 제공자에게 전송된다(무료 등급은 학습 활용 가능성 — 약관 확인).
(LG EXAONE 은 Owner 결정으로 폐기 — 해외 클라우드 접속 403, 2026-11-28)
"""
import json
import threading
import time
from dataclasses import dataclass
from datetime import date

import httpx

from ..config import get_settings
from .base import ModelRequest, ModelResponse

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
RETRY_WAITS = [3, 8]  # 대체 모델 일시 과부하 재시도 간격(초, PROPOSED)
TRANSIENT = (429, 500, 502, 503, 504)


@dataclass(frozen=True)
class Preset:
    label: str
    model: str
    fallback: str


PRESETS = {"test_gemini": Preset("Google Gemini", "gemini-3.8-flash", "gemini-3.6-flash")}
_lock = threading.Lock()
_count: dict = {"day": None}


def api_key(name: str) -> str:
    s = get_settings()
    return s.test_ai_gemini_api_key or (s.test_ai_api_key if s.test_ai_provider in ("", "gemini") else "")


def model_for(name: str) -> str:
    return get_settings().test_ai_gemini_model or PRESETS[name].model


def fallback_for(name: str) -> str:
    return get_settings().test_ai_gemini_fallback_model or PRESETS[name].fallback


def allowed_users() -> set[str]:
    return {e.strip().lower() for e in get_settings().test_ai_users.split(",") if e.strip()}


def user_allowed(user, name: str | None = None) -> bool:
    """허용: TEST_AI_ENABLED·키 설정 + (관리자가 '직원 계정'에서 AI 허용한 계정 | TEST_AI_USERS 이메일 | TEST_AI_USERS='*' 전체).
    user 는 User 객체(권장) 또는 이메일 문자열."""
    s = get_settings()
    if not s.test_ai_enabled or not api_key(name or "test_gemini"):
        return False
    email = getattr(user, "email", user)
    if not email:
        return False
    if getattr(user, "ai_test_enabled", False):
        return True
    allowed = allowed_users()
    return "*" in allowed or email.lower() in allowed


def available_for(user) -> list[dict]:
    return [{"provider": n, "label": p.label, "model": model_for(n), "fallback": fallback_for(n)} for n, p in PRESETS.items() if user_allowed(user, n)]


class _Fail(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code, self.detail = code, detail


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

    @staticmethod
    def _body(model: str, msgs: list, stream: bool) -> dict:
        # 추론(thinking) 모델: max_tokens 에 추론 토큰 포함 → 넉넉히, 업무 채팅은 추론 강도 low
        return {"model": model, "messages": msgs, "max_tokens": 4000, "reasoning_effort": "low", "stream": stream}

    def _primary_stream(self, key: str, model: str, msgs: list, first_wait: float) -> tuple[str, dict]:
        """스트리밍으로 호출 — first_wait 초 안에 첫 응답이 없으면(연결·첫 데이터) 실패로 보고 대체 모델로 넘긴다."""
        timeout = httpx.Timeout(connect=first_wait, read=first_wait, write=10, pool=first_wait)
        parts, usage, got_first = [], {}, False
        deadline = time.monotonic() + first_wait
        with httpx.stream("POST", f"{BASE_URL}/chat/completions", headers={"Authorization": f"Bearer {key}"},
                          json=self._body(model, msgs, True) | {"stream_options": {"include_usage": True}}, timeout=timeout) as r:
            if r.status_code != 200:
                r.read()
                raise _Fail(f"HTTP_{r.status_code}", r.text[:200].replace(key, "***"))
            for line in r.iter_lines():
                if not got_first and time.monotonic() > deadline:
                    raise _Fail("FIRST_RESPONSE_TIMEOUT")
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                got_first = True
                chunk = json.loads(data)
                if isinstance(chunk, list):
                    chunk = chunk[0] if chunk else {}
                for ch in chunk.get("choices") or []:
                    parts.append((ch.get("delta") or {}).get("content") or "")
                usage = chunk.get("usage") or usage
        return "".join(parts), usage

    def _plain(self, key: str, model: str, msgs: list) -> tuple[str, dict]:
        r = None
        for wait in RETRY_WAITS + [None]:
            try:
                r = httpx.post(f"{BASE_URL}/chat/completions", headers={"Authorization": f"Bearer {key}"}, json=self._body(model, msgs, False), timeout=60)
            except httpx.HTTPError as e:
                if wait is None:
                    raise _Fail("NETWORK", type(e).__name__)
                time.sleep(wait)
                continue
            if r.status_code not in TRANSIENT or wait is None:
                break
            time.sleep(wait)
        if r.status_code != 200:
            raise _Fail(f"HTTP_{r.status_code}", r.text[:200].replace(key, "***"))
        d = r.json()
        d = d[0] if isinstance(d, list) and d else d
        return ((d.get("choices") or [{}])[0].get("message") or {}).get("content") or "", d.get("usage") or {}

    def generate(self, req: ModelRequest) -> ModelResponse:
        ok, why = self.enabled()
        model, fb = model_for(self.name), fallback_for(self.name)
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
                  "\n- 매출명세는 참고 자료이며 확정 사실처럼 말하지 않는다."
                  "\n- 내부 식별자(UUID·customer_id·device_id 등)는 답변에 쓰지 않는다. 거래처명·장비명·S/N·기록 코드만 쓴다.")
        msgs = [{"role": "system", "content": system}]
        if req.memories:
            msgs.append({"role": "system", "content": "직원 개인 메모(참고): " + " / ".join(req.memories)[:2000]})
        conv = [{"role": m["role"], "content": str(m["content"])} for m in req.messages if m.get("role") in ("user", "assistant")]
        if conv and conv[-1]["role"] == "user":
            conv[-1] = {"role": "user", "content": f"EVIDENCE(서버 SQL 조회 결과, JSON):\n{evidence}\n\n질문:\n{conv[-1]['content']}"}
        msgs += conv
        key = api_key(self.name)
        used, fallback = model, None
        try:
            text, u = self._primary_stream(key, model, msgs, float(s.test_ai_primary_first_response_s))
            if not text.strip():
                raise _Fail("EMPTY")
        except (_Fail, httpx.HTTPError, json.JSONDecodeError) as e:
            code = e.code if isinstance(e, _Fail) else ("FIRST_RESPONSE_TIMEOUT" if isinstance(e, httpx.TimeoutException) else type(e).__name__)
            if code == "HTTP_400" or code == "HTTP_401" or code == "HTTP_403":  # 요청·키 문제는 대체 모델로도 해결되지 않음
                return ModelResponse(status="ERROR", provider=self.name, model_id=model, error_code=code, error=getattr(e, "detail", "") or code)
            fallback = {"from": model, "to": fb, "reason": code}
            used = fb
            try:
                text, u = self._plain(key, fb, msgs)
            except _Fail as e2:
                return ModelResponse(status="ERROR", provider=self.name, model_id=fb, error_code=e2.code,
                                     error=f"{model} 실패({code}) 후 {fb} 도 실패: {e2.detail or e2.code}", usage={"fallback": fallback})
        if not text.strip():
            return ModelResponse(status="ERROR", provider=self.name, model_id=used, error_code="EMPTY", error="빈 응답", usage={"fallback": fallback})
        return ModelResponse(status="COMPLETED", text=text.strip(), provider=self.name, model_id=used, is_demo=False,
                             usage={"input_tokens": u.get("prompt_tokens"), "output_tokens": u.get("completion_tokens"),
                                    "external_test": True, "fallback": fallback})
