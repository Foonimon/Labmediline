"""Gemini 하루 비용 상한(기획서 v2.4 §2, Owner 2026-12-15 통화).

- 조직 전체 하루(KST 0시 기준) GEMINI_DAILY_BUDGET_USD(기본 10달러). 앱이 Gemini 호출마다 비용을 기록·합산한다
  (토큰 단가 기준 + 웹 검색 1회 비용 포함). 구글 콘솔 예산 알림은 보조일 뿐 자동 차단이 아니다.
- 상한에 닿으면 앱이 유료 호출을 막고, 멈추지 않고 무료 API(GEMINI_FREE_API_KEY, 기본 모델 gemini-3.5-flash-lite)로
  그날 남은 전체 Gemini 호출을 처리한다. 다음 날 0시(KST)에 유료로 복귀.
  (Owner 말씀은 '3.5 Flash' — 공식 요금표(2026-12-15 확인)에 'Gemini 3.5 Flash' 는 없고 3.5 Flash-Lite·3.8 Flash 가 무료 등급 있음 → 책갈피 K4 에서 확정)
- 무료 키가 설정되지 않았으면 유료로 계속 쓰지 않고 막는다(상한이 우선). 무료 등급 조건은 §19-D17 미확인.
- 기록 저장(migration 없음): context_usage 행(breakdown.kind='gemini_cost', is_mock=false). 별도 트랜잭션으로 바로 커밋해
  대화가 실패·롤백돼도 쓴 비용은 남는다.
- 단가: 공식 요금표(aistudio.google.com/docs/pricing, 2026-12-15 원문 확인) Standard 유료 등급. 덮어쓰기 GEMINI_PRICES_JSON.
  요금표에 없는 이름(예: gemini-flash-lite-latest)은 같은 계열의 비싼 쪽으로 계산(덜 세지 않게).
- 웹 검색(Grounding): 2.5 Flash-Lite 유료 등급은 하루 1,500건 무료(Flash 와 공유) 뒤 1,000건당 35달러 → 무료 구간은 0달러로 센다.
"""
import json
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import Numeric, cast, func, select

from .config import get_settings
from .models import ContextUsage

KIND = "gemini_cost"
# USD / 1M tokens (input, output) — 공식 요금표 Standard 유료 등급(2026-12-15 확인). 이름에 들어간 낱말로 찾는다(긴 것 먼저).
DEFAULT_PRICES = {
    "3.5-flash-lite": (0.30, 2.50),     # 원문 확인: input $0.30, output $2.50
    "2.5-flash-lite": (0.10, 0.40),     # 원문 확인: input $0.10(text), output $0.40
    "3.1-flash-lite": (0.25, 1.50),     # 요금표 요약(원문 미대조)
    "flash-lite": (0.30, 2.50),         # 이름에 버전 없는 flash-lite(-latest 등) → 3.5 Flash-Lite 로(덜 세지 않게)
    "3.8-flash": (0.75, 3.75),          # 원문 확인: 2026-12-31 까지. 2027-01-01 부터 2배(아래 FROM_2027)
    "3.6-flash": (0.75, 3.75),
    "flash": (0.75, 3.75),              # 버전 모르는 flash → 3.8 Flash 단가
    "pro": (2.00, 12.00),               # 3.1 Pro Preview(200k 이하, 요약)
    "embedding": (0.15, 0.0),           # 원문 확인: gemini-embedding-001 input $0.15
}
FROM_2027 = {"3.8-flash": (1.50, 7.50), "3.6-flash": (1.50, 7.50), "flash": (1.50, 7.50)}   # 원문: 2027-01-01 부터


def prices() -> dict:
    s = get_settings()
    p = dict(DEFAULT_PRICES)
    try:
        p.update({k: tuple(v) for k, v in json.loads(s.gemini_prices_json or "{}").items()})
    except (ValueError, TypeError):
        pass
    return p


def price(model: str, day=None) -> tuple[float, float]:
    m = (model or "").lower()
    p = prices()
    try:
        custom = json.loads(get_settings().gemini_prices_json or "{}")
    except ValueError:
        custom = {}
    day = day or datetime.now(ZoneInfo("Asia/Seoul")).date()
    for k in sorted(p, key=len, reverse=True):
        if k in m:
            if k in FROM_2027 and k not in custom and day.year >= 2027:
                return FROM_2027[k]
            return p[k]
    return p.get("flash", DEFAULT_PRICES["flash"])


