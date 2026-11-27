"""AnthropicProvider (5단계 후속 계약). MVP 에서는 호출하지 않는다.

- 단일 서버 키(ANTHROPIC_API_KEY)로 모든 개인 에이전트와 총괄이 공유한다. 키는 서버 환경변수에만 존재.
- ALLOW_PAID_API=true 이고 키가 있을 때만 활성화된다 (기본 false → DISABLED).
- 실제 연결 전 확인: 모델 ID·계정 권한·요금·데이터 보관 정책 (platform.claude.com 공식 문서).
- Tool Use 루프(5단계): messages.create(model, system, messages, tools) → tool_use 블록 → 서버 도구 실행기 검증·실행
  → 동일 tool_use_id 의 tool_result 와 원본 assistant content 를 그대로 재전송 → 최종 응답 → verifier.
  최대 반복 4회(제안), 읽기 도구만, 승인·임의 SQL 도구 없음.
"""
from ..config import get_settings
from .base import ModelRequest, ModelResponse

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"
MAX_TOOL_ITERATIONS = 4


class AnthropicProvider:
    name = "anthropic"

    def enabled(self) -> tuple[bool, str]:
        s = get_settings()
        if not s.allow_paid_api:
            return False, "ALLOW_PAID_API=false (유료 API 호출 미승인)"
        if not s.anthropic_api_key:
            return False, "ANTHROPIC_API_KEY 미설정"
        return True, "enabled"

    def build_payload(self, req: ModelRequest) -> dict:
        """5단계에서 사용할 요청 본문 (단위 테스트로 형식만 검증, 전송하지 않음)."""
        s = get_settings()
        evidence_block = {"type": "text", "text": "EVIDENCE(JSON, 승인 정본):\n" + str(req.evidence)[:20000]}
        msgs = [{"role": m["role"], "content": m["content"]} for m in req.messages]
        if msgs and msgs[-1]["role"] == "user":
            msgs[-1] = {"role": "user", "content": [evidence_block, {"type": "text", "text": msgs[-1]["content"]}]}
        return {"model": s.anthropic_model, "max_tokens": 1500, "system": req.system, "messages": msgs, "tools": req.tools,
                "metadata": {"user_id": req.trace_id}}

    def generate(self, req: ModelRequest) -> ModelResponse:
        ok, why = self.enabled()
        if not ok:
            return ModelResponse(status="DISABLED", provider=self.name, model_id=get_settings().anthropic_model, error_code="PROVIDER_DISABLED", error=why)
        # 의도적으로 미구현: 5단계 승인(비용·보관 정책·모델 권한 확인) 후 httpx 로 API_URL 호출 + Tool Use 루프 구현
        return ModelResponse(status="DISABLED", provider=self.name, model_id=get_settings().anthropic_model, error_code="NOT_IMPLEMENTED",
                             error="AnthropicProvider 실연동은 5단계 후속 범위입니다")
