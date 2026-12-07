"""A33 §6.2 / C16 — 방문 전 자료 준비(읽기 전용).

방문 예정 거래처에 대해 실제 DB를 조회해 장비·최근 서비스리포트·QC/Cal 최근 기록·직원 기록 특이사항·
본인 미완료 업무·해결 확인 안 된 과거 장애·다른 거래처 동일 모델 사례를 모은다.
- 조회하지 못한 섹션은 준비됨으로 표시하지 않는다(section status).
- 체크리스트는 조회된 사실에서만 만든다(추측·임상 판단 없음). 방문 소요·이동 시간은 미확인.
- 권한 범위 밖 거래처·사례는 다루지 않는다. 쓰기 없음.
"""
from __future__ import annotations

import uuid
import datetime as _dt
from datetime import date, timedelta

from pydantic import BaseModel
from sqlalchemy import or_, select

from ..direct_records import trusted
from ..models import CalEvent, Customer, CustomerNote, Device, FailureCase, PracticalTask, QcResult, ServiceReport

QC_STALE_DAYS = 90


def _terminal():
    from .practical import TERMINAL
    return TERMINAL


def prepare(ctx, customer_id: uuid.UUID, day: date) -> dict:
    db, user = ctx.db, ctx.user
    if customer_id not in ctx.allowed:
        return {"customer_id": str(customer_id), "status": "DENIED"}
    cust = db.get(Customer, customer_id)
    if not cust or cust.org_id != user.org_id:
        return {"customer_id": str(customer_id), "status": "EMPTY"}
    sections: dict[str, str] = {}
    devices = list(db.scalars(select(Device).where(Device.org_id == user.org_id, Device.customer_id == customer_id,
                                                   Device.status == "ACTIVE").order_by(Device.model, Device.serial_no)))
    sections["devices"] = "OK" if devices else "EMPTY"
    reports = list(db.scalars(select(ServiceReport).where(trusted(ServiceReport), ServiceReport.org_id == user.org_id,
        ServiceReport.customer_id == customer_id, ServiceReport.occurred_at <= day)
        .order_by(ServiceReport.occurred_at.desc(), ServiceReport.report_no.desc()).limit(3)))
    sections["service_reports"] = "OK" if reports else "EMPTY"
    qc_cal = []
    for d in devices:
        qc = db.scalar(select(QcResult.measured_at).where(trusted(QcResult), QcResult.org_id == user.org_id,
                       QcResult.device_id == d.device_id, QcResult.measured_at <= day).order_by(QcResult.measured_at.desc()).limit(1))
        cal = db.scalar(select(CalEvent.performed_at).where(trusted(CalEvent), CalEvent.org_id == user.org_id,
                        CalEvent.device_id == d.device_id, CalEvent.performed_at <= day).order_by(CalEvent.performed_at.desc()).limit(1))
        qc_cal.append({"device_id": str(d.device_id), "model": d.model, "serial_no": d.serial_no,
                       "last_qc": qc.isoformat() if qc else None, "last_cal": cal.isoformat() if cal else None})
    sections["qc_cal"] = "OK" if devices else "EMPTY"
    from .. import practice as _pr   # REC-01: 공유(승인·기존) + 본인 제안만 — 남의 승인 대기·Hermes 검수 대기 메모 비노출
    notes = list(db.scalars(select(CustomerNote).where(CustomerNote.org_id == user.org_id, CustomerNote.customer_id == customer_id,
                                                       _pr.visible_notes_clause(user)).order_by(CustomerNote.created_at.desc()).limit(3)))
    sections["notes"] = "OK" if notes else "EMPTY"
    tasks = list(db.scalars(select(PracticalTask).where(PracticalTask.org_id == user.org_id, PracticalTask.assignee_id == user.user_id,
        PracticalTask.customer_id == customer_id, PracticalTask.status.not_in(tuple(_terminal())))
        .order_by(PracticalTask.due_date.nulls_last(), PracticalTask.created_at)))
    sections["open_tasks"] = "OK" if tasks else "EMPTY"
    open_cases = list(db.scalars(select(FailureCase).where(FailureCase.org_id == user.org_id, FailureCase.customer_id == customer_id,
        FailureCase.verification_status == "APPROVED", FailureCase.resolution_status != "RESOLVED")
        .order_by(FailureCase.occurred_at.desc()).limit(5)))
    sections["unresolved_cases"] = "OK" if open_cases else "EMPTY"
    # 다른 거래처 동일 모델 사례: 기존 CBR 도구 재사용(모델 동일 판정·권한·승인 사례만)
    from . import cbr_tools
    similar, seen_models = [], set()
    for d in devices:
        if d.model in seen_models:
            continue
        seen_models.add(d.model)
        r = cbr_tools.search_failure_cases(ctx, cbr_tools.FailureCaseSearchIn(device_id=d.device_id, limit=3))
        similar += [{"failure_case_id": x["failure_case_id"], "report_id": x["report_id"], "report_code": x["report_code"],
                     "customer_name": x["customer_name"], "model": x["model"], "occurred_at": x["occurred_at"],
                     "symptom": x["symptom"], "actions": x["actions"], "resolution_label": x["resolution_label"]}
                    for x in r.get("records") or [] if x["tier"] == "OTHER_CUSTOMER_SAME_MODEL"]
    sections["similar_cases"] = "OK" if similar else "EMPTY"

    checklist = []
    for c in open_cases:
        checklist.append(f"이전 장애 확인: {c.occurred_at.isoformat()} {c.model} '{(c.symptom_raw or '증상 미기재')[:40]}' — 해결 확인 기록 없음")
    for x in qc_cal:
        if not x["last_qc"] or (day - date.fromisoformat(x["last_qc"])).days > QC_STALE_DAYS:
            checklist.append(f"{x['model']} {x['serial_no']}: 최근 {QC_STALE_DAYS}일 내 QC 기록 없음 — 현장 확인")
    for t in tasks:
        due = f" (기한 {t.due_date.isoformat()}{' 지남' if t.due_date < day else ''})" if t.due_date else ""
        checklist.append(f"미완료 업무: {t.title}{due}")
    if notes:
        checklist.append("직원 기록 특이사항 확인(승인 전 참고 자료)")
    checklist.append("방문 소요·이동 시간은 미확인 — 일정 여유 확인")
    return {
        "customer_id": str(customer_id), "customer_name": cust.canonical_name, "date": day.isoformat(), "status": "OK",
        "sections": sections,
        "devices": [{"device_id": str(d.device_id), "model": d.model, "serial_no": d.serial_no} for d in devices],
        "service_reports": [{"report_id": str(r.report_id), "report_code": f"SR-{r.report_no:04d}", "occurred_at": r.occurred_at.isoformat(),
                             "symptom": r.symptom, "action": r.action, "outcome": r.outcome} for r in reports],
        "qc_cal": qc_cal,
        "notes": [{"note_id": str(n.note_id), "content": n.content, "provenance": "STAFF_REPORTED_NOT_APPROVED"} for n in notes],
        "open_tasks": [{"task_id": str(t.task_id), "title": t.title, "status": t.status,
                        "due_date": t.due_date.isoformat() if t.due_date else None} for t in tasks],
        "unresolved_cases": [{"failure_case_id": str(c.failure_case_id), "occurred_at": c.occurred_at.isoformat(), "model": c.model,
                              "symptom": c.symptom_raw, "resolution_status": c.resolution_status} for c in open_cases],
        "similar_cases": similar,
        "checklist": checklist,
    }


