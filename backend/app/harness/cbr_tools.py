"""A33 §4 — 개인 AI 에이전트의 능동형 서비스리포트 사례 검색 도구(CBR).

기존 CBR 엔진(FailureCase·증상 코드 사전·SQL 집계)을 AI Planner 도구로 노출한다.
- 검색 조건(거래처·장비·모델·증상 코드)은 AI가 결정한다. 증상 코드는 사전 목록에서 AI가 고르며,
  서버 사전 분류(classify_symptom)는 보조 힌트일 뿐이다(정규식이 의도를 확정하지 않음).
- 단계: 동일 거래처·동일 모델·동일 증상 → 다른 거래처·동일 모델·동일 증상 → 동일 모델·다른 증상 →
  관련(유사명) 모델·동일 증상. 상위 단계가 부족할 때만 다음 단계로 넓히고 `scope_expanded` 로 표시한다.
- Top-K 사례(records)와 SQL 전체 집계(stats)를 분리한다. 통계는 반환 사례 수가 아닌 전체 조건 집계다.
- 서비스 완료(방문 기록 존재)와 장애 해결 확인(resolution_status)을 분리하고, 재발 미관찰은 '미확인'으로 둔다.
- 권한 범위 밖 거래처의 사례는 조회·집계하지 않는다. 쓰기 없음.
"""
from __future__ import annotations

import uuid
from datetime import date

from pydantic import BaseModel, Field
from sqlalchemy import func, select

from .. import cbr
from ..models import CaseAction, CaseVisit, Customer, Device, EquipmentModel, FailureCase, ServiceReport

TIERS = (
    ("SAME_CUSTOMER_SAME_MODEL", "동일 거래처·동일 모델·동일 증상"),
    ("OTHER_CUSTOMER_SAME_MODEL", "다른 거래처·동일 모델·동일 증상"),
    ("SAME_MODEL_OTHER_SYMPTOM", "동일 모델·다른 증상(범위 확대)"),
    ("RELATED_MODEL", "관련 모델(동일 모델 아님)·동일 증상(범위 확대)"),
)
TIER_LABEL = dict(TIERS)
RESOLUTION_LABEL = {"RESOLVED": "해결 확인", "PARTIAL": "부분 해결", "UNRESOLVED": "미해결", "UNKNOWN": "해결 여부 미확인"}
RECURRENCE_LABEL = {"RECURRED": "재발 기록 있음", "NO_RECURRENCE_OBSERVED": "관찰 기간 내 재발 기록 없음",
                    "UNKNOWN": "재발 여부 미확인"}


class FailureCaseSearchIn(BaseModel):
    customer_id: uuid.UUID | None = None
    device_id: uuid.UUID | None = None
    model: str | None = Field(default=None, max_length=80)
    symptom_codes: list[str] = Field(default_factory=list, max_length=5)
    symptom_text: str | None = Field(default=None, max_length=200)
    date_from: date | None = None
    date_to: date | None = None
    limit: int = Field(default=5, ge=1, le=10)


def _out(status, ctx, **kw):
    from .tools import _out as base
    return base(status, ctx, **kw)


def _target_identities(ctx, a: FailureCaseSearchIn):
    """(대상 장비, 모델 identity 집합, 거래처). 모델은 승인 Master·검증 별칭으로만 동일 판정."""
    from .tools import model_identity, model_index

    index = model_index(ctx)
    dev = None
    if a.device_id:
        dev = ctx.db.get(Device, a.device_id)
        if dev is None or dev.org_id != ctx.user.org_id:
            return None, None, "EMPTY"
        if dev.customer_id not in ctx.allowed:
            return None, None, "DENIED"
        ident = model_identity(dev.model, index, dev.model_id)
        return dev, ({ident} if ident else set()), index
    if a.model:
        ident = model_identity(a.model, index)
        return None, ({ident} if ident else set()), index
    return None, set(), index


def _related_identities(ctx, idents, index):
    """유사명 모델(예: AU480 ↔ AU4800). 동일 모델로 합치지 않고 별도 단계로만 사용."""
    from .tools import model_identity

    by_id = index[0]
    names = [by_id[i[1]].standard_name for i in idents if i and i[0] == "id" and i[1] in by_id]
    names += [i[1] for i in idents if i and i[0] == "exact"]
    out = set()
    for n in names:
        r = cbr.resolve_equipment_model(ctx.db, ctx.user.org_id, n)
        for sim in r.get("excluded_similar") or []:
            ident = model_identity(sim, index)
            if ident and ident not in idents:
                out.add(ident)
    return out