def cost(model: str, input_tokens: int = 0, output_tokens: int = 0, web_queries: int = 0) -> Decimal:
    i, o = price(model)
    usd = (input_tokens or 0) * i / 1e6 + (output_tokens or 0) * o / 1e6 + (web_queries or 0) * float(get_settings().gemini_web_search_cost_usd)
    return Decimal(str(round(usd, 6)))


def day_start():
    return datetime.now(ZoneInfo("Asia/Seoul")).replace(hour=0, minute=0, second=0, microsecond=0)


RES_TTL_MIN = 15          # 정산되지 않은 예약은 15분 뒤 자동 소멸(프로세스가 죽어도 예산이 영구히 묶이지 않게)
DEFAULT_MAX_OUTPUT = 8192 # 예약 때 가정하는 최대 출력 토큰(보수적)


def _today_filter(org_id):
    from datetime import timedelta
    from sqlalchemy import and_, or_
    stale = datetime.now(ZoneInfo("Asia/Seoul")) - timedelta(minutes=RES_TTL_MIN)
    return and_(ContextUsage.org_id == org_id, ContextUsage.breakdown["kind"].astext == KIND, ContextUsage.created_at >= day_start(),
                or_(ContextUsage.breakdown["mode"].astext == "PAID",
                    and_(ContextUsage.breakdown["mode"].astext == "RESERVED", ContextUsage.created_at >= stale)))


def spent_today(db, org_id) -> Decimal:
    """오늘(KST) 정산된 유료 비용 + 아직 정산 전인 살아 있는 예약액(지시서 §3: 동시 요청도 상한을 넘지 않게)."""
    v = db.scalar(select(func.coalesce(func.sum(cast(ContextUsage.breakdown["usd"].astext, Numeric(12, 6))), 0)).where(_today_filter(org_id)))
    return Decimal(str(v or 0))


def free_models() -> list[str]:
    return [m.strip() for m in (get_settings().gemini_free_models or "").split(",") if m.strip()]


def _cap() -> Decimal:
    return Decimal(str(get_settings().gemini_daily_budget_usd or 0))


def _free_lane(spent=None, cap=None) -> dict:
    s = get_settings()
    if (s.gemini_free_api_key or "").strip() and free_models():
        return {"mode": "FREE", "key": s.gemini_free_api_key.strip(), "models": free_models(), "spent": spent, "cap": cap, "res_id": None}
    return {"mode": "BLOCKED", "key": None, "models": [], "spent": spent, "cap": cap, "res_id": None}


def route(db, org_id, paid_key: str, paid_models: list[str]) -> dict:
    """읽기 전용 경로 판단(예약 없음 — 화면 표시·사전 확인용). 실제 호출 전에는 acquire() 로 예약한다."""
    cap = _cap()
    if cap <= 0:   # 0 이하 = 상한 없음(시험·비상용)
        return {"mode": "PAID", "key": paid_key, "models": paid_models, "spent": None, "cap": None, "res_id": None}
    spent = spent_today(db, org_id)
    if spent < cap:
        return {"mode": "PAID", "key": paid_key, "models": paid_models, "spent": spent, "cap": cap, "res_id": None}
    return _free_lane(spent, cap)


def estimate(model: str, input_chars: int, max_output_tokens: int = DEFAULT_MAX_OUTPUT, web_queries: int = 0) -> Decimal:
    """요청 전 예상 최대 비용(보수적): 입력은 글자 수 ≈ 토큰(한국어 보수), 출력은 최대치로 가정."""
    return cost(model, int(input_chars) + 200, max_output_tokens, web_queries)


