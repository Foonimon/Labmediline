"""관리자 SR OCR 재분석(Owner 2026-12-08). 서버 안 로컬 OCR 만 사용 — 원본을 외부 AI 로 보내지 않는다."""
import uuid
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from .. import sr_reprocess as svc
from ..db import get_db
from ..security import require_admin
from .common import err

router = APIRouter(prefix="/api/admin/sr-reprocess", tags=["sr-reprocess"])


class StartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_ids: list[uuid.UUID] | None = Field(default=None, max_length=500)
    status_filter: Literal["NEEDS_INPUT", "FAILED", "VERIFIED", "ALL"] = "NEEDS_INPUT"


@router.post("", status_code=202)
def start(body: StartIn, user=Depends(require_admin), db=Depends(get_db)):
    try:
        out = svc.start(db, user, body.document_ids, body.status_filter)
    except svc.ReprocessError as e:
        db.rollback()
        raise err(422, "INVALID_REQUEST", str(e))
    db.commit()
    return out


@router.get("/status")
def status(run_id: str | None = None, user=Depends(require_admin), db=Depends(get_db)):
    return svc.status(db, user.org_id, run_id)


@router.get("/candidates")
def candidates(status_filter: Literal["NEEDS_INPUT", "FAILED", "VERIFIED", "ALL"] = "NEEDS_INPUT", user=Depends(require_admin), db=Depends(get_db)):
    """재분석 대상 SR 원본 목록(문서별 최신 후보 상태 요약) — 관리자 화면의 문서별 실행 버튼용."""
    items = []
    for d in svc.select_documents(db, user.org_id, None, status_filter)[:500]:
        live = svc._latest_live(db, d.document_id)
        by: dict = {}
        for c in live:
            by[c.status] = by.get(c.status, 0) + 1
        items.append({"document_id": str(d.document_id), "filename": d.filename, "status": d.status, "page_count": d.page_count,
                      "candidates": by, "created_at": d.created_at.isoformat()})
    return {"items": items, "total": len(items)}