def _cases_for(ctx, idents, index, *, codes, include_codes=True, customer=None, exclude_customer=None, a=None):
    """권한 범위의 승인 사례 중 모델 identity 일치(장비 연결 당시 모델, 폐기·교체 장비 포함)."""
    from .tools import model_identity

    q = (select(FailureCase, Device).join(Device, Device.device_id == FailureCase.device_id)
         .where(FailureCase.org_id == ctx.user.org_id, FailureCase.customer_id.in_(ctx.allowed),
                FailureCase.verification_status == "APPROVED"))
    if codes:
        q = q.where(FailureCase.symptom_code.in_(codes) if include_codes else FailureCase.symptom_code.not_in(codes))
    if customer:
        q = q.where(FailureCase.customer_id == customer)
    if exclude_customer:
        q = q.where(FailureCase.customer_id != exclude_customer)
    if a and a.date_from:
        q = q.where(FailureCase.occurred_at >= a.date_from)
    if a and a.date_to:
        q = q.where(FailureCase.occurred_at <= a.date_to)
    rows = ctx.db.execute(q.order_by(FailureCase.occurred_at.desc(), FailureCase.case_no.desc())).all()
    return [c for c, d in rows if model_identity(d.model, index, d.model_id) in idents]


def _stats(cases):
    """전체 조건 SQL 결과(반환 Top-K 아님) 기반 집계."""
    res = {k: 0 for k in RESOLUTION_LABEL}
    rec = {k: 0 for k in RECURRENCE_LABEL}
    for c in cases:
        res[c.resolution_status if c.resolution_status in res else "UNKNOWN"] += 1
        rec[c.recurrence_status if c.recurrence_status in rec else "UNKNOWN"] += 1
    confirmed = res["RESOLVED"] + res["PARTIAL"] + res["UNRESOLVED"]
    return {"total_cases": len(cases), "customers": len({c.customer_id for c in cases}),
            "devices": len({c.device_id for c in cases}), "resolution": res,
            "resolution_confirmed": confirmed, "recurrence": rec,
            "note": "전체 조건 집계. 해결률 분모는 해결 여부가 기록된 사례만(미확인 제외)."}


def _case_record(ctx, c: FailureCase, tier: str, rank: int) -> dict:
    visits = list(ctx.db.scalars(select(CaseVisit).where(CaseVisit.failure_case_id == c.failure_case_id).order_by(CaseVisit.visit_seq)))
    reports = {r.report_id: r for r in ctx.db.scalars(select(ServiceReport).where(ServiceReport.report_id.in_([v.report_id for v in visits])))} if visits else {}
    acts = list(ctx.db.scalars(select(CaseAction).where(CaseAction.failure_case_id == c.failure_case_id).order_by(CaseAction.seq)))
    cust = ctx.db.get(Customer, c.customer_id)
    dev = ctx.db.get(Device, c.device_id)
    last = reports.get(visits[-1].report_id) if visits else None
    parts = []
    for r in reports.values():
        parts += cbr.parts_of(r.action)
    visit_rows = []
    for v in visits:
        r = reports.get(v.report_id)
        visit_rows.append({"report_id": str(v.report_id), "report_code": f"SR-{r.report_no:04d}" if r else None,
                           "visit_date": v.visit_date.isoformat(), "visit_type": v.visit_type,
                           "technician": r.technician if r else None, "action": r.action if r else None,
                           "outcome": v.outcome_raw, "follow_up": v.follow_up,
                           "source_document_id": str(r.source_document_id) if r and r.source_document_id else None,
                           "source_page": r.source_page if r else None, "source_row": r.source_row if r else None})
    return {
        "rank": rank, "tier": tier, "tier_label": TIER_LABEL[tier],
        "failure_case_id": str(c.failure_case_id), "case_no": c.case_no,
        "report_id": str(last.report_id) if last else None,
        "report_code": f"SR-{last.report_no:04d}" if last else None,
        "report_ids": [x["report_id"] for x in visit_rows],
        "occurred_at": c.occurred_at.isoformat(), "customer_id": str(c.customer_id),
        "customer_name": cust.canonical_name if cust else None,
        "device_id": str(c.device_id), "model": c.model, "manufacturer": c.manufacturer, "serial_no": c.serial_no,
        "device_status": dev.status if dev else None,
        "symptom": c.symptom_raw, "symptom_code": c.symptom_code,
        "confirmed_cause": c.confirmed_cause or "미확인", "suspected_cause": c.suspected_cause or "미확인",
        "actions": [cbr.ACTION_LABEL.get(x.action_type, x.action_type) + ("" if x.action_type != "OTHER" else f"({x.action_raw})") for x in acts],
        "replaced_parts": sorted(set(parts)) or ["미확인"],
        "service_completed": bool(visits),
        "resolution_status": c.resolution_status, "resolution_label": RESOLUTION_LABEL.get(c.resolution_status, "해결 여부 미확인"),
        "recurrence_status": c.recurrence_status, "recurrence_label": RECURRENCE_LABEL.get(c.recurrence_status, "재발 여부 미확인"),
        "visits": visit_rows, "visit_count": len(visit_rows),
        "review_status": "APPROVED", "evidence_class": "CONFIRMED_SERVICE_REPORT",
    }


