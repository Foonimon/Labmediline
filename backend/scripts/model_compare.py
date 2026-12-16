"""모델 비교 하네스(지시서 §22, 2026-12-16) — 같은 질문·같은 데이터로 현재 채팅 모델과 후보 모델(예: Gemini 4 계열)을 비교.

실제(유료) 호출은 Owner 승인 후에만: `--live` 를 주지 않으면 외부 호출 없이 MockTransport 로 하네스만 점검한다.
모델 이름·가격·한도·도구 호출 지원 여부는 실행 시점 Google 공식 문서로 확인해 인자로 넘긴다(코드에 박지 않음).

사용(격리 QA DB 에서만):
  python -m scripts.model_compare --questions q.json --models gemini-3.5-flash-lite,<후보 모델> [--live] [--user staff.a@demo.local] [--out result.json]
q.json: [{"q": "질문", "expect_tools": ["resolve_customer"], "expect_contains": ["LX-7180"]}, ...]

지표: 응답 성공·지연(ms)·입출력 토큰·비용(USD, 하루 상한 정산 기록 기준)·사용 도구·기대 도구 선택 정확도·기대 문구 포함·사실 대조 결과(근거 없는 기록 번호)·실패 코드.
운영 모델 변경·신규 유료 호출은 이 결과를 Owner 에게 제출하고 승인받은 뒤(지시서 §22).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import uuid

import httpx
from sqlalchemy import select


def run(questions: list[dict], models: list[str], email: str, live: bool) -> dict:
    from app.config import get_settings
    from app.db import SessionLocal
    from app.harness import direct_agent
    from app.models import Agent, AgentRun, ChatSession, Message, User
    from app.security import allowed_customer_ids
    s = get_settings()
    db_url = s.db_url()
    if live and not ("qa" in db_url or "127.0.0.1" in db_url or "localhost" in db_url):
        raise SystemExit("운영 DB 로 보이는 연결에서는 실행하지 않습니다(격리 QA DB 전용)")
    if not live:
        direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(lambda req: httpx.Response(200, json={
            "choices": [{"message": {"role": "assistant", "content": "MOCK 응답(실제 모델 아님)"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1}}))
    out = {"live": live, "models": models, "items": [], "note": "MOCK — 하네스 점검용, 모델 품질 판단 금지" if not live else "LIVE"}
    orig_models, orig_enabled, orig_key = s.chat_agent_gemini_models, s.test_ai_enabled, s.test_ai_gemini_api_key
    try:
        s.test_ai_enabled = True
        if not live:
            s.test_ai_gemini_api_key = "mock-key-no-network"   # MOCK: 외부로 나가지 않음(MockTransport)
        for model in models:
            s.chat_agent_gemini_models = model
            for i, q in enumerate(questions):
                with SessionLocal() as db:
                    user = db.scalar(select(User).where(User.email == email))
                    agent = db.scalar(select(Agent).where(Agent.user_id == user.user_id))
                    sess = ChatSession(agent_id=agent.agent_id, user_id=user.user_id, org_id=user.org_id, title=f"모델 비교 {model} #{i + 1}")
                    db.add(sess); db.flush()
                    um = Message(session_id=sess.session_id, seq=1, role="user", content=q["q"])
                    db.add(um); db.flush()
                    run_obj = AgentRun(org_id=user.org_id, agent_id=agent.agent_id, user_id=user.user_id, session_id=sess.session_id, request_id="cmp-" + uuid.uuid4().hex, policy_version=agent.policy_version, prompt_version="compare",
                                       status="MODEL", provider="test_gemini", trace_id=uuid.uuid4().hex)
                    db.add(run_obj); db.flush()
                    t0 = time.time()
                    row = {"model": model, "q": q["q"]}
                    try:
                        r = direct_agent.run(db, user, sess, run_obj, um, q["q"], allowed_customer_ids(db, user), provider="test_gemini", allow_schedule_write=False)
                        used = [t["tool"] for t in r["trace"]]
                        exp_t, exp_c = q.get("expect_tools") or [], q.get("expect_contains") or []
                        row |= {"ok": True, "latency_ms": int((time.time() - t0) * 1000), "model_id": r["model_id"],
                                "input_tokens": r["usage"].get("input_tokens"), "output_tokens": r["usage"].get("output_tokens"),
                                "cost_usd": r["usage"].get("cost_usd"), "tools": used,
                                "tool_choice_ok": all(t in used for t in exp_t) if exp_t else None,
                                "contains_ok": all(c in r["answer"] for c in exp_c) if exp_c else None,
                                "fact_check": (r.get("verification") or {}).get("status"), "answer_chars": len(r["answer"])}
                    except Exception as e:   # noqa: BLE001 — 비교 결과에 실패로 남김
                        row |= {"ok": False, "latency_ms": int((time.time() - t0) * 1000), "error": getattr(e, "code", None) or type(e).__name__}
                    db.rollback()   # 비교용 세션·실행 기록은 남기지 않음(비용 정산 기록은 별도 세션으로 이미 남음)
                    out["items"].append(row)
    finally:
        s.chat_agent_gemini_models, s.test_ai_enabled, s.test_ai_gemini_api_key = orig_models, orig_enabled, orig_key
        direct_agent.GEMINI_TRANSPORT = None
    summ = {}
    for m in models:
        rows = [x for x in out["items"] if x["model"] == m]
        ok = [x for x in rows if x.get("ok")]
        summ[m] = {"n": len(rows), "ok": len(ok), "avg_latency_ms": int(sum(x["latency_ms"] for x in ok) / len(ok)) if ok else None,
                   "tool_choice_ok": sum(1 for x in ok if x.get("tool_choice_ok")), "contains_ok": sum(1 for x in ok if x.get("contains_ok")),
                   "fact_fail": sum(1 for x in ok if x.get("fact_check") == "FAIL"),
                   "cost_usd": round(sum(float(x.get("cost_usd") or 0) for x in ok), 4)}
    out["summary"] = summ
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--questions", required=True)
    ap.add_argument("--models", required=True, help="쉼표로 구분한 모델 이름(공식 문서 확인 후)")
    ap.add_argument("--user", default="staff.a@demo.local")
    ap.add_argument("--live", action="store_true", help="실제 유료 호출(Owner 승인 후에만)")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    qs = json.load(open(a.questions, encoding="utf-8"))
    res = run(qs, [m.strip() for m in a.models.split(",") if m.strip()], a.user, a.live)
    text = json.dumps(res, ensure_ascii=False, indent=2, default=str)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(text)
    print(json.dumps(res["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
