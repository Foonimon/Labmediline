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


class ReviewIn(BaseModel):
    note: str | None = None


@router.get("/api/comparisons/documents")
def list_documents(status: str = "PROPOSED", user: User = Depends(current_user), db: Session = Depends(get_db)):
    """병원(원본 파일) 단위 묶음(Owner 2026-12-08: 장비별이 아니라 병원에서 온 검체 전체를 한꺼번에 확인·승인)."""
    from ..models import Document
    if user.role != "ADMIN":
        status = "ACTIVE"   # 직원은 승인된 자료만
    elif status not in ("ACTIVE", "PROPOSED", "REJECTED", "ALL"):
        status = "PROPOSED"
    q = select(ComparisonStudy).where(ComparisonStudy.org_id == user.org_id, ComparisonStudy.document_id.is_not(None))
    q = q.where(ComparisonStudy.status == status) if status != "ALL" else q.where(ComparisonStudy.status != "VOID")
    groups: dict = {}
    for st in db.scalars(q.order_by(ComparisonStudy.created_at.desc())):
        if not _visible(db, user, st):
            continue
        g = groups.setdefault(st.document_id, {"studies": 0, "customers": set(), "labs": set(), "flagged": 0, "ids": []})
        g["studies"] += 1
        g["ids"].append(st.study_id)
        g["customers"].add(st.customer_id)
        if st.external_lab:
            g["labs"].add(st.external_lab)
        g["flagged"] += 1 if (st.reader_note or "").find("[서버 검증]") >= 0 else 0
    items = []
    for did, g in groups.items():
        d = db.get(Document, did)
        cids = {c for c in g["customers"] if c}
        c = db.get(Customer, next(iter(cids))) if len(cids) == 1 else None
        items.append({"document_id": str(did), "doc_no": d.doc_no if d else None, "filename": d.filename if d else None,
                      "uploaded_at": d.created_at.isoformat() if d else None, "studies": g["studies"],
                      "results": db.scalar(select(func.count()).select_from(ComparisonResult).where(ComparisonResult.study_id.in_(g["ids"]))),
                      "customer_id": str(c.customer_id) if c else None, "customer": c.canonical_name if c else ("여러 병원" if len(cids) > 1 else None),
                      "external_lab": ", ".join(sorted(g["labs"])) or None, "flagged_studies": g["flagged"]})
    items.sort(key=lambda x: x["uploaded_at"] or "", reverse=True)
    return {"items": items, "status": status, "can_manage": _manager(db, user), "can_approve": user.role == "ADMIN",
            "pending": db.scalar(select(func.count()).select_from(ComparisonStudy).where(ComparisonStudy.org_id == user.org_id,
                                                                                       ComparisonStudy.status == "PROPOSED")) if user.role == "ADMIN" else None}


@router.get("/api/comparisons/documents/{document_id}")
def document_detail(document_id: str, status: str = "PROPOSED", user: User = Depends(current_user), db: Session = Depends(get_db)):
    """병원(원본) 1건의 검체 전체 + 항목 결과를 한 화면에."""
    from ..models import Document
    d = db.get(Document, parse_uuid(document_id))
    if not d or d.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "원본 없음")
    if user.role != "ADMIN":
        status = "ACTIVE"
    q = select(ComparisonStudy).where(ComparisonStudy.document_id == d.document_id)
    q = q.where(ComparisonStudy.status == status) if status != "ALL" else q.where(ComparisonStudy.status != "VOID")
    studies = [cmp.study_dict(db, st, with_results=True) for st in db.scalars(q.order_by(ComparisonStudy.sheet_name, ComparisonStudy.sample_no))
               if _visible(db, user, st)]
    if not studies:
        raise err(404, "NOT_FOUND", "표시할 검체 없음")
    cids = {x["customer_id"] for x in studies if x["customer_id"]}
    return {"document": {"document_id": str(d.document_id), "doc_no": d.doc_no, "filename": d.filename}, "studies": studies,
            "customer_id": next(iter(cids)) if len(cids) == 1 else None,
            "customer": next((x["customer"] for x in studies if x["customer"]), None) if len(cids) == 1 else ("여러 병원" if cids else None),
            "can_manage": _manager(db, user), "can_approve": user.role == "ADMIN"}


class DocLinkIn(BaseModel):
    customer_id: str | None = None
    external_lab: str | None = None
    study_date: date | None = None


