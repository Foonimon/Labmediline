"""2단계: 승인 정본 SQL 조회. 승인되지 않은 후보는 이 API 에 절대 노출되지 않는다.
모든 조회는 조직 + 직원 거래처 범위 필터 후 파라미터 SQL 로 수행한다.
"""
import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..direct_records import trusted
from ..db import get_db
from .. import practice as _pr
from ..models import (
    CalEvent,
    Customer,
    CustomerAlias,
    Device,
    Document,
    Outbox,
    QcResult,
    RecordCandidate,
    SalesLine,
    ServiceReport,
    User,
    ValidationCase,
)
from ..security import allowed_customer_ids, current_user
from .common import Paging, err, jsonable, parse_uuid, row
from .imports import reconcile

router = APIRouter(tags=["records"])


def _report_dict(db: Session, r: ServiceReport) -> dict:
    c = db.get(Customer, r.customer_id)
    d = db.get(Device, r.device_id) if r.device_id else None
    out = row(r, "report_id", "report_no", "customer_id", "device_id", "occurred_at", "symptom", "suspected_cause", "confirmed_cause", "action",
              "outcome", "outcome_verification", "technician", "follow_up", "revision", "source_type", "source_document_id", "source_session_id",
              "source_sheet", "source_row", "source_page", "candidate_id", "approved_at")
    out |= {"code": f"SR-{r.report_no:04d}", "customer_name": c.canonical_name, "customer_region": c.region,
            "device_model": d.model if d else None, "serial_no": d.serial_no if d else None}
    return out


def _check_customer(db, user, customer_id) -> Customer:
    c = db.get(Customer, customer_id)
    if not c or c.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "거래처 없음")
    if c.customer_id not in allowed_customer_ids(db, user):
        audit(db, org_id=user.org_id, actor_id=user.user_id, action="records.customer", target_type="customer", target_id=c.customer_id, status="DENIED")
        db.commit()
        raise err(403, "DENIED", "접근 권한이 없는 거래처입니다")
    return c


@router.get("/api/dashboard/summary")
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    allowed = allowed_customer_ids(db, user)
    rec = reconcile(db, user.org_id)
    approved = db.scalar(select(func.count()).select_from(ServiceReport).where(trusted(ServiceReport), ServiceReport.org_id == user.org_id, ServiceReport.customer_id.in_(allowed)))
    pending = db.scalar(select(func.count()).select_from(RecordCandidate).where(RecordCandidate.org_id == user.org_id, RecordCandidate.status.in_(["VERIFIED", "NEEDS_INPUT", "FAILED", "VALIDATING"])))
    recent = db.scalars(select(ServiceReport).where(trusted(ServiceReport), ServiceReport.org_id == user.org_id, ServiceReport.customer_id.in_(allowed))
                        .order_by(ServiceReport.approved_at.desc()).limit(8)).all()
    review_queue = []
    if user.role == "ADMIN":
        for c in db.scalars(select(RecordCandidate).where(RecordCandidate.org_id == user.org_id, RecordCandidate.status.in_(["VERIFIED", "NEEDS_INPUT", "FAILED"]))
                            .order_by(RecordCandidate.created_at.desc()).limit(8)):
            cust = db.get(Customer, c.customer_id) if c.customer_id else None
            doc = db.get(Document, c.document_id) if c.document_id else None
            review_queue.append({"candidate_id": str(c.candidate_id), "status": c.status, "source_type": c.source_type,
                                 "customer_name": cust.canonical_name if cust else None, "filename": doc.filename if doc else None})
    notices = []
    for o in db.scalars(select(Outbox).where(Outbox.org_id == user.org_id).order_by(Outbox.created_at.desc()).limit(6)):
        if o.payload.get("customer_id") and parse_uuid(o.payload["customer_id"]) in allowed:
            notices.append({"event_type": o.event_type, "summary": o.payload.get("summary"), "created_at": o.created_at.isoformat(), "report_id": o.payload.get("report_id")})
    return {"cards": {"registered": rec["registered"], "approved": approved, "pending_review": pending,
                      "failed": rec["status_counts"]["FAILED"] + db.scalar(select(func.count()).select_from(RecordCandidate).where(
                          RecordCandidate.org_id == user.org_id, RecordCandidate.status.in_(["NEEDS_INPUT", "FAILED"])))},
            "reconciliation": rec if user.role == "ADMIN" else None,
            "recent_reports": [_report_dict(db, r) for r in recent], "review_queue": review_queue, "notices": notices,
            "validation_cases": db.scalar(select(func.count()).select_from(ValidationCase).where(ValidationCase.org_id == user.org_id)) if user.role == "ADMIN" else None}


