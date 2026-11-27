"""ManualProvider: 서버는 모델을 호출하지 않는다.
직원이 '수동 Claude 요청'을 복사해 본인의 공식 Claude 세션에서 직접 질의하고 결과를 붙여넣는다.
(구독 계정·토큰·세션을 서버가 중계하지 않음. 합성/승인 정보만 사용할 것.)
붙여넣은 응답은 verifier 를 통과해야 표시되며, 업무 정본을 갱신하지 않는다."""
import json

from .base import ModelRequest, ModelResponse


class ManualProvider:
    name = "manual"

    def generate(self, req: ModelRequest) -> ModelResponse:
        convo = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in req.messages[-8:])
        prompt = (
            f"[SYSTEM]\n{req.system}\n\n[개인 메모]\n" + ("\n".join(f"- {m}" for m in req.memories) or "(없음)") +
            f"\n\n[EVIDENCE — 서버 SQL 조회 결과, 승인 정본만]\n{json.dumps(req.evidence, ensure_ascii=False, indent=1)[:12000]}"
            f"\n\n[대화]\n{convo}\n\n[요청] 위 EVIDENCE 만 근거로 한국어로 답하라. 근거 없는 수치·기록 ID 금지."
            f"\n(trace_id={req.trace_id}, policy={req.policy_version}, prompt={req.prompt_version})"
        )
        return ModelResponse(status="WAITING_MANUAL", provider=self.name, model_id="manual-user-session", manual_prompt=prompt)
