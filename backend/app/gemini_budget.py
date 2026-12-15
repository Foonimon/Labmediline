"""Gemini 하루 비용 상한(기획서 v2.4 §2, Owner 2026-12-15 통화).

- 조직 전체 하루(KST 0시 기준) GEMINI_DAILY_BUDGET_USD(기본 10달러). 앱이 Gemini 호출마다 비용을 기록·합산한다
  (토큰 단가 기준 + 웹 검색 1회 비용 포함). 구글 콘솔 예산 알림은 보조일 뿐 자동 차단이 아니다.
- 상한에 닿으면 앱이 유료 호출을 막고, 멈추지 않고 무료 API(GEMINI_FREE_API_KEY, 기본 모델 gemini-3.5-flash)로
  그날 남은 전체 Gemini 호출을 처리한다. 다음 날 0시(KST)에 유료로 복귀.
- 무료 키가 설정되지 않았으면 유료로 계속 쓰지 않고 막는다(상한이 우선). 무료 등급 조건은 §19-D17 미확인.
- 기록 저장(migration 없음): context_usage 행(breakdown.kind='gemini_cost', is_mock=false). 별도 트랜잭션으로 바로 커밋해
  대화가 실패·롤백돼도 쓴 비용은 남는다.
- 단가는 PROPOSED(공식 요금표 확인 후 GEMINI_PRICES_JSON 으로 덮어쓰기). 모르는 모델은 비싼 쪽(flash) 단가로 계산.
"""
import json
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import Numeric, cast, func, select

from .config import get_settings
from .models import ContextUsage

KIND = "gemini_cost"
# USD / 1M tokens (input, output) — PROPOSED, 이름에 들어간 낱말로 찾는다(긴 것 먼저)
DEFAULT_PRICES = {"flash-lite": (0.10, 0.40), "flash": (0.30, 2.50), "pro": (1.25, 10.0), "embedding": (0.15, 0.0)}


def prices() -> dict:
    s = get_settings()
    p = dict(DEFAULT_PRICES)
    try:
        p.update({k: tuple(v) for k, v in json.loads(s.gemini_prices_json or "{}").items()})
    except (ValueError, TypeError):
        pass
    return p


def price(model: str) -> tuple[float, float]:
    m = (model or "").lower()
    p = prices()
    for k in sorted(p, key=len, reverse=True):
        if k in m:
            return p[k]
    return p.get("flash", DEFAULT_PRICES["flash"])


def cost(model: str, input_tokens: int = 0, output_tokens: int = 0, web_queries: int = 0) -> Decimal:
    i, o = price(model)
    usd = (input_tokens or 0) * i / 1e6 + (output_tokens or 0) * o / 1e6 + (web_queries or 0) * float(get_settings().gemini_web_search_cost_usd)
    return Decimal(str(round(usd, 6)))


def day_start():
    return datetime.now(ZoneInfo("Asia/Seoul")).replace(hour=0, minute=0, second=0, microsecond=0)


def spent_today(db, org_id) -> Decimal:
    v = db.scalar(select(func.coalesce(func.sum(cast(ContextUsage.breakdown["usd"].astext, Numeric(12, 6))), 0))
                  .where(ContextUsage.org_id == org_id, ContextUsage.breakdown["kind"].astext == KIND,
                         ContextUsage.breakdown["mode"].astext == "PAID", ContextUsage.created_at >= day_start()))
    return Decimal(str(v or 0))


def free_models() -> list[str]:
    return [m.strip() for m in (get_settings().gemini_free_models or "").split(",") if m.strip()]


def route(db, org_id, paid_key: str, paid_models: list[str]) -> dict:
    """이번 호출을 어디로: PAID(상한 전) · FREE(상한 도달 → 무료 키) · BLOCKED(상한 도달, 무료 키 없음)."""
    s = get_settings()
    cap = Decimal(str(s.gemini_daily_budget_usd or 0))
    if cap <= 0:   # 0 이하 = 상한 없음(시험·비상용)
        return {"mode": "PAID", "key": paid_key, "models": paid_models, "spent": None, "cap": None}
    spent = spent_today(db, org_id)
    if spent < cap:
        return {"mode": "PAID", "key": paid_key, "models": paid_models, "spent": spent, "cap": cap}
    if (s.gemini_free_api_key or "").strip() and free_models():
        return {"mode": "FREE", "key": s.gemini_free_api_key.strip(), "models": free_models(), "spent": spent, "cap": cap}
    return {"mode": "BLOCKED", "key": None, "models": [], "spent": spent, "cap": cap}


def charge(org_id, model: str, input_tokens: int = 0, output_tokens: int = 0, web_queries: int = 0, mode: str = "PAID",
           purpose: str = "chat", run_id=None, session_id=None) -> Decimal:
    """호출 1건 비용 기록(별도 트랜잭션·즉시 커밋). 무료(FREE)는 0달러로 남겨 사용량만 보이게."""
    from .db import SessionLocal
    usd = cost(model, input_tokens, output_tokens, web_queries) if mode == "PAID" else Decimal("0")
    with SessionLocal() as db:
        db.add(ContextUsage(org_id=org_id, run_id=run_id, session_id=session_id, model_key=(model or "?")[:80],
                            breakdown={"kind": KIND, "mode": mode, "purpose": purpose, "usd": str(usd), "input": int(input_tokens or 0),
                                       "output": int(output_tokens or 0), "web_queries": int(web_queries or 0)},
                            total_tokens=int(input_tokens or 0) + int(output_tokens or 0), is_mock=False))
        db.commit()
    return usd


def status(db, org_id) -> dict:
    """화면·Hermes 보고용: 오늘 쓴 비용·상한·현재 경로."""
    s = get_settings()
    spent = spent_today(db, org_id)
    from collections import Counter
    rows = Counter(db.scalars(select(ContextUsage.breakdown["mode"].astext).where(
        ContextUsage.org_id == org_id, ContextUsage.breakdown["kind"].astext == KIND, ContextUsage.created_at >= day_start()))).items()
    cap = Decimal(str(s.gemini_daily_budget_usd or 0))
    mode = "PAID" if cap <= 0 or spent < cap else ("FREE" if (s.gemini_free_api_key or "").strip() and free_models() else "BLOCKED")
    return {"spent_usd": str(spent.quantize(Decimal("0.0001"))), "cap_usd": str(cap), "mode": mode, "calls_by_mode": {m: n for m, n in rows},
            "free_key_configured": bool((s.gemini_free_api_key or "").strip()), "free_models": free_models(),
            "prices_note": "단가 PROPOSED — 공식 요금표 확인 후 GEMINI_PRICES_JSON 으로 조정"}
