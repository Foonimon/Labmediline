"""장비 비교검사 조회·승인·보정(Owner 2026-12-08). 저장 규칙은 app/comparison.py, Hermes 판독은 app/comparison_hermes.py.
- 최종 판독 = Hermes(또는 대체 열 매핑) → PROPOSED. **승인·반려 = 관리자만** → ACTIVE(사내 DB 반영)/REJECTED.
- 조회: 직원은 승인된(ACTIVE) 자료만, 관리자는 승인 대기도. 거래처·장비·검사일 연결과 무효 처리: 관리자·실무 팀장."""
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import comparison as cmp
from ..audit import audit
from ..db import get_db
from ..models import ComparisonResult, ComparisonStudy, Customer, Device, User
from ..security import allowed_customer_ids, current_user, require_admin
from .common import err, parse_uuid

router = APIRouter(tags=["comparisons"])


def _visible(db, user, s) -> bool:
    return s.org_id == user.org_id and (s.customer_id is None or s.customer_id in allowed_customer_ids(db, user))


def _manager(db, user) -> bool:
    from .. import practice as pr
    return user.role == "ADMIN" or bool(pr.team_lead_role(db, user))


@router.get("/api/comparisons")
def list_studies(q: str | None = None, customer_id: str | None = None, status: str = "ACTIVE",
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = select(ComparisonStudy).where(ComparisonStudy.org_id == user.org_id)
    if user.role != "ADMIN" or status not in ("ACTIVE", "PROPOSED", "REJECTED", "VOID", "ALL"):
        status = "ACTIVE"   # 직원은 승인된 자료만
    if status != "ALL":
        query = query.where(ComparisonStudy.status == status)
    if customer_id:
        query = query.where(ComparisonStudy.customer_id == parse_uuid(customer_id))
    if q and q.strip():
        like = f"%{q.strip()}%"
        sub = select(ComparisonResult.study_id).where(ComparisonResult.analyte.ilike(like))
        query = query.where(or_(ComparisonStudy.instrument.ilike(like), ComparisonStudy.title.ilike(like), ComparisonStudy.study_id.in_(sub)))
    rows = [s for s in db.scalars(query.order_by(ComparisonStudy.created_at.desc(), ComparisonStudy.sample_no).limit(300)) if _visible(db, user, s)]
    return {"items": [cmp.study_dict(db, s) for s in rows], "can_manage": _manager(db, user), "can_approve": user.role == "ADMIN",
            "pending": db.scalar(select(func.count()).select_from(ComparisonStudy).where(ComparisonStudy.org_id == user.org_id,
                                                                                       ComparisonStudy.status == "PROPOSED")) if user.role == "ADMIN" else None}


@router.get("/api/comparisons/{study_id}")
def get_study(study_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = db.get(ComparisonStudy, parse_uuid(study_id))
    if not s or not _visible(db, user, s) or (s.status != "ACTIVE" and user.role != "ADMIN"):
        raise err(404, "NOT_FOUND", "비교검사 없음")
    return cmp.study_dict(db, s, with_results=True) | {"can_manage": _manager(db, user), "can_approve": user.role == "ADMIN"}


class ReviewIn(BaseModel):
    note: str | None = None


@router.post("/api/comparisons/{study_id}/approve")
def approve_study(study_id: str, body: ReviewIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """관리자 승인 → ACTIVE(사내 DB 반영). 승인 대기(PROPOSED)만."""
    from datetime import datetime, timezone
    s = db.get(ComparisonStudy, parse_uuid(study_id), with_for_update=True)
    if not s or s.org_id != admin.org_id:
        raise err(404, "NOT_FOUND", "비교검사 없음")
    if s.status != "PROPOSED":
        raise err(409, "NOT_PENDING", "승인 대기 자료만 승인할 수 있습니다")
    if not db.scalar(select(func.count()).select_from(ComparisonResult).where(ComparisonResult.study_id == s.study_id)):
        raise err(422, "EMPTY", "결과 행이 없는 판독은 승인할 수 없습니다")
    s.status, s.approved_by, s.approved_at, s.review_note = "ACTIVE", admin.user_id, datetime.now(timezone.utc), (body.note or None)
    audit(db, org_id=admin.org_id, actor_id=admin.user_id, action="comparison.approve", target_type="comparison", target_id=s.study_id,
          detail={"reader": s.reader})
    db.commit()
    return cmp.study_dict(db, s, with_results=True)


@router.post("/api/comparisons/{study_id}/reject")
def reject_study(study_id: str, body: ReviewIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    s = db.get(ComparisonStudy, parse_uuid(study_id), with_for_update=True)
    if not s or s.org_id != admin.org_id:
        raise err(404, "NOT_FOUND", "비교검사 없음")
    if s.status != "PROPOSED":
        raise err(409, "NOT_PENDING", "승인 대기 자료만 반려할 수 있습니다")
    s.status, s.review_note = "REJECTED", (body.note or "관리자 반려")[:1000]
    audit(db, org_id=admin.org_id, actor_id=admin.user_id, action="comparison.reject", target_type="comparison", target_id=s.study_id)
    db.commit()
    return {"rejected": True}


@router.post("/api/comparisons/documents/{document_id}/reread")
def reread(document_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Hermes 로 다시 판독(시트별 작업). 승인 대기 판독은 새 결과로 대체(VOID 보존), 승인된 자료는 유지."""
    from .. import comparison_hermes
    from ..models import Document, SourceRow
    d = db.get(Document, parse_uuid(document_id))
    if not d or d.org_id != admin.org_id or d.data_type != "COMPARISON":
        raise err(404, "NOT_FOUND", "비교검사 원본 없음")
    sheets = sorted(set(db.scalars(select(SourceRow.sheet_name).where(SourceRow.document_id == d.document_id))))
    for sh in sheets:
        comparison_hermes.enqueue(db, d, sh, admin.user_id)
    audit(db, org_id=admin.org_id, actor_id=admin.user_id, action="comparison.reread", target_type="document", target_id=d.document_id,
          detail={"sheets": len(sheets)})
    db.commit()
    return {"queued_sheets": len(sheets)}


class LinkIn(BaseModel):
    customer_id: str | None = None
    device_id: str | None = None
    study_date: date | None = None
    external_lab: str | None = None


@router.put("/api/comparisons/{study_id}")
def link_study(study_id: str, body: LinkIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """거래처·장비·검사일·비교 기관 연결(관리자·팀장). 결과 값은 원본 매핑으로만 바뀐다(재적용)."""
    if not _manager(db, user):
        raise err(403, "FORBIDDEN", "관리자 또는 실무 팀장만")
    s = db.get(ComparisonStudy, parse_uuid(study_id), with_for_update=True)
    if not s or s.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "비교검사 없음")
    before = cmp.study_dict(db, s)
    sent = body.model_dump(exclude_unset=True)
    if "customer_id" in sent:
        cid = parse_uuid(body.customer_id) if body.customer_id else None
        c = db.get(Customer, cid) if cid else None
        if cid and (not c or c.org_id != user.org_id or cid not in allowed_customer_ids(db, user)):
            raise err(422, "CUSTOMER_INVALID", "거래처를 확인하세요")
        s.customer_id = cid
    if "device_id" in sent:
        did = parse_uuid(body.device_id) if body.device_id else None
        d = db.get(Device, did) if did else None
        if did and (not d or d.org_id != user.org_id or (s.customer_id and d.customer_id != s.customer_id)):
            raise err(422, "DEVICE_INVALID", "장비를 확인하세요(연결한 거래처의 장비만)")
        s.device_id = did
    if "study_date" in sent:
        s.study_date = body.study_date
    if "external_lab" in sent:
        s.external_lab = (body.external_lab or "").strip()[:100] or None
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="comparison.link", target_type="comparison", target_id=s.study_id,
          detail={"before": {k: before[k] for k in ("customer_id", "device_id", "study_date", "external_lab")},
                  "after": body.model_dump(mode="json", exclude_unset=True)})
    db.commit()
    return cmp.study_dict(db, s, with_results=True)


@router.delete("/api/comparisons/{study_id}")
def void_study(study_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """무효 처리(삭제 아님 — 보존). 관리자·팀장."""
    if not _manager(db, user):
        raise err(403, "FORBIDDEN", "관리자 또는 실무 팀장만")
    s = db.get(ComparisonStudy, parse_uuid(study_id), with_for_update=True)
    if not s or s.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "비교검사 없음")
    s.status = "VOID"
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="comparison.void", target_type="comparison", target_id=s.study_id)
    db.commit()
    return {"voided": True}