@router.put("/api/comparisons/documents/{document_id}")
def link_document(document_id: str, body: DocLinkIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """병원·비교 기관·검사일을 원본의 검체 전체에 한 번에 지정(관리자·실무 팀장). 무효(VOID)·반려 검체는 그대로."""
    if not _manager(db, user):
        raise err(403, "FORBIDDEN", "관리자 또는 실무 팀장만")
    sent = body.model_dump(exclude_unset=True)
    cid = None
    if sent.get("customer_id"):
        cid = parse_uuid(body.customer_id)
        c = db.get(Customer, cid)
        if not c or c.org_id != user.org_id or cid not in allowed_customer_ids(db, user):
            raise err(422, "CUSTOMER_INVALID", "병원(거래처)을 확인하세요")
    rows = db.scalars(select(ComparisonStudy).where(ComparisonStudy.document_id == parse_uuid(document_id), ComparisonStudy.org_id == user.org_id,
                                                    ComparisonStudy.status.in_(("PROPOSED", "ACTIVE"))).with_for_update()).all()
    if not rows:
        raise err(404, "NOT_FOUND", "검체 없음")
    for st in rows:
        if "customer_id" in sent:
            if st.customer_id != cid:
                st.device_id = None   # 병원이 바뀌면 다른 병원 장비 연결은 해제
            st.customer_id = cid
        if "external_lab" in sent:
            st.external_lab = (body.external_lab or "").strip()[:100] or None
        if "study_date" in sent:
            st.study_date = body.study_date
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="comparison.link_document", target_type="document", target_id=parse_uuid(document_id),
          detail={"studies": len(rows), **{k: str(v) if v is not None else None for k, v in sent.items()}})
    db.commit()
    return {"updated": len(rows)}