@router.get("/api/customers")
def customers(q: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """거래처 목록 — 집계는 묶음 SQL 3회(거래처 수와 무관). 화면은 검색어로 즉시 좁힌다."""
    allowed = allowed_customer_ids(db, user)
    base = select(Customer).where(Customer.org_id == user.org_id, Customer.customer_id.in_(allowed))
    if q:
        sub = select(CustomerAlias.customer_id).where(CustomerAlias.alias.ilike(f"%{q}%"))
        base = base.where(or_(Customer.canonical_name.ilike(f"%{q}%"), Customer.region.ilike(f"%{q}%"), Customer.customer_id.in_(sub)))
    custs = db.scalars(base.order_by(Customer.canonical_name, Customer.region)).all()
    ids = [c.customer_id for c in custs]
    aliases: dict = {}
    for cid, a in db.execute(select(CustomerAlias.customer_id, CustomerAlias.alias).where(CustomerAlias.customer_id.in_(ids))):
        aliases.setdefault(cid, []).append(a)
    n_dev = dict(db.execute(select(Device.customer_id, func.count()).where(Device.customer_id.in_(ids)).group_by(Device.customer_id)).all())
    rep = {cid: (n, last) for cid, n, last in db.execute(select(ServiceReport.customer_id, func.count(), func.max(ServiceReport.occurred_at))
                                                         .where(trusted(ServiceReport), ServiceReport.customer_id.in_(ids)).group_by(ServiceReport.customer_id))}
    items = [row(c, "customer_id", "canonical_name", "region") | {"aliases": aliases.get(c.customer_id, []), "device_count": n_dev.get(c.customer_id, 0),
                                                                  "report_count": rep.get(c.customer_id, (0, None))[0],
                                                                  "last_visit": rep[c.customer_id][1].isoformat() if c.customer_id in rep and rep[c.customer_id][1] else None}
             for c in custs]
    return {"items": items, "total_count": len(items), "status": "OK" if items else "EMPTY"}


@router.get("/api/customers/{customer_id}")
def customer_detail(customer_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = _check_customer(db, user, parse_uuid(customer_id))
    devices = db.scalars(select(Device).where(Device.customer_id == c.customer_id).order_by(Device.model, Device.serial_no)).all()
    reports = db.scalars(select(ServiceReport).where(trusted(ServiceReport), ServiceReport.customer_id == c.customer_id).order_by(ServiceReport.occurred_at.desc())).all()
    aliases = list(db.scalars(select(CustomerAlias.alias).where(CustomerAlias.customer_id == c.customer_id)))
    from ..device_check import check as _dcheck, expected_map

    emap = expected_map(db, user.org_id)
    devs = []
    for d in devices:
        devs.append(row(d, "device_id", "model", "serial_no", "installed_at", "status") | {"source_check": _dcheck(d, emap),
                                                                                         "category": (d.attributes or {}).get("category"),
            "qc_count": db.scalar(select(func.count()).select_from(QcResult).where(trusted(QcResult), QcResult.device_id == d.device_id)),
            "cal_count": db.scalar(select(func.count()).select_from(CalEvent).where(trusted(CalEvent), CalEvent.device_id == d.device_id))})
    from ..models import CustomerNote

    notes = [{"note_id": str(n.note_id), "content": n.content, "created_at": n.created_at.isoformat(), "author": (db.get(User, n.created_by).name if n.created_by else ""),
              "mine": n.created_by == user.user_id, "status": n.status, "status_label": _pr.note_label(n)}
             for n in db.scalars(select(CustomerNote).where(CustomerNote.customer_id == c.customer_id, _pr.visible_notes_clause(user)).order_by(CustomerNote.created_at.desc()))]
    from ..assignment import location as _loc
    loc = _loc(c)
    return {"customer": row(c, "customer_id", "canonical_name", "region") | {"aliases": aliases, "location": {"lat": loc[0], "lng": loc[1]} if loc else None},
            "devices": devs,
            "timeline": [_report_dict(db, r) for r in reports], "notes": notes}


class LocationIn(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


@router.put("/api/customers/{customer_id}/location")
def set_customer_location(customer_id: str, body: LocationIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """거래처 위치(지도에서 확인한 위도·경도) — 엔지니어 배정 추천 거리 계산용. 전 직원 거래처 수정 허용(Owner 12-13), 이력은 감사 기록."""
    from ..assignment import set_location
    c = _check_customer(db, user, parse_uuid(customer_id))
    loc = set_location(db, user, c, body.lat, body.lng)
    db.commit()
    return {"customer_id": str(c.customer_id), "location": {"lat": loc["lat"], "lng": loc["lng"]}}


@router.get("/api/customers/{customer_id}/nearby-same-model")
def nearby_same_model(customer_id: str, model: str | None = Query(None, max_length=100), k: int = Query(5, ge=1, le=20),
                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    """같은 모델 장비를 쓰는 가까운 거래처(v2.3 R-MAP-01 유지분) — 직선거리 추정, 권한 범위 안."""
    from .. import assignment as asg
    from ..security import allowed_customer_ids
    try:
        return asg.nearby_same_model(db, user.org_id, allowed_customer_ids(db, user), parse_uuid(customer_id), model, k)
    except asg.AssignError as e:
        raise HTTPException(404, str(e))


class NoteIn(BaseModel):
    content: str = Field(min_length=1, max_length=1000)


@router.post("/api/customers/{customer_id}/notes")
def add_note(customer_id: str, body: NoteIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from ..models import CustomerNote

    c = _check_customer(db, user, parse_uuid(customer_id))
    n = CustomerNote(org_id=user.org_id, customer_id=c.customer_id, content=body.content.strip(), created_by=user.user_id)
    db.add(n)
    db.flush()
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="customer_note.create", target_type="customer", target_id=c.customer_id)
    db.commit()
    return {"note_id": str(n.note_id)}


@router.delete("/api/customers/{customer_id}/notes/{note_id}")
def del_note(customer_id: str, note_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from ..models import CustomerNote

    c = _check_customer(db, user, parse_uuid(customer_id))
    n = db.get(CustomerNote, parse_uuid(note_id))
    if not n or n.customer_id != c.customer_id:
        raise HTTPException(404, "NOT_FOUND")
    if n.created_by != user.user_id and user.role != "ADMIN":
        raise HTTPException(403, "작성자 또는 관리자만 삭제할 수 있습니다")
    n.active = False  # 이력 보존(비활성화)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="customer_note.deactivate", target_type="customer", target_id=c.customer_id)
    db.commit()
    return {"ok": True}


@router.get("/api/devices")
def devices(customer_id: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    allowed = allowed_customer_ids(db, user)
    base = select(Device, Customer).join(Customer, Customer.customer_id == Device.customer_id).where(Device.org_id == user.org_id, Device.customer_id.in_(allowed))
    if customer_id:
        base = base.where(Device.customer_id == parse_uuid(customer_id))
    items = [row(d, "device_id", "model", "serial_no", "customer_id") | {"customer_name": c.canonical_name, "customer_region": c.region}
             for d, c in db.execute(base.order_by(Customer.canonical_name, Device.model, Device.serial_no))]
    return {"items": items, "total_count": len(items)}


# ------------------------------------------------------------------ A33 §15 검색형 선택(서버 검색·개수 제한)
@router.get("/api/lookup/customers")
def lookup_customers(q: str = "", limit: int = Query(20, ge=1, le=50), user: User = Depends(current_user), db: Session = Depends(get_db)):
    """거래처명·별칭·지역 부분 검색. 권한 범위만, 최대 limit 건(전체 목록을 내려보내지 않음)."""
    allowed = allowed_customer_ids(db, user)
    base = select(Customer).where(Customer.org_id == user.org_id, Customer.customer_id.in_(allowed))
    q = q.strip()
    if q:
        sub = select(CustomerAlias.customer_id).where(CustomerAlias.org_id == user.org_id, CustomerAlias.alias.ilike(f"%{q}%"))
        base = base.where(or_(Customer.canonical_name.ilike(f"%{q}%"), Customer.region.ilike(f"%{q}%"), Customer.customer_id.in_(sub)))
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    custs = db.scalars(base.order_by(Customer.canonical_name.ilike(f"{q}%").desc(), Customer.canonical_name, Customer.region).limit(limit)).all()
    ids = [c.customer_id for c in custs]
    n_dev = dict(db.execute(select(Device.customer_id, func.count()).where(Device.customer_id.in_(ids), Device.status == "ACTIVE").group_by(Device.customer_id)).all()) if ids else {}
    same = {}
    for c in custs:
        same[c.canonical_name] = same.get(c.canonical_name, 0) + 1
    items = [{"customer_id": str(c.customer_id), "canonical_name": c.canonical_name, "region": c.region,
              "device_count": n_dev.get(c.customer_id, 0), "same_name": same[c.canonical_name] > 1} for c in custs]
    return {"items": items, "total_count": total, "truncated": total > len(items)}


@router.get("/api/lookup/staff")
def lookup_staff(q: str = "", limit: int = Query(20, ge=1, le=50), user: User = Depends(current_user), db: Session = Depends(get_db)):
    """REC-08: 공동 수행자 선택용 동료 검색 — 같은 회사 활성 직원의 이름·부서만(이메일·역할·권한 정보 없음)."""
    base = select(User).where(User.org_id == user.org_id, User.active.is_(True), User.role != "SUPERVISOR")   # 고객사 관리자는 동료 아님
    if q.strip():
        base = base.where(User.name.ilike(f"%{q.strip()}%"))
    rows = db.scalars(base.order_by(User.name).limit(limit)).all()
    return {"items": [{"user_id": str(u.user_id), "name": u.name, "department": u.department or None} for u in rows]}


@router.get("/api/lookup/devices")
def lookup_devices(q: str = "", customer_id: str | None = None, include_inactive: bool = False, limit: int = Query(20, ge=1, le=50),
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    """제조사·모델·장비 종류·S/N 부분 검색. 선택 거래처 장비 우선, 과거(폐기·교체) 장비는 요청 시 상태와 함께."""
    allowed = allowed_customer_ids(db, user)
    base = (select(Device, Customer).join(Customer, Customer.customer_id == Device.customer_id)
            .where(Device.org_id == user.org_id, Device.customer_id.in_(allowed)))
    if not include_inactive:
        base = base.where(Device.status == "ACTIVE")
    cid = parse_uuid(customer_id) if customer_id else None
    q = q.strip()
    if q:
        like = f"%{q}%"
        base = base.where(or_(Device.model.ilike(like), Device.serial_no.ilike(like), Device.manufacturer.ilike(like),
                              Device.attributes["category_major"].astext.ilike(like), Device.attributes["category"].astext.ilike(like)))
    elif cid:
        base = base.where(Device.customer_id == cid)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    order = [(Device.customer_id == cid).desc()] if cid else []
    rows_ = db.execute(base.order_by(*order, (Device.status == "ACTIVE").desc(), Customer.canonical_name, Device.model, Device.serial_no).limit(limit)).all()
    items = [{"device_id": str(d.device_id), "model": d.model, "serial_no": d.serial_no, "manufacturer": d.manufacturer,
              "category": (d.attributes or {}).get("category_major") or (d.attributes or {}).get("category"), "status": d.status,
              "customer_id": str(d.customer_id), "customer_name": c.canonical_name, "customer_region": c.region,
              "in_selected_customer": bool(cid and d.customer_id == cid)} for d, c in rows_]
    return {"items": items, "total_count": total, "truncated": total > len(items)}


def _report_query(user, allowed, customer_id, device_id, date_from, date_to, q):
    base = select(ServiceReport).where(trusted(ServiceReport), ServiceReport.org_id == user.org_id, ServiceReport.customer_id.in_(allowed))
    if customer_id:
        base = base.where(ServiceReport.customer_id == parse_uuid(customer_id))
    if device_id:
        base = base.where(ServiceReport.device_id == parse_uuid(device_id))
    if date_from:
        base = base.where(ServiceReport.occurred_at >= date_from)
    if date_to:
        base = base.where(ServiceReport.occurred_at <= date_to)
    if q:
        like = f"%{q}%"
        base = base.where(or_(ServiceReport.symptom.ilike(like), ServiceReport.action.ilike(like), ServiceReport.outcome.ilike(like),
                              ServiceReport.suspected_cause.ilike(like), ServiceReport.confirmed_cause.ilike(like)))
    return base


@router.get("/api/reports")
def reports(customer_id: str | None = None, device_id: str | None = None, date_from: date | None = None, date_to: date | None = None,
            q: str | None = None, paging: Paging = Depends(), user: User = Depends(current_user), db: Session = Depends(get_db)):
    allowed = allowed_customer_ids(db, user)
    if customer_id and parse_uuid(customer_id) not in allowed:
        _check_customer(db, user, parse_uuid(customer_id))
    base = _report_query(user, allowed, customer_id, device_id, date_from, date_to, q)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    rows_ = db.scalars(base.order_by(ServiceReport.occurred_at.desc(), ServiceReport.report_no.desc()).offset(paging.offset).limit(paging.page_size)).all()
    return paging.wrap([_report_dict(db, r) for r in rows_], total)


def _can_edit_report(db, user) -> bool:
    return bool(user.active)   # Owner 2026-12-11: 모든 직원 수정 가능


@router.get("/api/reports/{report_id}")
def report_detail(report_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = db.get(ServiceReport, parse_uuid(report_id))
    if not r or r.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "리포트 없음")
    _check_customer(db, user, r.customer_id)
    from ..models import RecordRegistration
    reg = db.get(RecordRegistration, r.candidate_id)   # Owner 2026-12-08: 직원 직접 등록 SR 도 확정 기록으로 열람
    qc = db.scalars(select(QcResult).where(QcResult.report_id == r.report_id).order_by(QcResult.source_row)).all()
    cal = db.scalars(select(CalEvent).where(CalEvent.report_id == r.report_id).order_by(CalEvent.source_row)).all()
    out = _report_dict(db, r)
    out["direct_registration"] = {"registered_by": str(reg.registered_by), "review_status": reg.review_status} if reg else None
    out["revision"] = r.revision
    out["qc_cal_not_resynced"] = bool(r.revision > 1 and (qc or cal))   # REC-08(AF-14): 개정 후 QC/Cal 행은 원본 재확인 필요(사람 재확인, Owner 결정 유지)
    out["editable"] = _can_edit_report(db, user)
    out["qc"] = [row(x, "qc_id", "measured_at", "analyte", "level", "lot", "value", "value_raw", "unit", "reference_low", "reference_high", "page_no", "source_row") for x in qc]
    out["cal"] = [row(x, "cal_id", "performed_at", "analyte", "lot", "result", "page_no", "source_row") for x in cal]
    if r.source_document_id:
        d = db.get(Document, r.source_document_id)
        out["source"] = {"type": "DOCUMENT", "document_id": str(d.document_id), "filename": d.filename, "page_count": d.page_count, "sha256": d.sha256}
    else:
        out["source"] = {"type": "CHAT", "session_id": str(r.source_session_id) if r.source_session_id else None}
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="records.report_view", target_type="service_report", target_id=r.report_id)
    db.commit()
    return out


def _qc_query(user, allowed, device_id, customer_id, analyte, date_from, date_to):
    base = (select(QcResult, Device, Customer, ServiceReport.report_no, ServiceReport.revision).join(Device, Device.device_id == QcResult.device_id)
            .join(Customer, Customer.customer_id == Device.customer_id).outerjoin(ServiceReport, ServiceReport.report_id == QcResult.report_id)
            .where(trusted(QcResult), QcResult.org_id == user.org_id, Device.customer_id.in_(allowed)))
    if device_id:
        base = base.where(QcResult.device_id == parse_uuid(device_id))
    if customer_id:
        base = base.where(Device.customer_id == parse_uuid(customer_id))
    if analyte:
        base = base.where(QcResult.analyte == analyte)
    if date_from:
        base = base.where(QcResult.measured_at >= date_from)
    if date_to:
        base = base.where(QcResult.measured_at <= date_to)
    return base.order_by(QcResult.measured_at.desc(), Device.serial_no, QcResult.analyte, QcResult.level, QcResult.qc_id)


def _qc_row(q, d, c, rn, rv=None) -> dict:
    return row(q, "qc_id", "measured_at", "analyte", "level", "lot", "value", "value_raw", "unit", "reference_low", "reference_high",
               "source_document_id", "page_no", "source_row", "report_id") | {"device_model": d.model, "serial_no": d.serial_no, "device_id": str(d.device_id),
                                                                             "customer_name": c.canonical_name, "customer_region": c.region, "report_code": f"SR-{rn:04d}" if rn else None,
                                                                             "report_revised": bool(rv and rv > 1)}   # REC-08(AF-14): 원 리포트 정본 개정 — QC 행은 자동 재동기화 안 됨


@router.get("/api/qc")
def qc(device_id: str | None = None, customer_id: str | None = None, analyte: str | None = None, date_from: date | None = None, date_to: date | None = None,
       paging: Paging = Depends(), user: User = Depends(current_user), db: Session = Depends(get_db)):
    allowed = allowed_customer_ids(db, user)
    base = _qc_query(user, allowed, device_id, customer_id, analyte, date_from, date_to)
    total = db.scalar(select(func.count()).select_from(base.order_by(None).subquery()))
    rows_ = db.execute(base.offset(paging.offset).limit(paging.page_size)).all()
    analytes = sorted(set(db.scalars(select(QcResult.analyte).where(trusted(QcResult), QcResult.org_id == user.org_id).distinct())))
    return paging.wrap([_qc_row(*r) for r in rows_], total) | {"analytes": analytes}


@router.get("/api/qc/export.csv")
def qc_csv(device_id: str | None = None, customer_id: str | None = None, analyte: str | None = None, date_from: date | None = None,
           date_to: date | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    allowed = allowed_customer_ids(db, user)
    rows_ = db.execute(_qc_query(user, allowed, device_id, customer_id, analyte, date_from, date_to)).all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["qc_id", "measured_at", "customer", "region", "model", "serial_no", "analyte", "level", "lot", "value", "unit", "report", "page_no"])
    for q, d, c, rn, _rv in rows_:
        w.writerow([q.qc_id, q.measured_at, c.canonical_name, c.region, d.model, d.serial_no, q.analyte, q.level, q.lot, q.value_raw, q.unit, f"SR-{rn:04d}" if rn else f"Excel {q.source_sheet or ''} R{q.source_row}", q.page_no])
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="records.qc_export", detail={"rows": len(rows_)})
    db.commit()
    return StreamingResponse(iter(["﻿" + buf.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": "attachment; filename=qc_export.csv"})


@router.get("/api/cal")
def cal(device_id: str | None = None, customer_id: str | None = None, date_from: date | None = None, date_to: date | None = None,
        paging: Paging = Depends(), user: User = Depends(current_user), db: Session = Depends(get_db)):
    allowed = allowed_customer_ids(db, user)
    base = (select(CalEvent, Device, Customer, ServiceReport.report_no).join(Device, Device.device_id == CalEvent.device_id)
            .join(Customer, Customer.customer_id == Device.customer_id).outerjoin(ServiceReport, ServiceReport.report_id == CalEvent.report_id)
            .where(trusted(CalEvent), CalEvent.org_id == user.org_id, Device.customer_id.in_(allowed)))
    if device_id:
        base = base.where(CalEvent.device_id == parse_uuid(device_id))
    if customer_id:
        base = base.where(Device.customer_id == parse_uuid(customer_id))
    if date_from:
        base = base.where(CalEvent.performed_at >= date_from)
    if date_to:
        base = base.where(CalEvent.performed_at <= date_to)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    rows_ = db.execute(base.order_by(CalEvent.performed_at.desc(), CalEvent.cal_id).offset(paging.offset).limit(paging.page_size)).all()
    items = [row(x, "cal_id", "performed_at", "analyte", "lot", "result", "source_document_id", "page_no", "report_id")
             | {"device_model": d.model, "serial_no": d.serial_no, "customer_name": c.canonical_name, "report_code": f"SR-{rn:04d}" if rn else None} for x, d, c, rn in rows_]
    return paging.wrap(items, total)

@router.get("/api/customers/{customer_id}/sales")
def customer_sales(customer_id: str, q: Paging = Depends(), user: User = Depends(current_user), db: Session = Depends(get_db)):
    """매출명세(참고 자료) — 검증·승인 대상 아님. 금액 합계는 이 거래처에 연결된 행만."""
    c = _check_customer(db, user, parse_uuid(customer_id))
    base = select(SalesLine).where(SalesLine.customer_id == c.customer_id)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    agg = db.execute(select(func.sum(SalesLine.supply_amount), func.min(SalesLine.sale_date), func.max(SalesLine.sale_date))
                     .where(SalesLine.customer_id == c.customer_id)).one()
    cats = dict(db.execute(select(SalesLine.category, func.count()).where(SalesLine.customer_id == c.customer_id).group_by(SalesLine.category)).all())
    items = db.scalars(base.order_by(SalesLine.sale_date.desc(), SalesLine.source_row).offset((q.page - 1) * q.page_size).limit(q.page_size)).all()
    return {"items": [row(s, "sale_date", "product_code", "product_name", "spec", "quantity", "supply_amount", "lot_no", "expiry", "category", "note")
                      for s in items], "total_count": total, "page": q.page, "pages": max(1, -(-total // q.page_size)),
            "summary": {"supply_amount": jsonable(agg[0]), "from": jsonable(agg[1]), "to": jsonable(agg[2]), "categories": cats},
            "is_reference": True}


@router.get("/api/devices/source-check.csv")
def device_source_check_csv(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """원본 장비구분·장비명 불일치 장비 목록(Owner 원본 확인용, 권한 범위 내)."""
    from ..device_check import check as _dcheck, expected_map

    allowed = allowed_customer_ids(db, user)
    emap = expected_map(db, user.org_id)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["거래처", "장비 ID", "장비명(원본)", "S/N", "원본 장비구분", "장비구분 기준 예상 분류", "원본 제조사", "담당자"])
    rows = db.execute(select(Device, Customer).join(Customer, Customer.customer_id == Device.customer_id)
                      .where(Device.org_id == user.org_id, Device.customer_id.in_(allowed)).order_by(Customer.canonical_name, Device.model))
    for d, c in rows:
        chk = _dcheck(d, emap)
        if chk:
            w.writerow([c.canonical_name, f"EQ-{d.device_code:06d}", d.model, d.serial_no, chk["category"], chk["expected_class"], d.manufacturer or "",
                        (d.attributes or {}).get("account_manager") or ""])
    return StreamingResponse(iter(["\ufeff" + buf.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": "attachment; filename=device_source_check.csv"})