class PrepareVisitIn(BaseModel):
    customer_id: uuid.UUID | None = None
    event_id: uuid.UUID | None = None
    day: _dt.date | None = None


def prepare_visit_tool(ctx, a: PrepareVisitIn):
    """본인 방문 일정(또는 지정 거래처)의 방문 전 자료. day 미지정 시 내일(KST)."""
    from . import practical
    from .tools import _out

    day = a.day or (practical.today() + timedelta(days=1))
    targets: list[tuple[uuid.UUID, str | None]] = []
    if a.customer_id:
        targets.append((a.customer_id, None))
    else:
        events = practical.own_events(ctx.db, ctx.user, day, day)
        for e in events:
            if e.kind == "VISIT" and e.customer_id and (not a.event_id or e.event_id == a.event_id):
                targets.append((e.customer_id, str(e.event_id)))
    if not targets:
        return _out("EMPTY", ctx, records=[], total=0, scope={"date": day.isoformat(), "label": f"{day.isoformat()} 본인 방문 일정 없음"})
    recs = []
    for cid, eid in dict.fromkeys(targets):
        p = prepare(ctx, cid, day)
        if p["status"] == "DENIED":
            return _out("DENIED", ctx, scope={"customer_id": str(cid)})
        recs.append({**p, "event_id": eid})
    return _out("OK", ctx, records=recs, total=len(recs),
                source_ids=sorted({r["report_id"] for p in recs for r in p.get("service_reports", [])}),
                scope={"date": day.isoformat(), "label": f"{day.isoformat()} 방문 {len(recs)}곳 준비", "approved_only": True},
                notice="실제 조회한 섹션만 준비됨(sections). 체크리스트는 조회 사실 기반이며 현장 판단을 대신하지 않는다.")