def search_failure_cases(ctx, a: FailureCaseSearchIn):
    if a.customer_id and a.customer_id not in ctx.allowed:
        return _out("DENIED", ctx, scope={"customer_id": str(a.customer_id)})
    dev, idents, index = _target_identities(ctx, a)
    if idents is None:
        return _out(index, ctx, scope={"device_id": str(a.device_id)})
    if not idents:
        return _out("NEEDS_INPUT", ctx, error="model_required",
                    detail="장비 ID 또는 승인된 모델명이 필요합니다(유사 모델명은 같은 모델로 판단하지 않음).",
                    scope={"model": a.model})
    valid = {s.code for s in cbr.symptom_dict(ctx.db, ctx.user.org_id)}
    codes = [c for c in a.symptom_codes if c in valid]
    hinted = [c for c in cbr.classify_symptom(ctx.db, ctx.user.org_id, a.symptom_text) if c not in codes]
    codes += hinted
    customer = a.customer_id or (dev.customer_id if dev else None)

    picked: list[tuple[str, FailureCase]] = []
    seen = set()
    tier_counts = {}
    tier_pools = []
    if customer:
        tier_pools.append(("SAME_CUSTOMER_SAME_MODEL", _cases_for(ctx, idents, index, codes=codes, customer=customer, a=a)))
    tier_pools.append(("OTHER_CUSTOMER_SAME_MODEL", _cases_for(ctx, idents, index, codes=codes, exclude_customer=customer, a=a)))
    if codes:
        tier_pools.append(("SAME_MODEL_OTHER_SYMPTOM", _cases_for(ctx, idents, index, codes=codes, include_codes=False, a=a)))
        related = _related_identities(ctx, idents, index)
        if related:
            tier_pools.append(("RELATED_MODEL", _cases_for(ctx, related, index, codes=codes, a=a)))
    expanded = []
    for tier, pool in tier_pools:
        tier_counts[tier] = len(pool)
        if tier in ("SAME_MODEL_OTHER_SYMPTOM", "RELATED_MODEL"):
            if len(picked) >= a.limit:
                continue
            if pool:
                expanded.append(tier)
        for c in pool:
            if len(picked) >= a.limit:
                break
            if c.failure_case_id not in seen:
                seen.add(c.failure_case_id)
                picked.append((tier, c))
    same_model = [c for t, p in tier_pools if t in ("SAME_CUSTOMER_SAME_MODEL", "OTHER_CUSTOMER_SAME_MODEL") for c in p]
    records = [_case_record(ctx, c, t, i + 1) for i, (t, c) in enumerate(picked)]
    by_id = index[0]
    model_names = sorted({by_id[i[1]].standard_name if i[0] == "id" and i[1] in by_id else str(i[1]) for i in idents})
    return _out("OK" if records else "EMPTY", ctx, records=records, total=len(records),
                source_ids=sorted({rid for r in records for rid in r["report_ids"]}),
                stats={"same_model_same_symptom": _stats({c.failure_case_id: c for c in same_model}.values()),
                       "tier_counts": tier_counts},
                scope={"customer_id": str(customer) if customer else None, "device_id": str(dev.device_id) if dev else None,
                       "models": model_names, "symptom_codes": codes, "symptom_codes_from_text": hinted,
                       "limit": a.limit, "approved_only": True, "scope_expanded": expanded,
                       "excluded": "직원 직접 등록·검수 대기 자료는 확정 사례에서 제외(참고 검색 경로는 별도)",
                       "label": " · ".join(model_names) + (f" · 증상 {','.join(codes)}" if codes else " · 증상 미지정")},
                notice=("반환 사례는 상위 일부이며 전체 통계는 stats 의 SQL 집계를 사용한다. "
                        "과거 조치가 현재 장애의 확정 원인·해결책이라는 근거는 아니다. 기록에 없는 항목은 '미확인'."))


