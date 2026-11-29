"""2~3단계: 후보 조회·정정(새 버전)·재검증·승인·반려."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import candidates as svc
from ..db import get_db
from ..identify import devices_for
from ..models import (
    AdminReview,
    Correction,
    Customer,
    Device,
    Document,
    FailureItem,
    RecordCandidate,
    Score,
    ServiceReport,
    User,
    ValidationCase,
)
from ..security import require_admin
from .common import Paging, err, jsonable, parse_uuid, row

router = APIRouter(prefix="/api/candidates", tags=["candidates"])


def case_dict(db: Session, c: ValidationCase) -> dict:
    items = db.scalars(select(FailureItem).where(FailureItem.case_id == c.case_id).order_by(FailureItem.severity, FailureItem.code)).all()
    scores = db.scalars(select(Score).where(Score.case_id == c.case_id).order_by(Score.created_at)).all()
    reviews = db.scalars(select(AdminReview).where(AdminReview.case_id == c.case_id).order_by(AdminReview.created_at)).all()
    out = row(c, "case_id", "case_no", "case_type", "run_id", "candidate_id", "candidate_version", "document_id", "session_id", "rule_version", "scoring_version",
              "trace_id", "outcome", "blocking", "created_at", "previous_case_id")
    out["code"] = f"VF-{c.case_no:03d}"
    out["items"] = [row(i, "item_id", "code", "category", "severity", "target", "expected", "actual", "page_no", "message_id", "message", "status") for i in items]
    out["scores"] = [row(s, "scorer", "status", "total", "breakdown", "criteria_version", "created_by", "created_at") for s in scores]
    out["reviews"] = []
    for r in reviews:
        rv = row(r, "review_id", "verdict", "score", "comment", "created_at")
        rv["reviewer"] = db.get(User, r.reviewer_id).name
        out["reviews"].append(rv)
    return out


def candidate_dict(db: Session, cand: RecordCandidate) -> dict:
    out = row(cand, "candidate_id", "lineage_id", "version", "parent_candidate_id", "source_type", "record_type", "sheet_name", "row_no", "mapping_id", "document_id", "session_id",
              "source_message_ids", "customer_id", "device_id", "identification", "status", "schema_version", "extractor_version", "change_reason", "created_at")
    out["fields"] = [row(f, "field_name", "raw_value", "normalized_value", "page_no", "bbox", "source_text", "source_ref", "confidence", "origin", "manual_verified")
                     for f in svc.fields_of(db, cand.candidate_id)]
    from ..datatypes import FIELD_SPECS, labels

    out["field_labels"] = labels(cand.record_type)
    out["required_fields"] = [f for f, _, r in FIELD_SPECS[cand.record_type] if r]
    order = {n: i for i, n in enumerate([f for f, _, _ in FIELD_SPECS[cand.record_type]] + svc.TEXT_FIELDS)}
    if cand.sheet_name is not None:
        from ..integration import sources_for

        out["source_cells"] = sources_for(db, cand)
    out["fields"].sort(key=lambda f: order.get(f["field_name"], 99))
    out["rows"] = [row(r, "row_no", "kind", "analyte", "level", "lot", "value_raw", "value", "unit", "result", "measured_at", "page_no", "bbox",
                       "source_text", "origin", "manual_verified") for r in svc.rows_of(db, cand.candidate_id)]
    if cand.customer_id:
        c = db.get(Customer, cand.customer_id)
        out["customer"] = {"customer_id": str(c.customer_id), "name": c.canonical_name, "region": c.region}
        out["device_options"] = [row(d, "device_id", "model", "serial_no") for d in devices_for(db, c.customer_id)]
    if cand.device_id:
        d = db.get(Device, cand.device_id)
        out["device"] = row(d, "device_id", "model", "serial_no", "customer_id")
    lc = svc.latest_case(db, cand)
    out["latest_case"] = case_dict(db, lc) if lc else None
    versions = db.scalars(select(RecordCandidate).where(RecordCandidate.lineage_id == cand.lineage_id).order_by(RecordCandidate.version)).all()
    out["versions"] = [row(v, "candidate_id", "version", "status", "created_at", "change_reason") for v in versions]
    ids = [v.candidate_id for v in versions]
    corrs = db.scalars(select(Correction).where(Correction.to_candidate_id.in_(ids)).order_by(Correction.created_at)).all()
    out["corrections"] = [row(c, "target", "old_value", "new_value", "reason", "created_at", "to_candidate_id") | {"by": db.get(User, c.corrected_by).name} for c in corrs]
    rep = db.scalar(select(ServiceReport).where(ServiceReport.candidate_id.in_(ids)))
    out["approved_report"] = {"report_id": str(rep.report_id), "code": f"SR-{rep.report_no:04d}"} if rep else None
    latest = versions[-1]
    out["is_latest"] = latest.candidate_id == cand.candidate_id
    out["latest_candidate_id"] = str(latest.candidate_id)
    if cand.document_id:
        d = db.get(Document, cand.document_id)
        out["document"] = {"document_id": str(d.document_id), "code": f"DOC-{d.doc_no:04d}", "filename": d.filename, "page_count": d.page_count, "status": d.status}
    return out


def _get(db, user, cid) -> RecordCandidate:
    c = db.get(RecordCandidate, parse_uuid(cid))
    if not c or c.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "후보 없음")
    return c


@router.get("")
def list_candidates(status: str | None = None, source_type: str | None = None, record_type: str | None = None, paging: Paging = Depends(), user: User = Depends(require_admin), db: Session = Depends(get_db)):
    base = select(RecordCandidate).where(RecordCandidate.org_id == user.org_id, RecordCandidate.status != "SUPERSEDED")
    if status:
        base = base.where(RecordCandidate.status.in_(status.split(",")))
    if source_type:
        base = base.where(RecordCandidate.source_type == source_type)
    if record_type:
        base = base.where(RecordCandidate.record_type.in_(record_type.split(",")))
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    items = []
    for c in db.scalars(base.order_by(RecordCandidate.created_at.desc()).offset(paging.offset).limit(paging.page_size)):
        x = row(c, "candidate_id", "version", "source_type", "record_type", "sheet_name", "row_no", "status", "document_id", "session_id", "created_at")
        lc = svc.latest_case(db, c)
        x["case"] = {"code": f"VF-{lc.case_no:03d}", "outcome": lc.outcome, "codes": sorted({i.code for i in db.scalars(select(FailureItem).where(FailureItem.case_id == lc.case_id))})} if lc else None
        if c.customer_id:
            x["customer_name"] = db.get(Customer, c.customer_id).canonical_name
        if c.document_id:
            x["doc_filename"] = db.get(Document, c.document_id).filename
        items.append(x)
    return paging.wrap(items, total)


@router.get("/{candidate_id}")
def get_candidate(candidate_id: str, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return candidate_dict(db, _get(db, user, candidate_id))


class FieldEdit(BaseModel):
    value: str | None = None
    verified_against_original: bool = False


class ReviseIn(BaseModel):
    fields: dict[str, FieldEdit] = {}
    rows: list[dict] = []
    reason: str | None = None
    customer_id: str | None = None
    device_id: str | None = None
    decision: dict | None = None  # CUSTOMER: {"action": "CREATE_NEW"|"LINK_EXISTING", "target_customer_id"}


@router.patch("/{candidate_id}")
def revise(candidate_id: str, body: ReviseIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    cand = _get(db, user, candidate_id)
    if not body.reason or not body.reason.strip():
        raise err(422, "REASON_REQUIRED", "정정 사유를 입력하세요")
    from ..datatypes import field_names

    unknown = set(body.fields) - set(field_names(cand.record_type)) - (set(svc.TEXT_FIELDS) if cand.record_type == "SERVICE_REPORT" else set())
    if unknown:
        raise err(422, "UNKNOWN_FIELD", f"알 수 없는 필드: {unknown}")
    try:
        new = svc.revise(db, cand, user=user, field_edits={k: v.model_dump() for k, v in body.fields.items()}, row_edits=body.rows,
                         reason=body.reason.strip(), customer_id=body.customer_id, device_id=body.device_id, decision=body.decision)
        db.commit()
    except svc.CandidateError as e:
        db.rollback()
        raise err(e.status, e.code, e.message)
    return candidate_dict(db, new)


@router.post("/{candidate_id}/validate")
def revalidate(candidate_id: str, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    cand = _get(db, user, candidate_id)
    if cand.status in ("APPROVED", "REGISTERED", "SUPERSEDED", "REJECTED"):
        raise err(409, "NOT_EDITABLE", f"{cand.status} 후보는 재검증 대상이 아닙니다")
    svc.validate(db, cand, actor_id=user.user_id)
    db.commit()
    return candidate_dict(db, cand)


class ApproveIn(BaseModel):
    expected_version: int | None = None


@router.post("/{candidate_id}/approve")
def approve(candidate_id: str, body: ApproveIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    cand = _get(db, user, candidate_id)
    try:
        res = svc.approve(db, cand.candidate_id, user=user, expected_version=body.expected_version)
        db.commit()
    except svc.CandidateError as e:
        db.rollback()
        if e.code == "VALIDATION_BLOCKED":
            svc.record_block(db, cand.candidate_id, user)  # 차단 사유를 검증 사례로 보존
            db.commit()
        raise err(e.status, e.code, e.message)
    return res | {"candidate": candidate_dict(db, cand)}


class RejectIn(BaseModel):
    reason: str


@router.post("/{candidate_id}/reject")
def reject(candidate_id: str, body: RejectIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    cand = _get(db, user, candidate_id)
    try:
        svc.reject(db, cand, user=user, reason=body.reason)
        db.commit()
    except svc.CandidateError as e:
        db.rollback()
        raise err(e.status, e.code, e.message)
    return candidate_dict(db, cand)


@router.get("/{candidate_id}/customers")
def customer_options(candidate_id: str, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    _get(db, user, candidate_id)
    cs = db.scalars(select(Customer).where(Customer.org_id == user.org_id).order_by(Customer.canonical_name, Customer.region)).all()
    return {"items": [jsonable({"customer_id": c.customer_id, "name": c.canonical_name, "region": c.region,
                                "devices": [row(d, "device_id", "model", "serial_no") for d in devices_for(db, c.customer_id)]}) for c in cs]}
