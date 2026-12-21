"""2~3단계: 후보 조회·정정(새 버전)·재검증·승인·반려."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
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
from ..security import current_user, require_admin, require_data_manager, can_manage_data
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
    out["origin_compare"] = svc.origin_compare(db, cand)  # 전산화본·OCR 처리 버전 비교(S3)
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


def _get_review(db, user, cid) -> RecordCandidate:
    """관리자 또는 이 후보(전산화본 가져오기)의 지정 검토자만."""
    from ..sr_transcript import is_reviewer

    c = _get(db, user, cid)
    if not can_manage_data(user) and not is_reviewer(c, user):
        raise err(403, "FORBIDDEN", "데이터 통합 관리 권한 또는 지정 검토자만 처리할 수 있습니다")
    return c


@router.get("")
def list_candidates(status: str | None = None, source_type: str | None = None, record_type: str | None = None, discarded: bool = False,
                    paging: Paging = Depends(), user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    base = select(RecordCandidate).where(RecordCandidate.org_id == user.org_id, RecordCandidate.status != "SUPERSEDED")
    # 삭제(폐기)된 후보는 기본 목록에서 제외, discarded=true 이면 삭제된 후보만(감사용)
    base = base.where(svc.discarded_filter()) if discarded else base.where(~svc.discarded_filter() | RecordCandidate.change_reason.is_(None))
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
        if discarded:
            x["discard_reason"] = c.change_reason
        lc = svc.latest_case(db, c)
        x["case"] = {"code": f"VF-{lc.case_no:03d}", "outcome": lc.outcome, "codes": sorted({i.code for i in db.scalars(select(FailureItem).where(FailureItem.case_id == lc.case_id))})} if lc else None
        if c.customer_id:
            x["customer_name"] = db.get(Customer, c.customer_id).canonical_name
        if c.document_id:
            x["doc_filename"] = db.get(Document, c.document_id).filename
        items.append(x)
    return paging.wrap(items, total)


class RejectIn(BaseModel):
    reason: str


def _dup_key(db: Session, c: RecordCandidate, docs: dict) -> tuple | None:
    """같은 원본(같은 문서 = 같은 sha256, 또는 같은 파일명·크기)·같은 기록 유형·같은 행이면 중복으로 본다."""
    if c.document_id:
        d = docs.get(c.document_id) or docs.setdefault(c.document_id, db.get(Document, c.document_id))
        return ("DOC", c.record_type, c.sheet_name, c.row_no, d.filename, d.size_bytes)
    if c.session_id and c.source_message_ids:
        return ("CHAT", c.record_type, str(c.session_id), tuple(sorted(c.source_message_ids)))
    return None


@router.get("/duplicates")
def duplicates(status: str | None = None, source_type: str | None = None, record_type: str | None = None,
               user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    """중복 후보 제안: 그룹별 최신 1건만 남기고 나머지 삭제 대상 ID 를 돌려준다(삭제는 하지 않음 — 사용자가 확인 후 /discard)."""
    q = select(RecordCandidate).where(RecordCandidate.org_id == user.org_id, RecordCandidate.status.in_(svc.DISCARDABLE))
    if status:
        q = q.where(RecordCandidate.status.in_(status.split(",")))
    if source_type:
        q = q.where(RecordCandidate.source_type == source_type)
    if record_type:
        q = q.where(RecordCandidate.record_type.in_(record_type.split(",")))
    groups: dict[tuple, list[RecordCandidate]] = {}
    docs: dict = {}
    for c in db.scalars(q.order_by(RecordCandidate.created_at.desc(), RecordCandidate.version.desc())):
        k = _dup_key(db, c, docs)
        if k is not None:
            groups.setdefault(k, []).append(c)
    dup = [g for g in groups.values() if len(g) > 1]
    return {"groups": len(dup), "keep_ids": [str(g[0].candidate_id) for g in dup],
            "candidate_ids": [str(c.candidate_id) for g in dup for c in g[1:]]}


class DiscardIn(BaseModel):
    candidate_ids: list[str] = Field(min_length=1, max_length=500)
    reason: str | None = None


class DiscardOneIn(BaseModel):
    reason: str | None = None


@router.post("/discard")
def discard_bulk(body: DiscardIn, user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    """선택 삭제(관리자 전용·보존형): 각 후보를 개별 판정해 승인·등록 등 삭제 불가 항목은 건너뛰고 사유를 돌려준다."""
    done, skipped = [], []
    for cid in dict.fromkeys(body.candidate_ids):
        try:
            cand = _get(db, user, cid)
            # 품질 평가 사례가 이전 버전을 가리켜도 계보의 최신 버전을 삭제 대상으로 삼는다
            cand = db.scalar(select(RecordCandidate).where(RecordCandidate.lineage_id == cand.lineage_id)
                             .order_by(RecordCandidate.version.desc()).limit(1))
            if str(cand.candidate_id) in done:
                continue
            svc.discard(db, cand, user=user, reason=body.reason)
            done.append(str(cand.candidate_id))
        except svc.CandidateError as e:
            skipped.append({"candidate_id": cid, "code": e.code, "message": e.message})
        except HTTPException:
            skipped.append({"candidate_id": cid, "code": "NOT_FOUND", "message": "후보 없음"})
    db.commit()
    return {"discarded": done, "skipped": skipped}


@router.post("/{candidate_id}/discard")
def discard_one(candidate_id: str, body: DiscardOneIn | None = None, user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    cand = _get(db, user, candidate_id)
    try:
        svc.discard(db, cand, user=user, reason=body.reason if body else None)
        db.commit()
    except svc.CandidateError as e:
        db.rollback()
        raise err(e.status, e.code, e.message)
    return candidate_dict(db, cand)


@router.get("/{candidate_id}")
def get_candidate(candidate_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    out = candidate_dict(db, _get_review(db, user, candidate_id))
    from ..security import is_supervisor
    if is_supervisor(user) and out.get("source_type") == "CHAT":   # 대화에서 만든 후보의 근거 줄 = 직원 대화 원문 → 고객사 관리자에게는 가림
        for f in out.get("fields", []) + out.get("rows", []):
            if f.get("source_text"):
                f["source_text"] = "(직원 대화 원문 — 표시하지 않음)"
    return out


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
def revise(candidate_id: str, body: ReviseIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    cand = _get_review(db, user, candidate_id)
    if not body.reason or not body.reason.strip():
        raise err(422, "REASON_REQUIRED", "정정 사유를 입력하세요")
    from ..datatypes import field_names

    existing = {f.field_name for f in svc.fields_of(db, cand.candidate_id)}   # 전산화본 추가 항목(작업구분·고객서명 등)도 고칠 수 있게(Owner 12-11)
    if cand.extractor_version == svc.TRANSCRIPT_EXTRACTOR:
        from ..sr_transcript import EXTRA_KEYS
        existing |= set(EXTRA_KEYS)
    unknown = set(body.fields) - set(field_names(cand.record_type)) - existing - (set(svc.TEXT_FIELDS) if cand.record_type == "SERVICE_REPORT" else set())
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
def revalidate(candidate_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    cand = _get_review(db, user, candidate_id)
    if cand.status in ("APPROVED", "REGISTERED", "SUPERSEDED", "REJECTED"):
        raise err(409, "NOT_EDITABLE", f"{cand.status} 후보는 재검증 대상이 아닙니다")
    svc.validate(db, cand, actor_id=user.user_id)
    db.commit()
    return candidate_dict(db, cand)


class ApproveIn(BaseModel):
    expected_version: int | None = None


class BulkApproveIn(BaseModel):
    record_type: str = Field("MANUAL", pattern="^MANUAL$")   # Owner 2026-12-09: 매뉴얼·SOP 만(서비스 리포트 등 업무 기록은 건별 승인 유지)
    limit: int = Field(200, ge=1, le=500)


@router.post("/approve-verified")
def approve_verified(body: BulkApproveIn, user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    """검수 통과(VERIFIED) 매뉴얼 후보 일괄 승인(관리자). 건마다 기존 승인 경로(재검증·중복 차단 포함)를 그대로 거치고,
    막힌 건은 건너뛰며 사유를 돌려준다. 검수 소견이 있는 후보(NEEDS_INPUT·FAILED)는 대상이 아니다."""
    ids = db.scalars(select(RecordCandidate.candidate_id).where(RecordCandidate.org_id == user.org_id, RecordCandidate.record_type == body.record_type,
                                                                RecordCandidate.status == "VERIFIED")
                     .order_by(RecordCandidate.created_at).limit(body.limit)).all()
    done, skipped = [], []
    for cid in ids:
        try:
            svc.approve(db, cid, user=user)
            db.commit()
            done.append(str(cid))
        except svc.CandidateError as e:
            db.rollback()
            if e.code == "VALIDATION_BLOCKED":
                svc.record_block(db, cid, user)
                db.commit()
            skipped.append({"candidate_id": str(cid), "code": e.code, "message": e.message})
    from ..audit import audit
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="candidates.approve_verified",
          detail={"record_type": body.record_type, "approved": len(done), "skipped": len(skipped)})
    db.commit()
    return {"approved": len(done), "skipped": skipped, "approved_ids": done}


@router.post("/{candidate_id}/approve")
def approve(candidate_id: str, body: ApproveIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    cand = _get_review(db, user, candidate_id)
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


@router.post("/{candidate_id}/reject")
def reject(candidate_id: str, body: RejectIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    cand = _get_review(db, user, candidate_id)
    try:
        svc.reject(db, cand, user=user, reason=body.reason)
        db.commit()
    except svc.CandidateError as e:
        db.rollback()
        raise err(e.status, e.code, e.message)
    return candidate_dict(db, cand)


@router.get("/{candidate_id}/customers")
def customer_options(candidate_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _get_review(db, user, candidate_id)
    cs = db.scalars(select(Customer).where(Customer.org_id == user.org_id).order_by(Customer.canonical_name, Customer.region)).all()
    return {"items": [jsonable({"customer_id": c.customer_id, "name": c.canonical_name, "region": c.region,
                                "devices": [row(d, "device_id", "model", "serial_no") for d in devices_for(db, c.customer_id)]}) for c in cs]}