SYMPTOM_HELP = "증상 코드는 사전에서 고른다: LEAK=누수·물샘·액체 누출 등"


# ---------- C04: 사례 순번 영속(case_state) + 단건 서비스리포트 조회
class ServiceReportGetIn(BaseModel):
    report_id: uuid.UUID


def get_service_report(ctx, a: ServiceReportGetIn):
    """실제 report_id 단건. 매 호출마다 조직·거래처 권한과 승인(trusted) 여부를 서버가 다시 확인한다."""
    from ..direct_records import trusted
    from ..models import Document

    r = ctx.db.scalar(select(ServiceReport).where(ServiceReport.report_id == a.report_id, ServiceReport.org_id == ctx.user.org_id))
    if r is None:
        return _out("EMPTY", ctx, scope={"report_id": str(a.report_id)})
    if r.customer_id not in ctx.allowed:
        return _out("DENIED", ctx, scope={"report_id": str(a.report_id)})
    approved = ctx.db.scalar(select(func.count()).select_from(ServiceReport).where(ServiceReport.report_id == r.report_id, trusted(ServiceReport))) == 1
    c = ctx.db.get(Customer, r.customer_id)
    d = ctx.db.get(Device, r.device_id) if r.device_id else None
    doc = ctx.db.get(Document, r.source_document_id) if r.source_document_id else None
    rec = {"report_id": str(r.report_id), "report_code": f"SR-{r.report_no:04d}", "occurred_at": r.occurred_at.isoformat(),
           "customer_id": str(r.customer_id), "customer_name": c.canonical_name if c else None,
           "device_id": str(r.device_id) if r.device_id else None, "model": d.model if d else None,
           "serial_no": d.serial_no if d else None, "device_status": d.status if d else None,
           "technician": r.technician or "미확인", "symptom": r.symptom or "미확인",
           "suspected_cause": r.suspected_cause or "미확인", "confirmed_cause": r.confirmed_cause or "미확인",
           "action": r.action or "미확인", "replaced_parts": cbr.parts_of(r.action) or ["미확인"],
           "outcome": r.outcome or "미확인", "outcome_verification": r.outcome_verification,
           "follow_up": r.follow_up or "미확인",
           "source": {"type": "DOCUMENT" if doc else ("CHAT" if r.source_session_id else "NONE"),
                      "document_id": str(doc.document_id) if doc else None, "filename": doc.filename if doc else None,
                      "page": r.source_page, "sheet": r.source_sheet, "row": r.source_row,
                      "registered": bool(doc), "note": None if doc else "원본 파일 미등록 — DB 기록만 표시"},
           "review_status": "APPROVED" if approved else "PENDING_REVIEW"}
    return _out("OK", ctx, records=[rec], total=1, source_ids=[rec["report_id"]],
                scope={"report_id": rec["report_id"], "approved_only": approved})


def remember_cases(sess, run_id, results) -> None:
    """마지막 사례 검색 결과의 순번·ID만 세션에 영속(본문은 저장하지 않고 매번 DB에서 다시 조회)."""
    hits = [r for r in results or [] if r.get("tool") == "search_failure_cases" and (r.get("result") or {}).get("records")]
    if not hits:
        return
    res = hits[-1]["result"]
    items = [{"rank": x["rank"], "report_id": x["report_id"], "report_code": x.get("report_code"),
              "failure_case_id": x["failure_case_id"], "customer_id": x["customer_id"], "device_id": x["device_id"],
              "tier": x["tier"]} for x in res["records"]]
    sess.context = {**(sess.context or {}), "case_state": {"run_id": str(run_id), "items": items,
                    "scope": {k: res.get("scope", {}).get(k) for k in ("customer_id", "device_id", "models", "symptom_codes", "scope_expanded")}}}


def case_state(db, user, sess, allowed) -> dict:
    """현재 권한으로 다시 걸러 모델에 제공. 권한 밖 사례는 순번째로 숨기고 숨긴 사실만 알린다."""
    st = (sess.context or {}).get("case_state") or {}
    names = {str(i) for i in allowed}
    items = [x for x in st.get("items") or [] if x.get("customer_id") in names]
    hidden = len(st.get("items") or []) - len(items)
    return {"items": items, "scope": st.get("scope"), "hidden_by_scope": hidden,
            "note": "직전 사례 목록(rank=사용자가 말한 'n번째'). 상세는 get_service_report(report_id)로 최신 DB에서 다시 조회."} if st else {}
