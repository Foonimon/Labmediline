"""업무 그래프(지시서 §20, 2026-12-16) — 자연어 요청 → 실제 PostgreSQL 조회 → 서버가 계산한 점·막대 데이터 → 화면 코드가 그린다.

이미지 생성 AI 로 숫자 그래프를 그리지 않는다. 데이터가 없으면 그래프를 만들지 않는다(EMPTY + 이유).
결과에는 계산 조건·기간·단위·표본 수·원본 근거(기록 ID)를 함께 돌려준다. 거래처는 보는 사람 권한 범위 안만.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import select

from .direct_records import trusted
from .models import CalEvent, Customer, Device, EquipmentModel, QcResult, ServiceReport, TeamEvent, User, WorkActivity

KINDS = {"QC_TREND": "QC 추세", "CAL_HISTORY": "Cal 수행 이력", "ACTIVITY_TREND": "업무 활동 추이", "FAILURES_BY_MODEL": "장비 모델별 장애(서비스리포트) 건수",
         "VISITS_BY_CUSTOMER": "거래처별 방문 일정 건수", "REPORT_OUTCOME": "장애 해결·재발 현황", "MONTHLY_REPORTS": "월별 서비스리포트 건수"}
RESOLVED = re.compile(r"(정상|해결|완료|회복|양호)")
MAX_POINTS = 1000


def _d(v) -> date | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def _month(d: date) -> str:
    return f"{d.year}-{d.month:02d}"


def _empty(kind, why, cond) -> dict:
    return {"status": "EMPTY", "kind": kind, "reason": why, "conditions": cond,
            "note": "조회 결과가 없어 그래프를 만들지 않았습니다(임의 생성 금지)."}


def build(db, user: User, allowed, kind: str, customer_id=None, serial: str | None = None, analyte: str | None = None,
          date_from: str | None = None, date_to: str | None = None) -> dict:
    if kind not in KINDS:
        raise ValueError(f"그래프 종류는 {', '.join(KINDS)} 중 하나")
    today = date.today()
    d1 = _d(date_to) or today
    d0 = _d(date_from) or (d1 - timedelta(days=365))
    if d0 > d1:
        d0, d1 = d1, d0
    org = user.org_id
    custs = {c.customer_id: c for c in db.scalars(select(Customer).where(Customer.org_id == org)) if allowed is None or c.customer_id in allowed}
    if customer_id is not None and customer_id not in custs:
        raise ValueError("이 거래처는 조회 권한 범위 밖이거나 없습니다")
    devs = {d.device_id: d for d in db.scalars(select(Device).where(Device.org_id == org)) if d.customer_id in custs}
    if customer_id is not None:
        devs = {k: v for k, v in devs.items() if v.customer_id == customer_id}
    if serial:
        devs = {k: v for k, v in devs.items() if (v.serial_no or "").strip().upper() == serial.strip().upper()}
        if not devs:
            raise ValueError("이 S/N 의 장비를 권한 범위 안에서 찾지 못했습니다")
    std = {m.model_id: m.standard_name for m in db.scalars(select(EquipmentModel).where(EquipmentModel.org_id == org))}
    cond = {"기간": f"{d0.isoformat()} ~ {d1.isoformat()}", "거래처": custs[customer_id].canonical_name if customer_id else "권한 범위 전체",
            "장비 S/N": serial or None, "항목": analyte or None}
    cond = {k: v for k, v in cond.items() if v}

    if kind == "QC_TREND":
        if not analyte:
            raise ValueError("QC 추세는 검사 항목(analyte)이 필요합니다")
        rows = [q for q in db.scalars(select(QcResult).where(trusted(QcResult), QcResult.org_id == org, QcResult.device_id.in_(list(devs) or [None]))
                                      .order_by(QcResult.measured_at)) if (q.analyte or "").strip().lower() == analyte.strip().lower()
                and q.value is not None and d0 <= (_d(q.measured_at) or d0) <= d1][:MAX_POINTS]
        if not rows:
            return _empty(kind, "그 기간·항목의 QC 결과가 없습니다", cond)
        units = {q.unit for q in rows if q.unit}
        if len(units) > 1:
            return _empty(kind, f"단위가 섞여 있어 한 그래프로 그리지 않습니다: {', '.join(sorted(units))}", cond)
        by = defaultdict(list)
        for q in rows:
            by[f"{q.level or '수준 미기재'}" + (f" · Lot {q.lot}" if q.lot else "")].append([_d(q.measured_at).isoformat(), float(q.value)])
        lows, highs = {q.reference_low for q in rows if q.reference_low is not None}, {q.reference_high for q in rows if q.reference_high is not None}
        unit = next(iter(units), None)
        return {"status": "OK", "kind": kind, "chart": {"type": "line", "title": f"QC 추세 — {analyte}", "x": "측정일", "y": f"측정값{f' ({unit})' if unit else ''}",
                "unit": unit, "series": [{"name": k, "points": v} for k, v in by.items()],
                "band": {"low": float(next(iter(lows))), "high": float(next(iter(highs)))} if len(lows) == 1 and len(highs) == 1 else None,
                "n": len(rows), "conditions": cond, "source": "QC 결과(qc_results, 확정 기록)", "source_ids": [str(q.qc_id) for q in rows[:200]]}}

    if kind == "CAL_HISTORY":
        rows = [c for c in db.scalars(select(CalEvent).where(trusted(CalEvent), CalEvent.org_id == org, CalEvent.device_id.in_(list(devs) or [None])))
                if d0 <= (_d(c.performed_at) or d0) <= d1 and (not analyte or (c.analyte or "").lower() == analyte.lower())]
        if not rows:
            return _empty(kind, "그 기간의 Cal 기록이 없습니다", cond)
        by = defaultdict(Counter)
        for c in rows:
            by[c.analyte or "항목 미기재"][_month(_d(c.performed_at))] += 1
        months = sorted({m for v in by.values() for m in v})
        return {"status": "OK", "kind": kind, "chart": {"type": "bar", "title": "Cal 수행 이력(월별 건수)", "x": "월", "y": "건수", "unit": "건",
                "series": [{"name": a, "points": [[m, v.get(m, 0)] for m in months]} for a, v in sorted(by.items())][:12],
                "n": len(rows), "conditions": cond, "source": "Cal 기록(cal_events)", "source_ids": [str(c.cal_id) for c in rows[:200]]}}

    if kind == "ACTIVITY_TREND":
        q = select(WorkActivity).where(WorkActivity.org_id == org, WorkActivity.occurred_on >= d0, WorkActivity.occurred_on <= d1)
        scope = "조직 전체" if user.role == "ADMIN" else "본인 업무"
        if user.role != "ADMIN":
            q = q.where(WorkActivity.performer_user_id == user.user_id)
        if customer_id is not None:
            q = q.where(WorkActivity.customer_id == customer_id)
        rows = list(db.scalars(q))
        if not rows:
            return _empty(kind, "그 기간 업무 활동 기록이 없습니다", {**cond, "범위": scope})
        by = defaultdict(Counter)
        for a in rows:
            by[a.activity_type or "기타"][_month(a.occurred_on)] += 1
        months = sorted({m for v in by.values() for m in v})
        return {"status": "OK", "kind": kind, "chart": {"type": "bar", "title": f"업무 활동 추이({scope}, 월별)", "x": "월", "y": "건수", "unit": "건",
                "series": [{"name": t, "points": [[m, v.get(m, 0)] for m in months]} for t, v in sorted(by.items())][:12],
                "n": len(rows), "conditions": {**cond, "범위": scope}, "source": "업무 활동(work_activities)",
                "source_ids": [str(a.activity_id) for a in rows[:200]]}}

    reps = [r for r in db.scalars(select(ServiceReport).where(ServiceReport.org_id == org)) if r.customer_id in custs
            and (customer_id is None or r.customer_id == customer_id) and (not serial or r.device_id in devs)
            and d0 <= (_d(r.occurred_at) or d0) <= d1]
    if kind == "FAILURES_BY_MODEL":
        if not reps:
            return _empty(kind, "그 기간 서비스리포트가 없습니다", cond)
        allm = {d.device_id: (std.get(d.model_id) or d.model or "모델 미상") for d in db.scalars(select(Device).where(Device.org_id == org))}
        cnt = Counter(allm.get(r.device_id, "장비 미연결") for r in reps)
        top = cnt.most_common(20)
        return {"status": "OK", "kind": kind, "chart": {"type": "bar", "title": "장비 모델별 서비스리포트 건수", "x": "모델", "y": "건수", "unit": "건",
                "series": [{"name": "서비스리포트", "points": [[m, n] for m, n in top]}], "n": len(reps), "conditions": cond,
                "source": "서비스리포트(service_reports)", "source_ids": [str(r.report_id) for r in reps[:200]]}}
    if kind in ("REPORT_OUTCOME", "MONTHLY_REPORTS"):
        if not reps:
            return _empty(kind, "그 기간 서비스리포트가 없습니다", cond)
        if kind == "MONTHLY_REPORTS":
            cnt = Counter(_month(_d(r.occurred_at)) for r in reps if r.occurred_at)
            return {"status": "OK", "kind": kind, "chart": {"type": "bar", "title": "월별 서비스리포트 건수", "x": "월", "y": "건수", "unit": "건",
                    "series": [{"name": "서비스리포트", "points": [[m, cnt[m]] for m in sorted(cnt)]}], "n": len(reps), "conditions": cond,
                    "source": "서비스리포트(service_reports)", "source_ids": [str(r.report_id) for r in reps[:200]]}}
        by_dev = defaultdict(list)
        for r in sorted(reps, key=lambda r: r.occurred_at or datetime.min):
            if r.device_id:
                by_dev[r.device_id].append(_d(r.occurred_at))
        res, unres, recur = Counter(), Counter(), Counter()
        for r in reps:
            m = _month(_d(r.occurred_at))
            (res if RESOLVED.search(r.outcome or "") else unres)[m] += 1
            ds = by_dev.get(r.device_id) or []
            od = _d(r.occurred_at)
            if any(x and od and timedelta(0) < (x - od) <= timedelta(days=30) for x in ds):
                recur[m] += 1
        months = sorted(set(res) | set(unres))
        return {"status": "OK", "kind": kind, "chart": {"type": "bar", "title": "장애 해결·재발 현황(월별)", "x": "월", "y": "건수", "unit": "건",
                "series": [{"name": "결과에 해결 표현", "points": [[m, res.get(m, 0)] for m in months]},
                           {"name": "해결 표현 없음", "points": [[m, unres.get(m, 0)] for m in months]},
                           {"name": "30일 안 같은 장비 재발", "points": [[m, recur.get(m, 0)] for m in months]}],
                "n": len(reps), "conditions": {**cond, "해결 판정": "결과 글에 정상·해결·완료·회복·양호", "재발": "같은 장비 다음 리포트가 30일 안"},
                "source": "서비스리포트(service_reports)", "source_ids": [str(r.report_id) for r in reps[:200]]}}
    # VISITS_BY_CUSTOMER
    evs = [e for e in db.scalars(select(TeamEvent).where(TeamEvent.org_id == org, TeamEvent.active.is_(True), TeamEvent.kind == "VISIT",
                                                         TeamEvent.start_date >= d0, TeamEvent.start_date <= d1))
           if e.customer_id in custs and (customer_id is None or e.customer_id == customer_id)]
    if not evs:
        return _empty(kind, "그 기간 방문 일정이 없습니다", cond)
    cnt = Counter(custs[e.customer_id].canonical_name for e in evs)
    return {"status": "OK", "kind": kind, "chart": {"type": "bar", "title": "거래처별 방문 일정 건수", "x": "거래처", "y": "건수", "unit": "건",
            "series": [{"name": "방문", "points": [[c, n] for c, n in cnt.most_common(20)]}], "n": len(evs), "conditions": cond,
            "source": "팀 일정(team_events, 방문)", "source_ids": [str(e.event_id) for e in evs[:200]]}}
