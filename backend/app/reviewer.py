"""C18 (A33-REV, A34-ORCH-01): 총괄 AI 독립 검수 — 읽기 전용.

- 직원이 확인한 업무 활동(CONFIRMED)을 원문 대화와 대조해 기록이 대화에 근거하는지 AI 가 판단한다.
- 검수는 업무 기록을 바꾸지 않는다. 바뀌는 것은 review_status(PENDING_AI → REVIEWED|FLAGGED) 하나와 감사 기록뿐.
  이상(FLAGGED)은 실무 팀장·관리자 화면에 사유와 함께 표시된다.
- 기본 꺼짐(AI_REVIEW_ENABLED=false, A32: 독립 검수는 Owner 활성화 전 대기). 꺼져 있으면 PENDING_AI 그대로(미실행).
- 작업 큐(WorkJob, kind=AI_REVIEW)를 재사용: 서버가 죽어도 재시도·격리된다.
"""
import json
import time

import httpx
from sqlalchemy import select

from . import jobs
from .audit import audit
from .config import get_settings
from .models import Customer, Message, WorkActivity

TRANSPORT = None  # 시험용 MockTransport
FIELDS = ("activity_type", "occurred_on", "start_at", "end_at", "duration_min", "travel_min", "face_to_face", "purpose",
          "detail", "action", "result", "follow_up", "resolution_status")
PROMPT = """너는 업무 기록의 독립 검수자다. 아래 '원문 대화'는 직원이 실제로 한 말이고 '기록'은 그 대화로 만든 업무 활동이다.
기록의 각 값이 원문에 근거하는지만 본다. 원문에 없는 값(지어낸 시간·결과·대면 여부 등)이나 원문과 다른 값만 문제로 든다.
값이 비어 있는 것은 문제가 아니다. 업무를 평가하거나 고치지 않는다.
JSON 하나만 출력: {"verdict":"SUPPORTED"|"ISSUES","issues":[{"field":"...","problem":"..."}]}"""


def enabled() -> bool:
    s = get_settings()
    from .providers import test_ai
    return bool(getattr(s, "ai_review_enabled", False) and s.test_ai_enabled and test_ai.api_key("test_gemini"))


def enqueue_activity(db, a: WorkActivity):
    if not enabled():
        return None
    return jobs.enqueue(db, org_id=a.org_id, kind="AI_REVIEW", ref_id=a.activity_id, key=f"ai_review:activity:{a.activity_id}:v{a.version}")


