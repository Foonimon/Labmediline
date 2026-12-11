"""서비스 리포트 전산화본(PPT)+원본 PDF 가져오기(관리자) · 지정 검토자 검수 대기 목록."""
from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import sr_transcript as srt
from ..db import get_db
from ..models import Document, RecordCandidate, User
from ..security import current_user, require_admin
from .common import err, parse_uuid

router = APIRouter(tags=["sr-transcript"])
MAX = 50 * 1024 * 1024


@router.get("/api/admin/sr-transcript/reviewers")
def reviewers(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    us = db.scalars(select(User).where(User.org_id == admin.org_id, User.active.is_(True)).order_by(User.name)).all()
    return {"items": [{"user_id": str(u.user_id), "name": u.name, "role": u.role, "department": u.department} for u in us]}


@router.post("/api/admin/sr-transcript/import")
async def import_(pdf: UploadFile = File(...), pptx: UploadFile = File(...), reviewer_id: str = Form(...),
                  admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if not (pdf.filename or "").lower().endswith(".pdf") or not (pptx.filename or "").lower().endswith(".pptx"):
        raise err(422, "FORMAT", "원본은 PDF, 전산화본은 PPTX 여야 합니다")
    a, b = await pdf.read(), await pptx.read()
    if len(a) > MAX or len(b) > MAX:
        raise err(413, "TOO_LARGE", "파일이 50MB 를 넘습니다")
    reviewer = db.get(User, parse_uuid(reviewer_id))
    if not reviewer or reviewer.org_id != admin.org_id:
        raise err(404, "NOT_FOUND", "검토자 없음")
    try:
        res = srt.import_transcript(db, admin, pdf_name=pdf.filename, pdf=a, pptx=b, reviewer=reviewer)
        db.commit()
    except srt.TranscriptError as e:
        db.rollback()
        raise err(422, "TRANSCRIPT_INVALID", str(e))
    return res


@router.get("/api/sr-review/mine")
def my_queue(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """내가 지정 검토자인 전산화본 후보(각 계보의 최신 버전). 승인·반려·삭제된 것은 '처리됨'으로만 센다."""
    rows = db.scalars(select(RecordCandidate).where(RecordCandidate.org_id == user.org_id,
                                                    RecordCandidate.identification["transcript"]["reviewer_user_id"].astext == str(user.user_id))
                      .order_by(RecordCandidate.lineage_id, RecordCandidate.version.desc())).all()
    latest = {}
    for c in rows:
        latest.setdefault(c.lineage_id, c)
    docs = {d.document_id: d for d in db.scalars(select(Document).where(Document.document_id.in_({c.document_id for c in latest.values()})))}
    items, done = [], 0
    for c in sorted(latest.values(), key=lambda c: (c.document_id, (c.identification or {}).get("transcript", {}).get("slide", 0))):
        t = (c.identification or {}).get("transcript", {})
        if c.status in ("APPROVED", "REJECTED", "SUPERSEDED", "REGISTERED"):
            done += 1
            continue
        mk = t.get("markers") or {}
        items.append({"candidate_id": str(c.candidate_id), "version": c.version, "status": c.status, "slide": t.get("slide"),
                      "document": docs[c.document_id].filename if c.document_id in docs else None,
                      "needs_check": sum(1 for v in mk.values() if v in ("unreadable", "inferred", "pending_review"))})
    return {"items": items, "pending": len(items), "done": done}


# ------------------------------------------------------------------ Owner 강제 승인 (Owner 2026-12-11)
from pydantic import BaseModel, Field  # noqa: E402


class ForceIn(BaseModel):
    candidate_ids: list[str] = Field(default_factory=list, max_length=200)
    document_id: str | None = None
    reason: str = Field(min_length=2, max_length=500)


@router.post("/api/admin/sr/force-approve")
def force_approve(body: ForceIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """보완 필요 SR 후보를 Owner 결정으로 승인(정본 등록). 건마다 따로 처리하고 막힌 건은 사유와 함께 돌려준다.
    거래처·방문일이 없거나 치명 소견이 있으면 넘기지 않는다. 등록 후 모든 직원이 리포트 화면에서 고칠 수 있다."""
    from .. import candidates as svc
    from .hermes import require_owner

    require_owner(admin)
    ids = [parse_uuid(x) for x in body.candidate_ids]
    if body.document_id:
        ids += list(db.scalars(select(RecordCandidate.candidate_id).where(
            RecordCandidate.org_id == admin.org_id, RecordCandidate.document_id == parse_uuid(body.document_id),
            RecordCandidate.record_type == "SERVICE_REPORT", RecordCandidate.status.in_(svc.FORCEABLE)).order_by(RecordCandidate.created_at)))
    if not ids:
        raise err(422, "EMPTY", "승인할 후보가 없습니다")
    done, skipped = [], []
    for cid in dict.fromkeys(ids):
        try:
            res = svc.force_approve(db, cid, user=admin, reason=body.reason.strip())
            db.commit()
            done.append({"candidate_id": str(cid), **res})
        except svc.CandidateError as e:
            db.rollback()
            skipped.append({"candidate_id": str(cid), "code": e.code, "message": e.message})
    return {"approved": len(done), "skipped": skipped, "items": done}