@router.post("/api/comparisons/documents/{document_id}/approve")
def approve_document(document_id: str, body: ReviewIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """원본(병원) 단위 일괄 승인 — 승인 대기 검체 전체를 ACTIVE 로. 병원이 지정돼 있어야 한다. 결과 없는 검체는 건너뜀."""
    from datetime import datetime, timezone
    rows = db.scalars(select(ComparisonStudy).where(ComparisonStudy.document_id == parse_uuid(document_id), ComparisonStudy.org_id == admin.org_id,
                                                    ComparisonStudy.status == "PROPOSED").with_for_update()).all()
    if not rows:
        raise err(409, "NOT_PENDING", "승인 대기 검체가 없습니다")
    if any(st.customer_id is None for st in rows):
        raise err(422, "CUSTOMER_REQUIRED", "어느 병원 자료인지 먼저 지정하세요")
    now, n, skipped = datetime.now(timezone.utc), 0, 0
    for st in rows:
        if not db.scalar(select(func.count()).select_from(ComparisonResult).where(ComparisonResult.study_id == st.study_id)):
            skipped += 1
            continue
        st.status, st.approved_by, st.approved_at, st.review_note = "ACTIVE", admin.user_id, now, (body.note or None)
        n += 1
    audit(db, org_id=admin.org_id, actor_id=admin.user_id, action="comparison.approve_document", target_type="document",
          target_id=parse_uuid(document_id), detail={"approved": n, "skipped_empty": skipped})
    db.commit()
    return {"approved": n, "skipped_empty": skipped}


@router.post("/api/comparisons/documents/{document_id}/reject")
def reject_document(document_id: str, body: ReviewIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.scalars(select(ComparisonStudy).where(ComparisonStudy.document_id == parse_uuid(document_id), ComparisonStudy.org_id == admin.org_id,
                                                    ComparisonStudy.status == "PROPOSED").with_for_update()).all()
    if not rows:
        raise err(409, "NOT_PENDING", "승인 대기 검체가 없습니다")
    for st in rows:
        st.status, st.review_note = "REJECTED", (body.note or "관리자 반려")[:1000]
    audit(db, org_id=admin.org_id, actor_id=admin.user_id, action="comparison.reject_document", target_type="document",
          target_id=parse_uuid(document_id), detail={"rejected": len(rows)})
    db.commit()
    return {"rejected": len(rows)}


@router.get("/api/comparisons/convertible")
def convertible(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """다른 유형(예: QC 및 Calibration)으로 잘못 올라간 엑셀 목록 — 관리자가 비교검사로 전환할 수 있다. 이미 승인 반영된 후보가 있는 원본은 제외."""
    from ..models import Document, RecordCandidate
    approved = select(RecordCandidate.document_id).where(RecordCandidate.document_id.is_not(None),
                                                         RecordCandidate.status.in_(("APPROVED", "REGISTERED")))
    docs = db.scalars(select(Document).where(Document.org_id == admin.org_id, Document.data_type != "COMPARISON",
                                             or_(Document.filename.ilike("%.xlsx"), Document.filename.ilike("%.xls")),
                                             Document.document_id.not_in(approved))
                      .order_by(Document.created_at.desc()).limit(50)).all()
    return {"items": [{"document_id": str(d.document_id), "doc_no": d.doc_no, "filename": d.filename, "data_type": d.data_type,
                       "status": d.status, "suggested": "비교" in d.filename} for d in docs]}


@router.get("/api/comparisons/{study_id}")
def get_study(study_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = db.get(ComparisonStudy, parse_uuid(study_id))
    if not s or not _visible(db, user, s) or (s.status != "ACTIVE" and user.role != "ADMIN"):
        raise err(404, "NOT_FOUND", "비교검사 없음")
    return cmp.study_dict(db, s, with_results=True) | {"can_manage": _manager(db, user), "can_approve": user.role == "ADMIN"}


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


@router.post("/api/comparisons/documents/{document_id}/convert")
def convert(document_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """다른 유형으로 올라간 엑셀을 비교검사로 전환(관리자). 원본 파일·추출 행(source_rows)은 그대로 두고,
    그 원본에서 나온 미승인 후보·매핑만 SUPERSEDED(보존) 처리한 뒤 Hermes 판독(시트·조각별)을 대기열에 넣는다.
    Hermes 가 꺼져 있으면 열 매핑으로 판독. 결과는 승인 대기(PROPOSED) — 관리자 승인 전에는 사내 DB 에 반영되지 않는다."""
    from .. import comparison_hermes, integration
    from ..config import get_settings
    from ..models import Document, ImportMapping, RecordCandidate, SourceRow
    d = db.get(Document, parse_uuid(document_id), with_for_update=True)
    if not d or d.org_id != admin.org_id:
        raise err(404, "NOT_FOUND", "원본 없음")
    if d.data_type == "COMPARISON":
        raise err(409, "ALREADY_COMPARISON", "이미 비교검사 원본입니다 — '다시 판독'을 사용하세요")
    if not d.filename.lower().endswith((".xlsx", ".xls")):
        raise err(422, "NOT_EXCEL", "엑셀 원본만 전환할 수 있습니다")
    if db.scalar(select(RecordCandidate.candidate_id).where(RecordCandidate.document_id == d.document_id,
                                                            RecordCandidate.status.in_(("APPROVED", "REGISTERED")))):
        raise err(409, "HAS_APPROVED", "이미 승인 반영된 기록이 있는 원본은 전환할 수 없습니다")
    sheets = sorted(set(db.scalars(select(SourceRow.sheet_name).where(SourceRow.document_id == d.document_id))))
    if not sheets:
        raise err(409, "NO_ROWS", "추출된 행이 없습니다 — 원본을 다시 처리한 뒤 전환하세요")
    closed = 0
    for c in db.scalars(select(RecordCandidate).where(RecordCandidate.document_id == d.document_id,
                                                      RecordCandidate.status.not_in(("APPROVED", "REGISTERED", "REJECTED", "SUPERSEDED")))):
        c.status, closed = "SUPERSEDED", closed + 1
    for m in db.scalars(select(ImportMapping).where(ImportMapping.document_id == d.document_id, ImportMapping.status != "SUPERSEDED")):
        m.status = "SUPERSEDED"
    before = d.data_type
    d.data_type = "COMPARISON"
    db.flush()
    jobs_n, mapped = 0, 0
    if get_settings().hermes_enabled:
        for sh in sheets:
            jobs_n += comparison_hermes.enqueue(db, d, sh, admin.user_id)
    else:
        from ..datatypes import DATA_TYPES
        for sh in sheets:
            rows = [r.cells or [] for r in db.scalars(select(SourceRow).where(SourceRow.document_id == d.document_id, SourceRow.sheet_name == sh)
                                                      .order_by(SourceRow.row_no))]
            m = integration._make_mapping(db, d, sh, rows, DATA_TYPES["COMPARISON"]["record_types"])
            if m.status == "SUGGESTED":
                mapped += integration.apply_mapping(db, m, user=admin)
    audit(db, org_id=admin.org_id, actor_id=admin.user_id, action="comparison.convert", target_type="document", target_id=d.document_id,
          detail={"from": before, "sheets": len(sheets), "superseded_candidates": closed, "hermes_jobs": jobs_n, "mapped": mapped})
    db.commit()
    return {"data_type": "COMPARISON", "from": before, "sheets": len(sheets), "superseded_candidates": closed,
            "hermes_jobs": jobs_n, "mapped_results": mapped, "reader": "HERMES" if jobs_n else "MAPPING"}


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