def acquire(org_id, paid_key: str, paid_models: list[str], est_usd: Decimal, purpose: str = "chat", run_id=None, session_id=None) -> dict:
    """지시서 §3 ①~② — 남은 예산 확인과 예약을 조직·날짜 잠금(pg_advisory_xact_lock) 안에서 원자적으로.
    예약 가능 → PAID(res_id). 불가 → 무료 키 있으면 FREE, 없으면 BLOCKED(유료 호출 안 함, K4 보류)."""
    from sqlalchemy import text as _t
    from .db import SessionLocal
    cap = _cap()
    if cap <= 0:
        return {"mode": "PAID", "key": paid_key, "models": paid_models, "spent": None, "cap": None, "res_id": None, "est": est_usd}
    with SessionLocal() as db:
        db.execute(_t("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": f"gemini_budget:{org_id}:{day_start().date()}"})
        spent = spent_today(db, org_id)
        if spent + est_usd > cap:
            db.commit()
            return _free_lane(spent, cap)
        row = ContextUsage(org_id=org_id, run_id=run_id, session_id=session_id, model_key=(paid_models[0] if paid_models else "?")[:80],
                           breakdown={"kind": KIND, "mode": "RESERVED", "purpose": purpose, "usd": str(est_usd), "reserved": str(est_usd)},
                           total_tokens=0, is_mock=False)
        db.add(row)
        db.commit()
        return {"mode": "PAID", "key": paid_key, "models": paid_models, "spent": spent, "cap": cap, "res_id": row.usage_id, "est": est_usd}


def settle(lane: dict, org_id, model: str, input_tokens: int = 0, output_tokens: int = 0, web_queries: int = 0, usage_known: bool = True,
           purpose: str = "chat", run_id=None, session_id=None) -> Decimal:
    """지시서 §3 ④~⑤ — 실제 사용량으로 정산(예약액과 차이는 반환). 사용량 정보가 없으면(스트림 중단·timeout) 예약액 그대로(보수적)."""
    from .db import SessionLocal
    if lane.get("mode") != "PAID" or not lane.get("res_id"):
        return charge(org_id, model, input_tokens, output_tokens, web_queries, mode=lane.get("mode") or "PAID", purpose=purpose,
                      run_id=run_id, session_id=session_id)
    actual = cost(model, input_tokens, output_tokens, web_queries) if usage_known else Decimal(str(lane.get("est") or 0))
    with SessionLocal() as db:
        row = db.get(ContextUsage, lane["res_id"], with_for_update=True)
        if row is not None and (row.breakdown or {}).get("mode") == "RESERVED":
            row.breakdown = {**row.breakdown, "mode": "PAID", "usd": str(actual), "input": int(input_tokens or 0), "output": int(output_tokens or 0),
                             "web_queries": int(web_queries or 0), "usage_known": bool(usage_known), "purpose": purpose}
            row.model_key = (model or row.model_key)[:80]
            row.total_tokens = int(input_tokens or 0) + int(output_tokens or 0)
            db.commit()
            lane["res_id"] = None   # 같은 예약을 두 번 정산하지 않음
            return actual
    return charge(org_id, model, input_tokens, output_tokens, web_queries, mode="PAID", purpose=purpose, run_id=run_id, session_id=session_id)


def release(lane: dict) -> None:
    """호출이 실제로 이뤄지지 않았거나 거절(4xx·5xx·429)된 예약 반환."""
    from .db import SessionLocal
    if not lane.get("res_id"):
        return
    with SessionLocal() as db:
        row = db.get(ContextUsage, lane["res_id"], with_for_update=True)
        if row is not None and (row.breakdown or {}).get("mode") == "RESERVED":
            row.breakdown = {**row.breakdown, "mode": "RELEASED", "usd": "0"}
            db.commit()
    lane["res_id"] = None


def charge(org_id, model: str, input_tokens: int = 0, output_tokens: int = 0, web_queries: int = 0, mode: str = "PAID",
           purpose: str = "chat", run_id=None, session_id=None) -> Decimal:
    """예약 없이 바로 기록(무료 경로·상한 없음). 무료(FREE)는 0달러로 남겨 사용량만 보이게."""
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
    unknown = db.scalar(select(func.count()).select_from(ContextUsage).where(
        ContextUsage.org_id == org_id, ContextUsage.breakdown["kind"].astext == KIND, ContextUsage.created_at >= day_start(),
        ContextUsage.breakdown["usage_known"].astext == "false")) or 0
    return {"spent_usd": str(spent.quantize(Decimal("0.0001"))), "cap_usd": str(cap), "mode": mode, "calls_by_mode": {m: n for m, n in rows},
            "free_key_configured": bool((s.gemini_free_api_key or "").strip()), "free_models": free_models(),
            "usage_unknown_settled_at_estimate": int(unknown),
            "prices_note": "단가 = 공식 요금표(2026-12-15). 예약(보수적 추정) → 실제 사용량 정산. 사용량을 못 받은 호출은 예약액으로 정산(청구 대사 시 참고)"}
