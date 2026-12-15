"""지시서 §3(2026-12-16): Gemini 하루 상한 — 원자적 예약·정산·반환, 동시 12요청, 사용량 누락·만료 예약·자정 경계. 합성 조직(다른 시험과 무관)."""
import threading
import uuid
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import update

from app import gemini_budget as gb
from app.config import get_settings
from app.db import SessionLocal
from app.models import ContextUsage, Org


def _org():
    with SessionLocal() as db:
        o = Org(name="합성 예산 " + uuid.uuid4().hex[:6])
        db.add(o); db.commit()
        return o.org_id


def test_concurrent_reservations_never_exceed_cap(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "gemini_daily_budget_usd", 1.0)
    monkeypatch.setattr(s, "gemini_free_api_key", "")
    org = _org()
    lanes, lock = [], threading.Lock()

    def worker():
        lane = gb.acquire(org, "k", ["gemini-3.5-flash-lite"], Decimal("0.3"))
        with lock:
            lanes.append(lane)
    ts = [threading.Thread(target=worker) for _ in range(12)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    paid = [x for x in lanes if x["mode"] == "PAID"]
    assert len(paid) == 3 and all(x["mode"] == "BLOCKED" for x in lanes if x["mode"] != "PAID")   # 0.3×3=0.9 ≤ 1.0, 4번째는 넘음
    with SessionLocal() as db:
        assert gb.spent_today(db, org) == Decimal("0.9")
    gb.settle(paid[0], org, "gemini-3.5-flash-lite", 100_000, 1_000)        # 실제 0.0325 → 남은 예약 반환
    gb.release(paid[1])                                                      # 거절된 호출 → 0
    gb.settle(paid[2], org, "gemini-3.5-flash-lite", usage_known=False)      # 사용량 없음 → 예약액 그대로(보수적)
    gb.settle(paid[2], org, "gemini-3.5-flash-lite", 1, 1)                   # 같은 예약 두 번 정산 안 함(새 기록 0.00…)
    with SessionLocal() as db:
        spent = gb.spent_today(db, org)
        assert Decimal("0.3325") <= spent < Decimal("0.34")
        st = gb.status(db, org)
        assert st["usage_unknown_settled_at_estimate"] == 1
    lane = gb.acquire(org, "k", ["gemini-3.5-flash-lite"], Decimal("0.6"))  # 반환된 만큼 다시 쓸 수 있음
    assert lane["mode"] == "PAID"
    gb.release(lane)


def test_stale_reservation_expires_and_yesterday_not_counted(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "gemini_daily_budget_usd", 1.0)
    org = _org()
    lane = gb.acquire(org, "k", ["m-flash-lite"], Decimal("0.8"))
    assert lane["mode"] == "PAID"
    with SessionLocal() as db:
        assert gb.acquire(org, "k", ["m-flash-lite"], Decimal("0.5"))["mode"] == "BLOCKED"
        db.execute(update(ContextUsage).where(ContextUsage.usage_id == lane["res_id"])            # 프로세스가 죽어 정산 못 한 예약(15분 지남)
                   .values(created_at=ContextUsage.created_at - timedelta(minutes=gb.RES_TTL_MIN + 1)))
        db.commit()
        assert gb.spent_today(db, org) == Decimal("0")                                           # 자동 소멸
    paid = gb.acquire(org, "k", ["m-flash-lite"], Decimal("0.5"))
    gb.settle(paid, org, "m-flash-lite", 1_000_000, 0)
    with SessionLocal() as db:
        db.execute(update(ContextUsage).where(ContextUsage.org_id == org).values(created_at=gb.day_start() - timedelta(minutes=1)))   # 어제(KST) 기록
        db.commit()
        assert gb.spent_today(db, org) == Decimal("0")                                           # KST 자정이 지나면 새 하루