def _ask(payload: str, org_id=None) -> dict:
    from . import gemini_budget
    from .db import SessionLocal
    from .providers import test_ai
    s = get_settings()
    models = [m.strip() for m in (s.chat_agent_gemini_models or "").split(",") if m.strip()] or [test_ai.model_for("test_gemini")]
    key, mode = test_ai.api_key("test_gemini"), "PAID"
    lane = {"mode": "PAID", "res_id": None}
    if org_id is not None:   # v2.4 하루 비용 상한 — 지시서 §3: 예약 → 정산
        lane = gemini_budget.acquire(org_id, key, models, gemini_budget.estimate(models[0], len(payload) + len(PROMPT), 2048), purpose="ai_review")
        if lane["mode"] == "BLOCKED":
            raise RuntimeError("AI_REVIEW_DAILY_CAP")
        key, models, mode = lane["key"], lane["models"], lane["mode"]
    last = None
    with httpx.Client(transport=TRANSPORT, timeout=httpx.Timeout(30.0, connect=10.0)) as c:
        for m in models:
            r = c.post(f"{test_ai.BASE_URL}/chat/completions", headers={"Authorization": f"Bearer {key}"},
                       json={"model": m, "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": payload}],
                             "response_format": {"type": "json_object"}})
            if r.status_code == 200 and org_id is not None:
                u = r.json().get("usage") or {}
                gemini_budget.settle(lane, org_id, m, int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0),
                                     usage_known=bool(u), purpose="ai_review")
            if r.status_code == 200:
                text = ((r.json().get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                return json.loads(text[text.find("{"): text.rfind("}") + 1])
            last = r.status_code
            if r.status_code not in (429, 500, 502, 503, 504):
                break
    gemini_budget.release(lane)
    raise RuntimeError(f"AI_REVIEW_HTTP_{last}")


def execute(db, j) -> None:
    """작업 큐 실행: 활동 1건 검수. 확정 이후 바뀌었거나 이미 검수됐으면 아무것도 바꾸지 않고 끝낸다."""
    a = db.get(WorkActivity, j.ref_id, populate_existing=True)
    if not a or a.confirmation_status != "CONFIRMED" or a.review_status != "PENDING_AI" or not j.idempotency_key.endswith(f":v{a.version}"):
        jobs.complete_in_tx(db)
        db.commit()
        return
    snapshot = {k: (getattr(a, k).isoformat() if hasattr(getattr(a, k), "isoformat") else getattr(a, k)) for k in FIELDS}
    snapshot["customer"] = db.get(Customer, a.customer_id).canonical_name if a.customer_id else None
    msgs = [db.get(Message, __import__("uuid").UUID(m)) for m in (a.source_message_ids or [])]
    from .harness import grounding_guard  # 검수 AI 는 질문자가 아님 → 웹검색 근거 답변 본문은 넣지 않음(P1-T9 R4, 약관 분석 금지)
    source = "\n".join(grounding_guard.for_viewer(m.role, m.content, m.content_blocks, owner_id=None, viewer_id=None) or "" for m in msgs if m)
    version, org = a.version, a.org_id
    db.rollback()  # 외부 호출 동안 트랜잭션·잠금을 잡지 않는다
    t0 = time.monotonic()
    verdict = _ask(f"원문 대화:\n{source or '(원문 없음)'}\n\n기록:\n{json.dumps(snapshot, ensure_ascii=False)}", org_id=org)
    a = db.get(WorkActivity, j.ref_id, populate_existing=True, with_for_update=True)
    if a.version != version or a.review_status != "PENDING_AI":  # 검수 중 기록이 바뀌면 결과를 쓰지 않음
        jobs.complete_in_tx(db)
        db.commit()
        return
    issues = [i for i in (verdict.get("issues") or []) if isinstance(i, dict)][:10]
    flagged = verdict.get("verdict") == "ISSUES" and bool(issues) or not source
    a.review_status = "FLAGGED" if flagged else "REVIEWED"  # 검수가 바꾸는 유일한 값
    audit(db, org_id=a.org_id, actor_id=None, action="ai_review.activity", target_type="work_activity", target_id=a.activity_id,
          status=a.review_status, detail={"version": version, "issues": issues or ([{"field": "source", "problem": "원문 대화 없음"}] if not source else []),
                                          "ms": int((time.monotonic() - t0) * 1000), "reviewer": "gemini(read-only)"})
    jobs.complete_in_tx(db)
    db.commit()


def flagged(db, user, limit: int = 50) -> list[dict]:
    """이상 표시된 활동과 검수 사유(실무 팀장 담당 범위·관리자)."""
    from .api.practice import _activity_visible, activity_dict
    from .models import AuditLog
    rows = db.scalars(select(WorkActivity).where(WorkActivity.org_id == user.org_id, WorkActivity.review_status == "FLAGGED")
                      .order_by(WorkActivity.updated_at.desc()).limit(limit))
    out = []
    for a in rows:
        if not _activity_visible(db, user, a):
            continue
        log = db.scalar(select(AuditLog).where(AuditLog.action == "ai_review.activity", AuditLog.target_id == str(a.activity_id))
                        .order_by(AuditLog.audit_id.desc()).limit(1))
        out.append(activity_dict(db, a) | {"issues": (log.detail or {}).get("issues", []) if log else []})
    return out
